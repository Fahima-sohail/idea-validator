param(
    [switch]$RubricsOnly,
    [switch]$ResumeLabels
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $RepoRoot
$env:COMPOSE_PROJECT_NAME = 'scd-real-pipeline'
$ComposeArgs = @('compose','-f','docker-compose.yml','-f','docker-compose.p1-14.yml')
$LogDirectory = Join-Path $RepoRoot 'logs'
New-Item -ItemType Directory -Force -Path $LogDirectory | Out-Null
$Timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$LogPath = Join-Path $LogDirectory "p1_14_$Timestamp.txt"
Start-Transcript -Path $LogPath -Force | Out-Null

function Write-Banner([string]$Text) {
    Write-Host "`n========== $Text =========="
}

function Invoke-Docker([string[]]$Arguments, [switch]$AllowFailure, [switch]$Quiet) {
    $allArguments = $ComposeArgs + $Arguments
    if (-not $Quiet) { Write-Host ('> docker ' + ($allArguments -join ' ')) }
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $lines = @(& docker @allArguments 2>&1)
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if (-not $Quiet) { foreach ($line in $lines) { Write-Host ([string]$line) } }
    if ($code -ne 0 -and -not $AllowFailure) { throw "docker compose failed with exit code $code" }
    return [PSCustomObject]@{ ExitCode = $code; Lines = @($lines | ForEach-Object { [string]$_ }) }
}

function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    Write-Host ('> ' + $Executable + ' ' + ($Arguments -join ' '))
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $Executable @Arguments
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($code -ne 0) { throw "$Executable failed with exit code $code" }
}

function Get-EnvNames([string]$Path) {
    $values = @{}
    foreach ($line in Get-Content -LiteralPath $Path) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') {
            $name = $Matches[1]
            $value = $Matches[2].Trim().Trim('"').Trim("'")
            $values[$name] = -not [string]::IsNullOrWhiteSpace($value)
        }
    }
    return $values
}

function Get-ExistingProjectContainer([string]$Service, [string]$ExpectedName) {
    $result = Invoke-Docker @('ps','-aq',$Service) -Quiet -AllowFailure
    if ($result.ExitCode -ne 0 -or $result.Lines.Count -eq 0 -or -not $result.Lines[0]) {
        throw "Existing $Service container for scd-real-pipeline was not found; refusing to create or replace it."
    }
    $id = [string]$result.Lines[0]
    $nameResult = Invoke-CapturedDocker @('inspect','--format','{{.Name}}',$id)
    $actual = ($nameResult -join '').Trim().TrimStart('/')
    if ($actual -ne $ExpectedName) {
        throw "Expected existing container $ExpectedName but Compose resolved $actual; refusing to use another project."
    }
    return $id
}

function Invoke-CapturedDocker([string[]]$Arguments) {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $lines = @(& docker @Arguments 2>&1)
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previousPreference }
    if ($code -ne 0) { throw "docker $($Arguments[0]) failed with exit code $code" }
    return @($lines | ForEach-Object { [string]$_ })
}

function Wait-ComposeHealthy([string[]]$Services, [int]$TimeoutSeconds = 300) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    foreach ($service in $Services) {
        $healthy = $false
        while ((Get-Date) -lt $deadline) {
            $idResult = Invoke-Docker @('ps','-q',$service) -AllowFailure -Quiet
            if ($idResult.ExitCode -eq 0 -and $idResult.Lines.Count -gt 0 -and $idResult.Lines[0]) {
                $id = [string]$idResult.Lines[0]
                $stateResult = Invoke-CapturedDocker @('inspect','--format','{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}',$id)
                $state = ($stateResult -join "`n").Trim()
                if ($state -eq 'healthy') { $healthy = $true; break }
                if ($state -in @('unhealthy','exited','dead')) { throw "Compose service $service entered state '$state'" }
                Write-Host "$service health=$state (waiting)"
            }
            Start-Sleep -Seconds 3
        }
        if (-not $healthy) { throw "Timed out waiting for $service health" }
        Write-Host "$service health=healthy"
    }
}

function Get-ExistingPort([string]$Service, [int]$ContainerPort) {
    $result = Invoke-Docker @('port',$Service,[string]$ContainerPort) -AllowFailure -Quiet
    if ($result.ExitCode -ne 0) { throw "Could not read the existing $Service host port from scd-real-pipeline." }
    foreach ($line in $result.Lines) {
        if ($line -match ':(\d+)\s*$') { return [int]$Matches[1] }
    }
    throw "No existing host port is published for $Service/$ContainerPort."
}

try {
    Write-Banner 'P1-14 preflight: isolated Compose project and required environment names'
    Invoke-Checked 'docker' @('ps')
    $envPath = Join-Path $RepoRoot '.env'
    if (-not (Test-Path -LiteralPath $envPath)) { throw 'Required .env file is missing.' }
    $envNames = Get-EnvNames $envPath
    $requiredNames = @('POSTGRES_USER','POSTGRES_PASSWORD','POSTGRES_DB','LLM_BASE_URL','LLM_API_KEY','LLM_MODEL')
    $missing = @()
    foreach ($name in $requiredNames) {
        $set = $envNames.ContainsKey($name) -and $envNames[$name]
        Write-Host ("{0}={1}" -f $name, $(if ($set) { 'set' } else { 'empty' }))
        if (-not $set) { $missing += $name }
    }
    if ($missing.Count -gt 0) { throw ('Set these .env names, then rerun: ' + ($missing -join ', ')) }

    $tag = (git rev-parse --short HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $tag) { throw 'Could not determine IMAGE_TAG from Git.' }
    $env:IMAGE_TAG = $tag
    $postgresId = Get-ExistingProjectContainer 'postgres' 'scd-real-pipeline-postgres-1'
    $redisId = Get-ExistingProjectContainer 'redis' 'scd-real-pipeline-redis-1'
    $kbId = Get-ExistingProjectContainer 'kb' 'scd-real-pipeline-kb-1'
    $env:POSTGRES_HOST_PORT = [string](Get-ExistingPort 'postgres' 5432)
    $env:REDIS_HOST_PORT = [string](Get-ExistingPort 'redis' 6379)
    Write-Host "Compose project=$env:COMPOSE_PROJECT_NAME; existing Postgres, Redis, KB containers confirmed."
    Write-Host "Postgres host port=$env:POSTGRES_HOST_PORT; Redis host port=$env:REDIS_HOST_PORT; IMAGE_TAG set from Git."
    Write-Host "Log: $LogPath"

    Write-Banner 'Start the existing services without recreating containers or volumes'
    Invoke-Docker @('start','postgres','redis','kb') | Out-Null
    Wait-ComposeHealthy @('postgres','redis','kb')

    Write-Banner 'Build the temporary P1-14 runner image'
    Invoke-Docker @('build','p1-14') | Out-Null

    if ($RubricsOnly) {
        Write-Banner 'Refresh rubric examples from checked labels only'
        Invoke-Docker @('run','--rm','--no-deps','p1-14','python','-m','finetune.update_rubric_examples')
    } elseif ($ResumeLabels) {
        Write-Banner 'Resume hosted labels only; skip the already-passed smoke and M6 search calls'
        Invoke-Docker @('run','--rm','--no-deps','p1-14','python','-u','-m','finetune.prepare_drafts','--labels-only','--max-cards','100')
        Write-Banner 'Populate rubric examples from labels already marked checked'
        Invoke-Docker @('run','--rm','--no-deps','p1-14','python','-m','finetune.update_rubric_examples')
    } else {
        Write-Banner 'Smoke test: 5 real cards, 3 M6 searches, 3 hosted gpt-oss scores'
        Invoke-Docker @('run','--rm','--no-deps','p1-14','python','-u','-m','finetune.prepare_drafts','--smoke-test','--max-cards','5')

        Write-Banner 'Full P1-14 generation: 30 ideas, 20 searches, 300+ resumable examples'
        Invoke-Docker @('run','--rm','--no-deps','p1-14','python','-u','-m','finetune.prepare_drafts','--max-cards','100')

        Write-Banner 'Populate rubric examples from labels already marked checked'
        Invoke-Docker @('run','--rm','--no-deps','p1-14','python','-m','finetune.update_rubric_examples')
    }

    Write-Banner 'Run profile integration tests against scd-real-pipeline Postgres and Redis'
    Invoke-Docker @('run','--rm','--no-deps','p1-14','python','-m','pytest','-v','-rs','tests/test_profile.py')
    Write-Host "P1-14 completed. Log: $LogPath"
} catch {
    Write-Host "P1-14 STOPPED: $($_.Exception.Message)"
    Write-Host "Log: $LogPath"
    exit 1
} finally {
    Stop-Transcript | Out-Null
}
