param(
    # -From 5 reuses collected data and runs ingestion, SQL counts, M7 and pytest.
    # -OnlyIngest is shorthand for step 5, including SQL counts but skipping M7/pytest.
    [ValidateSet('1','2','3','4','5','6','7')][string]$From = '1',
    [switch]$OnlyIngest,
    [switch]$ResumeAfterCollection
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $RepoRoot
# Keep pipeline data isolated from any older scdproject Postgres volume.
$env:COMPOSE_PROJECT_NAME = 'scd-real-pipeline'
$StartAt = if ($OnlyIngest) { 5 } else { [int]$From }
$LogDirectory = Join-Path $RepoRoot 'logs'
New-Item -ItemType Directory -Force -Path $LogDirectory | Out-Null
$Timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$LogPath = Join-Path $LogDirectory "pipeline_$Timestamp.txt"
Start-Transcript -Path $LogPath -Force | Out-Null

function Write-Banner([string]$Text) {
    Write-Host "`n========== $Text =========="
}

function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    Write-Host ('> ' + $Executable + ' ' + ($Arguments -join ' '))
    $previousPreference = $ErrorActionPreference
    try {
        # Windows PowerShell 5.1 promotes native stderr lines to ErrorRecords.
        # Docker uses stderr for ordinary progress, so it must not terminate this script.
        $ErrorActionPreference = 'Continue'
        & $Executable @Arguments
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($code -ne 0) { throw "$Executable failed with exit code $code" }
}

function Invoke-Captured([string]$Executable, [string[]]$Arguments, [switch]$AllowFailure, [switch]$Quiet) {
    if (-not $Quiet) { Write-Host ('> ' + $Executable + ' ' + ($Arguments -join ' ')) }
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $lines = @(& $Executable @Arguments 2>&1)
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if (-not $Quiet) { foreach ($line in $lines) { Write-Host ([string]$line) } }
    if ($code -ne 0 -and -not $AllowFailure) { throw "$Executable failed with exit code $code" }
    return [PSCustomObject]@{ ExitCode = $code; Lines = @($lines | ForEach-Object { [string]$_ }) }
}

function Wait-ComposeHealthy([string[]]$Services, [int]$TimeoutSeconds = 300) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    foreach ($service in $Services) {
        $healthy = $false
        while ((Get-Date) -lt $deadline) {
            $idResult = Invoke-Captured 'docker' @('compose','ps','-q',$service) -AllowFailure -Quiet
            if ($idResult.ExitCode -eq 0 -and $idResult.Lines.Count -gt 0 -and $idResult.Lines[0]) {
                $id = [string]$idResult.Lines[0]
                $stateResult = Invoke-Captured 'docker' @('inspect','--format','{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}',$id) -AllowFailure -Quiet
                $state = if ($stateResult.ExitCode -eq 0) { ($stateResult.Lines -join "`n").Trim() } else { 'unavailable' }
                if ($state -eq 'healthy') { $healthy = $true; break }
                if ($state -eq 'unhealthy' -or $state -eq 'exited' -or $state -eq 'dead') {
                    throw "Compose service $service entered state '$state'"
                }
                Write-Host "$service health=$state (waiting)"
            }
            Start-Sleep -Seconds 3
        }
        if (-not $healthy) { throw "Timed out waiting for $service health" }
        Write-Host "$service health=healthy"
    }
}

function Get-RawCount([string]$Source) {
    $directory = Join-Path $RepoRoot "data/raw/$Source"
    if (-not (Test-Path $directory)) { return 0 }
    $count = 0
    foreach ($file in Get-ChildItem -LiteralPath $directory -Filter '*.jsonl' -File -Recurse) {
        foreach ($line in [System.IO.File]::ReadLines($file.FullName)) { $count++ }
    }
    return $count
}

function Get-AvailableLoopbackPort([int]$PreferredPort) {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $PreferredPort)
    try {
        $listener.Start()
        return $PreferredPort
    } catch {
        $listener.Stop()
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
        $listener.Start()
        $port = ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port
        $listener.Stop()
        return $port
    } finally {
        $listener.Stop()
    }
}

function Get-ProjectPort([string]$Service, [int]$ContainerPort, [int]$PreferredPort) {
    $current = Invoke-Captured 'docker' @('compose','port',$Service,[string]$ContainerPort) -AllowFailure -Quiet
    if ($current.ExitCode -eq 0) {
        foreach ($line in $current.Lines) {
            if ($line -match ':(\d+)(?:\s*)$') { return [int]$Matches[1] }
        }
    }
    return (Get-AvailableLoopbackPort $PreferredPort)
}

function Get-BgeModelCacheBlob() {
    $cacheRoot = Join-Path $RepoRoot '.cache/fastembed'
    $modelRoot = Join-Path $cacheRoot 'models--Qdrant--bge-small-en-v1.5-onnx-Q'
    $trees = Join-Path $modelRoot 'trees'
    if (-not (Test-Path -LiteralPath $trees)) { return $null }
    foreach ($treeFile in Get-ChildItem -LiteralPath $trees -Filter '*.json' -File -ErrorAction SilentlyContinue) {
        try { $tree = Get-Content -LiteralPath $treeFile.FullName -Raw | ConvertFrom-Json }
        catch { continue }
        $model = $tree.files.'model_optimized.onnx'
        if (-not $model -or -not $model.size) { continue }
        $expected = [int64]$model.size
        $blobPath = $null
        if ($model.xet_hash) {
            $hash = [string]$model.xet_hash
            $blobPath = Join-Path (Join-Path $cacheRoot (Join-Path 'blobs' $hash.Substring(0,2))) $hash
        } elseif ($model.blob_id) {
            $blobPath = Join-Path (Join-Path $modelRoot 'blobs') ([string]$model.blob_id)
        }
        if ($blobPath -and (Test-Path -LiteralPath $blobPath)) {
            $blob = Get-Item -LiteralPath $blobPath
            if ($blob.Length -ge $expected) {
                return [PSCustomObject]@{ Path = $blobPath; Bytes = $blob.Length; ExpectedBytes = $expected }
            }
        }
    }
    return $null
}

function Read-M7Report() {
    $code = "import json,urllib.request; base='http://127.0.0.1:8000'; get=lambda p: json.loads(urllib.request.urlopen(base+p,timeout=60).read()); metrics=urllib.request.urlopen(base+'/metrics',timeout=60).read().decode(); print(json.dumps({'niches':get('/niches'),'gaps':get('/gaps'),'metrics':metrics}))"
    $result = Invoke-Captured 'docker' @('compose','exec','-T','analyst','python','-c',$code)
    return (($result.Lines -join "`n") | ConvertFrom-Json)
}

try {
    Write-Banner '1. Preflight'
    Invoke-Checked 'docker' @('ps')
    if (-not (Test-Path -LiteralPath '.env')) { throw 'Required .env file is missing; create it from .env.example and set required values.' }
    $required = @('POSTGRES_USER','POSTGRES_PASSWORD','POSTGRES_DB')
    if ($StartAt -le 4 -and -not $ResumeAfterCollection) { $required += @('GITHUB_TOKEN','PRODUCTHUNT_TOKEN') }
    $envValues = @{}
    foreach ($line in Get-Content -LiteralPath '.env') {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') {
            $name = $Matches[1]
            $value = $Matches[2].Trim()
            if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
                $value = $value.Substring(1, [Math]::Max(0, $value.Length - 2))
            }
            $envValues[$name] = $value
        }
    }
    $empty = @()
    foreach ($name in $required) {
        $set = $envValues.ContainsKey($name) -and -not [string]::IsNullOrWhiteSpace([string]$envValues[$name])
        Write-Host ("{0}={1}" -f $name, $(if ($set) { 'set' } else { 'empty' }))
        if (-not $set) { $empty += $name }
    }
    if ($empty.Count -gt 0) { throw ('Set these required .env variables, then rerun: ' + ($empty -join ', ')) }
    $tagResult = Invoke-Captured 'git' @('rev-parse','--short','HEAD')
    if (-not $tagResult.Lines[0]) { throw 'Could not determine the current Git commit for IMAGE_TAG.' }
    $env:IMAGE_TAG = [string]$tagResult.Lines[0]
    Write-Host "Compose project: $env:COMPOSE_PROJECT_NAME (isolated Postgres/Redis volumes)"
    Write-Host "Pipeline starts at step $StartAt$(if ($OnlyIngest) { ' (-OnlyIngest)' })"
    $env:POSTGRES_HOST_PORT = [string](Get-ProjectPort 'postgres' 5432 5433)
    $env:REDIS_HOST_PORT = [string](Get-ProjectPort 'redis' 6379 6380)
    Write-Host "Postgres loopback host port selected: $env:POSTGRES_HOST_PORT"
    Write-Host "Redis loopback host port selected: $env:REDIS_HOST_PORT"
    Write-Host "IMAGE_TAG set from current Git commit. Log: $LogPath"

    Write-Banner '2. Start Postgres, Redis and profile; migrate'
    if ($StartAt -le 2) {
        Invoke-Checked 'docker' @('compose','up','--build','-d','postgres','redis','profile')
    } else {
        Invoke-Checked 'docker' @('compose','up','-d','postgres','redis','profile')
    }
    Wait-ComposeHealthy @('postgres','redis','profile')
    if ($StartAt -le 2) {
        Invoke-Checked 'docker' @('compose','exec','-T','profile','alembic','-c','/app/services/profile/alembic.ini','upgrade','head')
        Write-Host 'Alembic current:'
        Invoke-Checked 'docker' @('compose','exec','-T','profile','alembic','-c','/app/services/profile/alembic.ini','current')
        Write-Host 'Alembic head(s):'
        Invoke-Checked 'docker' @('compose','exec','-T','profile','alembic','-c','/app/services/profile/alembic.ini','heads')
    } else {
        Write-Host 'Resume mode: migrations were applied in the earlier pipeline run.'
    }

    Write-Banner '3. Download and verify BGE-small ONNX (about 67.4 MB)'
    if ($StartAt -le 3) {
        $embeddingCode = "from fastembed import TextEmbedding; model=TextEmbedding(model_name='BAAI/bge-small-en-v1.5', cache_dir='/app/model-cache', threads=2); vector=next(model.embed(['fixture semantic embedding check'])); print('BGE embedding dimension:', len(vector))"
        Invoke-Checked 'docker' @('compose','run','--build','--no-deps','--rm','kb','python','-c',$embeddingCode)
        $modelBlob = Get-BgeModelCacheBlob
        if (-not $modelBlob) { throw 'FastEmbed cache metadata does not resolve to a complete BGE ONNX model blob under .cache/fastembed.' }
        Write-Host "Verified BGE model cache blob: $($modelBlob.Bytes) bytes (metadata expects $($modelBlob.ExpectedBytes) bytes)"
    } else {
        Write-Host 'Skipped: starting from a later pipeline step; the cached BGE model is reused.'
    }

    Write-Banner '4. Collect through M5 only'
    if ($StartAt -gt 4 -or $ResumeAfterCollection) {
        Write-Host 'Resume mode: reusing existing raw JSONL; no collection requests will be made.'
    } else {
        Invoke-Checked 'docker' @('compose','up','--build','-d','tools')
        Wait-ComposeHealthy @('tools')
        Invoke-Checked 'docker' @('compose','build','scouts')
        Invoke-Checked 'docker' @('compose','run','--rm','scouts','python','-m','scouts','--source','github','--limit','2400')
        Invoke-Checked 'docker' @('compose','run','--rm','scouts','python','-m','scouts','--source','producthunt','--limit','480')
        $hnResult = Invoke-Captured 'docker' @('compose','run','--rm','scouts','python','-m','scouts','--source','hn','--limit','480') -AllowFailure
        if ($hnResult.ExitCode -ne 0) {
            $hnText = $hnResult.Lines -join "`n"
            if ($hnText -match '(?i)robots\.txt disallows') {
                Write-Host 'HN collection stopped by M5 robots.txt policy. No bypass was attempted; continuing with the other collected sources.'
            } else {
                throw "HN source failed with exit code $($hnResult.ExitCode) (not a robots refusal)."
            }
        }
    }
    $rawCounts = @{}
    foreach ($source in @('github','producthunt','hn')) {
        $rawCounts[$source] = Get-RawCount $source
        Write-Host ("raw_items_{0}={1}" -f $source, $rawCounts[$source])
    }
    $rawTotal = ($rawCounts.Values | Measure-Object -Sum).Sum
    Write-Host "raw_items_total=$rawTotal"
    if ($rawTotal -lt 2500) { throw "Raw collection target is short by $([int](2500 - $rawTotal)) items; no items were invented." }

    if ($StartAt -le 5) {
        Write-Banner '5. Ingest and query Postgres counts'
        Write-Host 'Repairing ownership of the embedded vector volume for the non-root app user (preserving existing files).'
        Invoke-Checked 'docker' @('compose','run','--user','0:0','--no-deps','--rm','kb','sh','-c','mkdir -p /app/data/vector_store && chown -R app:app /app/data/vector_store')
        Invoke-Checked 'docker' @('compose','run','--no-deps','--rm','kb','python','-c',"import os; path='/app/data/vector_store'; assert os.access(path, os.W_OK), 'vector volume is not writable by app'; print('vector volume writable by app')")
        # The ingestion job shares the KB image; only this image is rebuilt for a resumed ingestion.
        Invoke-Checked 'docker' @('compose','--profile','jobs','run','--no-deps','--build','--rm','ingestion')
        Invoke-Checked 'docker' @('compose','exec','-T','postgres','sh','-lc','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) AS total_cards FROM cards;"')
        Invoke-Checked 'docker' @('compose','exec','-T','postgres','sh','-lc','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT platform AS source, count(DISTINCT card_id) AS cards FROM card_sources GROUP BY platform ORDER BY platform;"')
        Invoke-Checked 'docker' @('compose','exec','-T','postgres','sh','-lc','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) AS missing_published_at FROM cards WHERE published_at IS NULL;"')
    } else {
        Write-Banner '5. Ingest and query Postgres counts'
        Write-Host 'Skipped: -From starts after ingestion.'
    }

    if ($StartAt -le 6 -and -not $OnlyIngest) {
        Write-Banner '6. Refresh M7 and print niches, gaps and date coverage'
        # Build/start only M7; do not recreate healthy Postgres/Redis dependencies.
        Invoke-Checked 'docker' @('compose','build','analyst')
        Invoke-Checked 'docker' @('compose','up','-d','--no-deps','analyst')
        Wait-ComposeHealthy @('analyst')
        $report = Read-M7Report
        Write-Host 'Top 10 niches by card count:'
        $report.niches | Sort-Object -Property size -Descending | Select-Object -First 10 name,size,trend | Format-Table -AutoSize | Out-String | Write-Host
        Write-Host 'Five gaps (few products, then most complaint cards):'
        $report.gaps | Sort-Object -Property product_count, @{Expression='complaint_cards';Descending=$true} | Select-Object -First 5 name,complaint_cards,product_count,evidence_card_ids | Format-Table -Wrap -AutoSize | Out-String | Write-Host
        Write-Host 'M7 coverage metrics:'
        Write-Host $report.metrics
    } else {
        Write-Banner '6. Refresh M7 and print niches, gaps and date coverage'
        Write-Host 'Skipped.'
    }

    if ($StartAt -le 7 -and -not $OnlyIngest) {
        Write-Banner '7. Full pytest suite'
        $pytestResult = Invoke-Captured 'python' @('-m','pytest','-q') -AllowFailure
        $pytestOutput = $pytestResult.Lines
        $pytestCode = $pytestResult.ExitCode
        $summary = @($pytestOutput | Where-Object { $_ -match '\d+ passed|\d+ failed|\d+ error' } | Select-Object -Last 1)
        if ($summary.Count -gt 0) {
            $summaryLine = $summary[0]
            $passed = if ($summaryLine -match '(\d+) passed') { [int]$Matches[1] } else { 0 }
            $failed = if ($summaryLine -match '(\d+) failed') { [int]$Matches[1] } else { 0 }
            Write-Host "pytest_summary passed=$passed failed=$failed :: $summaryLine"
        } else {
            Write-Host 'pytest_summary unavailable; inspect the pytest output above.'
        }
        if ($pytestCode -ne 0) { throw "Full pytest suite failed with exit code $pytestCode." }
    } else {
        Write-Banner '7. Full pytest suite'
        Write-Host 'Skipped.'
    }
    Write-Host "Pipeline completed. Full log: $LogPath"
} catch {
    Write-Host "PIPELINE STOPPED: $($_.Exception.Message)"
    Write-Host "Full log: $LogPath"
    exit 1
} finally {
    Stop-Transcript | Out-Null
}
