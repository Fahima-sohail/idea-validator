#!/usr/bin/env bash
set -euo pipefail

IMAGE_REGISTRY="${IMAGE_REGISTRY:-ghcr.io/fahima-sohail/idea-validator}"
IMAGE_TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"

kubectl kustomize k8s/base \
  | sed \
      -e "s#ghcr.io/fahima-sohail/idea-validator/#${IMAGE_REGISTRY}/#g" \
      -e "s#:IMAGE_TAG#:${IMAGE_TAG}#g" \
  | kubectl apply -f -
