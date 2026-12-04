#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(cat "${SCRIPT_DIR}/../k8s/metrics-server-version.txt")"
CONTEXT="$(kubectl config current-context)"

if [[ "$CONTEXT" != "kind-idea-validator" ]]; then
  echo "Refusing to install the Kind-only metrics-server config into context '${CONTEXT}'." >&2
  exit 1
fi

MANIFEST="https://github.com/kubernetes-sigs/metrics-server/releases/download/${VERSION}/components.yaml"
kubectl apply -f "$MANIFEST"

ARGS="$(kubectl get deployment metrics-server -n kube-system -o jsonpath='{.spec.template.spec.containers[?(@.name=="metrics-server")].args}')"
if [[ "$ARGS" != *"--kubelet-insecure-tls"* ]]; then
  kubectl patch deployment metrics-server -n kube-system --type=json \
    -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
fi

kubectl rollout status deployment/metrics-server -n kube-system --timeout=5m
kubectl wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=5m
