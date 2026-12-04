#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${K8S_NAMESPACE:-idea-validator}"
TARGET_URL="${NETWORK_POLICY_TEST_URL:-https://example.com}"
PROBE_POD="network-policy-probe"

DNS_CHECK='import socket, sys; from urllib.parse import urlsplit; socket.getaddrinfo(urlsplit(sys.argv[1]).hostname, None); print("DNS_OK")'
BLOCK_CHECK='import sys; from urllib.request import urlopen
try:
 response = urlopen(sys.argv[1], timeout=8)
 print(f"UNEXPECTEDLY_ALLOWED: HTTP {response.status}")
 sys.exit(0)
except Exception as error:
 print(f"BLOCKED: {type(error).__name__}")
 sys.exit(23)'
ALLOW_CHECK='import sys; from urllib.request import urlopen
with urlopen(sys.argv[1], timeout=8) as response:
 print(f"ALLOWED: HTTP {response.status}")'

kubectl delete pod "$PROBE_POD" --namespace "$NAMESPACE" --ignore-not-found=true --wait=true >/dev/null
kubectl run "$PROBE_POD" \
  --namespace "$NAMESPACE" \
  --image python:3.12-slim \
  --restart Never \
  --labels app=network-policy-test \
  --overrides='{"spec":{"automountServiceAccountToken":false}}' \
  --command -- sleep 1200
trap 'kubectl delete pod "$PROBE_POD" --namespace "$NAMESPACE" --ignore-not-found=true --wait=true >/dev/null' EXIT

kubectl wait --for=jsonpath='{.status.phase}'=Running "pod/$PROBE_POD" \
  --namespace "$NAMESPACE" --timeout=120s
kubectl exec "$PROBE_POD" --namespace "$NAMESPACE" -- python -c "$DNS_CHECK" "$TARGET_URL"

set +e
kubectl exec "$PROBE_POD" --namespace "$NAMESPACE" -- python -c "$BLOCK_CHECK" "$TARGET_URL"
blocked_status=$?
set -e
if [[ "$blocked_status" -ne 23 ]]; then
  if [[ "$blocked_status" -eq 0 ]]; then
    echo "FAIL: non-M5 pod reached the public URL" >&2
    exit 1
  fi
  echo "FAIL: non-M5 probe exited unexpectedly with status $blocked_status" >&2
  exit "$blocked_status"
fi
echo "PASS: public egress is blocked for a non-M5 pod"

tool_pod="$(kubectl get pods --namespace "$NAMESPACE" --selector app=tools --output 'jsonpath={.items[0].metadata.name}')"
if [[ -z "$tool_pod" ]]; then
  echo "FAIL: no M5 tools pod exists in namespace $NAMESPACE" >&2
  exit 1
fi
kubectl wait --for=jsonpath='{.status.phase}'=Running "pod/$tool_pod" \
  --namespace "$NAMESPACE" --timeout=120s
kubectl exec "$tool_pod" --namespace "$NAMESPACE" -- python -c "$ALLOW_CHECK" "$TARGET_URL"
echo "PASS: M5 tools pod reached the public URL"
