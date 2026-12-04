# Platform foundation

This runbook implements the infrastructure groundwork in Guide §§8–9.3. Run commands from the repository root. Kubernetes and Calico steps require Docker Desktop, `kind`, `kubectl`, `curl`, and network access to the official release manifests. The local cluster has not been started in this environment.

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

For private images, create an imagePullSecret and attach it to the namespace's default ServiceAccount before deployment. GHCR images must be visible to the cluster.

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
