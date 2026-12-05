#!/usr/bin/env bash
set -euo pipefail

K8S_NAMESPACE="${K8S_NAMESPACE:-idea-validator}"
IMAGE_REGISTRY="${IMAGE_REGISTRY:-ghcr.io/fahima-sohail/idea-validator}"
IMAGE_TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"
SERVICES=(gateway ui profile orchestrator scouts tools kb analyst ideation validators scorer verdict critic agentops)

kubectl apply -k k8s/base

for service in "${SERVICES[@]}"; do
  kubectl set image --namespace "$K8S_NAMESPACE" "deployment/$service" \
    "$service=$IMAGE_REGISTRY/$service:$IMAGE_TAG"
done
