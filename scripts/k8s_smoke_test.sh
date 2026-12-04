#!/usr/bin/env bash
set -euo pipefail

K8S_NAMESPACE="${K8S_NAMESPACE:-idea-validator}"
GATEWAY_PORT="${GATEWAY_LOCAL_PORT:-18000}"
UI_PORT="${UI_LOCAL_PORT:-18080}"
GATEWAY_LOG="$(mktemp)"
UI_LOG="$(mktemp)"

cleanup() {
  [[ -n "${gateway_pid:-}" ]] && kill "$gateway_pid" 2>/dev/null || true
  [[ -n "${ui_pid:-}" ]] && kill "$ui_pid" 2>/dev/null || true
  rm -f "$GATEWAY_LOG" "$UI_LOG"
}
trap cleanup EXIT

kubectl rollout status "statefulset/postgres" --namespace "$K8S_NAMESPACE"
kubectl rollout status "deployment/redis" --namespace "$K8S_NAMESPACE"
kubectl rollout status "deployment/gateway" --namespace "$K8S_NAMESPACE"
kubectl rollout status "deployment/ui" --namespace "$K8S_NAMESPACE"

kubectl port-forward --namespace "$K8S_NAMESPACE" "service/gateway" "$GATEWAY_PORT:8000" >"$GATEWAY_LOG" 2>&1 &
gateway_pid=$!
kubectl port-forward --namespace "$K8S_NAMESPACE" "service/ui" "$UI_PORT:8000" >"$UI_LOG" 2>&1 &
ui_pid=$!

curl --fail --silent --show-error --retry 20 --retry-delay 1 --retry-connrefused \
  "http://127.0.0.1:$GATEWAY_PORT/health"
curl --fail --silent --show-error "http://127.0.0.1:$GATEWAY_PORT/ready"
curl --fail --silent --show-error "http://127.0.0.1:$UI_PORT/health"
curl --fail --silent --show-error "http://127.0.0.1:$UI_PORT/ready"
kubectl get pods --namespace "$K8S_NAMESPACE"
