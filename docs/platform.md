# Platform foundation

This runbook implements the infrastructure groundwork in Guide §§8–9.3. Run commands from the repository root. Kubernetes and Calico steps require Docker Desktop, `kind`, `kubectl`, `curl`, and network access to the official release manifests. The local Kind/Calico cluster was started and used for a Jenkins deployment on 2026-12-04. Jenkins main build #12 passed its configured smoke and NetworkPolicy checks. This does not mean every module pod is ready: M2/M4/M5/M6/M7 and M13 budget readiness remain incomplete, and stale failed ReplicaSets may remain after earlier deploy attempts. Check `kubectl get pods -n idea-validator` before claiming full cluster readiness.

## 1. Create a local Calico cluster

The pinned Kind node and Calico versions are recorded in `k8s/kind-config.yaml` and `k8s/calico-version.txt`. The Kind cluster disables its default CNI so Calico enforces the NetworkPolicies (Guide §9.3). For Kubernetes 1.36 and later, Calico requires its `projectcalico.org` CRDs to be installed before the Tigera Operator and custom resources.

```sh
kind create cluster --name idea-validator --config k8s/kind-config.yaml
CALICO_VERSION="$(cat k8s/calico-version.txt)"
kubectl create -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/v3_projectcalico_org.yaml"
kubectl create -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/tigera-operator.yaml"
kubectl rollout status deployment/tigera-operator -n tigera-operator --timeout=5m
kubectl create -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/custom-resources.yaml"
kubectl wait --for=condition=Ready nodes --all --timeout=5m
kubectl wait --for=condition=Available deployment/calico-kube-controllers -n calico-system --timeout=5m
```

If the operator was already created before the CRDs, as in the first setup attempt, do not recreate the cluster or operator. Install the missing CRD bundle, wait until it is registered, then create Calico's custom resources:

```sh
CALICO_VERSION="$(cat k8s/calico-version.txt)"
kubectl create -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/v3_projectcalico_org.yaml"
kubectl wait --for=condition=Established crd --all --timeout=2m
kubectl rollout status deployment/tigera-operator -n tigera-operator --timeout=5m
kubectl create -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/custom-resources.yaml"
kubectl wait --for=condition=Ready nodes --all --timeout=5m
kubectl wait --for=condition=Available deployment/calico-kube-controllers -n calico-system --timeout=5m
```

Install the pinned local-path storage provisioner so the PostgreSQL and app PVCs can bind on Kind (version recorded in `k8s/storage-provisioner-version.txt`):

```sh
STORAGE_VERSION="$(cat k8s/storage-provisioner-version.txt)"
kubectl apply -f "https://raw.githubusercontent.com/rancher/local-path-provisioner/${STORAGE_VERSION}/deploy/local-path-storage.yaml"
kubectl wait --for=condition=Available deployment/local-path-provisioner -n local-path-storage --timeout=5m
```

## 2. Add secrets without displaying them

Create `.env` from `.env.example` and fill the values locally. Do not paste secret values into chat, docs, or screenshots. The Kubernetes Secret uses the same key names as `.env`:

```sh
kubectl create namespace idea-validator --dry-run=client -o yaml | kubectl apply -f -
kubectl create secret generic idea-validator-secrets \
  --namespace idea-validator \
  --from-env-file=.env \
  --dry-run=client -o yaml | kubectl apply -f -
```

The manifest consumes only the keys it references. Postgres requires `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB`; M13 can compose its PostgreSQL URL from those components. Add `JWT_SECRET` if gateway sessions need a stable signing key. The partner’s provider/API keys remain local environment secrets.

GHCR images are private. Before deploying them, create the namespaced pull secret with a token that has `read:packages`. The default ServiceAccount in `k8s/base/service-account.yaml` references this secret, so fresh pods created by Jenkins can pull the images. In zsh, enter the token without echoing it or saving it in shell history:

```sh
printf 'Paste a GitHub token with read:packages (input hidden): '
read -s GHCR_TOKEN
printf '\n'
kubectl create secret docker-registry ghcr-pull-secret \\
  --namespace idea-validator \\
  --docker-server=ghcr.io \\
  --docker-username=Fahima-sohail \\
  --docker-password="$GHCR_TOKEN" \\
  --dry-run=client -o yaml | kubectl apply -f -
unset GHCR_TOKEN
```

The Postgres pod uses a short-lived root init container to set the local-path volume owner to the image's `postgres` UID (70); the PostgreSQL server container itself remains non-root. This avoids the official image's `initdb` permission error on a newly provisioned local-path volume.

## 3. Build and deploy

Build and publish all 14 service images to the repository's GHCR namespace, then deploy a commit-tagged image set. The GitHub and Jenkins workflows use the same repository path.

```sh
export IMAGE_REGISTRY=ghcr.io/fahima-sohail/idea-validator
export IMAGE_TAG="$(git rev-parse --short=7 HEAD)"
for service in gateway ui profile orchestrator scouts tools kb analyst ideation validators scorer verdict critic agentops; do
  docker build -f "services/$service/Dockerfile" -t "$IMAGE_REGISTRY/$service:$IMAGE_TAG" .
  docker push "$IMAGE_REGISTRY/$service:$IMAGE_TAG"
done
scripts/deploy_k8s.sh
kubectl get pods -n idea-validator
```

For private images, create `ghcr-pull-secret` before deployment. The base manifest attaches it to the namespace's default ServiceAccount. Jenkins' GHCR push credential and the cluster's pull secret serve different purposes; do not assume a Jenkins credential is automatically available to Kubernetes.

## 4. Smoke test, dashboard, policy, rollback

```sh
scripts/k8s_smoke_test.sh
kubectl port-forward -n idea-validator service/agentops 18013:8000
```

While port-forward is running, open `http://127.0.0.1:18013/dashboard`. The page reports only metrics available from actual M13 traces. Evaluation and drift reporting are explicitly marked `STUB:` until real evaluation labels and a baseline exist (Project §4 M13; Guide §§7, 10).

Check that Calico enforces egress policy. The script verifies DNS, blocked public egress from a temporary non-M5 pod, and public URL access from M5. The M5 check needs a running, functional Tools implementation and outbound connectivity (Guide §9.3):

```sh
scripts/network_policy_test.sh
```

Install Metrics Server on the pinned local Kind context to provide `kubectl top` resource metrics. The script uses the official Metrics Server v0.9.1 release (compatible with Kubernetes 1.34+) and enables `--kubelet-insecure-tls` only for this self-signed local Kind test cluster. The [upstream documentation](https://github.com/kubernetes-sigs/metrics-server) says that flag is for testing purposes. It is not a production setting. Allow a scrape interval after installation, then collect baseline metrics:

```sh
scripts/install_metrics_server.sh
kubectl top nodes
kubectl top pods -n idea-validator
```

These measurements describe this local run. Measure under representative workload before changing resource requests/limits or claiming production sizing. The guide does not define the HPA target or replica bounds, so do not create an HPA until the team selects those values (Guide §9.1).

Demonstrate rollback after a deployment by rolling back the gateway Deployment and waiting for it to finish (Guide §9.2):

```sh
kubectl rollout undo deployment/gateway -n idea-validator
kubectl rollout status deployment/gateway -n idea-validator
```

## 5. CI and Jenkins setup

`.github/workflows/pr-checks.yml` runs the test suite, scoped lint/type checks, Kustomize rendering, and a 14-image build/critical-vulnerability scan. Retrieval evaluation currently emits a visible STUB notice because M6 cards and a reviewed retrieval baseline are not present. GitHub Actions references use release tags; pin them to reviewed commit SHAs before enabling mandatory protected-branch checks (GitHub workflow dependency lockfile guidance).

`Jenkinsfile` is intended for a Jenkins multibranch pipeline with SCM polling and a nightly trigger (Guide §8.2). The agent needs Docker, `kubectl`, and Python 3.12+. Configure Jenkins credentials:

- `ghcr-credentials`: GHCR username and a token with package write access.
- `kubeconfig-test-cluster`: a Jenkins secret file containing the test-cluster kubeconfig.

The Jenkins pipeline verifies every run; on `main` it builds and publishes images, deploys, runs smoke and NetworkPolicy checks. Nightly evaluation intentionally exits with a STUB error until the real evaluation dataset and scoring contract are available. On a local laptop Jenkins cannot receive a repository webhook unless it is exposed; polling is configured as the Guide's fallback.

## Known setup limits

- M2, M4, M5, M6, and M7 are still stub services in this checkout. Readiness and end-to-end product behavior are not implied by manifest validity.
- The API gateway autoscaler requires targets/minimum/maximum values the spec does not provide; none are guessed here (Guide §9.1).
- M6 vector-store choice, M4 Scout arguments, and ingress controller/DNS configuration need their module/cluster decisions before those integrations can be made concrete.
- Resource requests/limits in the manifests reuse the Guide §9.2 example. Replace them with actual `kubectl top` measurements before treating them as measured production settings (Guide §9.1).
- The initial local PVC sizes are convenience defaults, not spec values or capacity measurements.

## Local resource baseline

Metrics Server v0.9.1 was installed on the Kind cluster on 2026-12-04 with the Kind-only `--kubelet-insecure-tls` flag. `scripts/install_metrics_server.sh` reported `deployment "metrics-server" successfully rolled out` and `apiservice.apiregistration.k8s.io/v1beta1.metrics.k8s.io condition met`.

The following idle snapshot came from `kubectl top nodes` and `kubectl top pods -n idea-validator` on 2026-12-04. It is a baseline from this local run, not a representative workload benchmark; requests/limits were not changed from the Guide §9.2 examples.

| Resource | CPU | Memory |
| --- | ---: | ---: |
| idea-validator-control-plane node | 172m | 1313Mi |
| idea-validator-worker node | 157m | 1155Mi |
| idea-validator-worker2 node | 163m | 1083Mi |
| agentops pod | 4m | 48Mi |
| analyst pod | 5m | 37Mi |
| critic pod | 4m | 40Mi |
| gateway pod | 5m | 37Mi |
| ideation pod | 7m | 41Mi |
| kb pod | 6m | 33Mi |
| orchestrator pod | 8m | 40Mi |
| postgres pod | 4m | 21Mi |
| profile pod | 3m | 33Mi |
| redis pod | 7m | 5Mi |
| scorer pod | 6m | 36Mi |
| scouts pod | 5m | 35Mi |
| tools pod | 3m | 35Mi |
| ui pod | 3m | 33Mi |
| validators pod | 4m | 38Mi |
| verdict pod | 4m | 36Mi |
