pipeline {
  agent any
  options { timestamps(); disableConcurrentBuilds() }
  triggers {
    pollSCM('H/5 * * * *')
    cron('H 2 * * *')
  }
  environment {
    IMAGE_REGISTRY = 'ghcr.io/fahima-sohail/idea-validator'
    K8S_NAMESPACE = 'idea-validator'
    IMAGE_TAG = "${GIT_COMMIT}"
  }
  stages {
    stage('Verify') {
      steps {
        sh 'python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt'
        sh '.venv/bin/python -m pytest -q'
        sh '.venv/bin/ruff check services/agentops/app.py services/agentops/storage.py tests/test_agentops.py tests/test_agentops_dashboard.py tests/test_k8s_manifests.py tests/test_ui.py'
        sh '.venv/bin/mypy services/agentops'
        sh 'kubectl kustomize k8s/base >/dev/null'
      }
    }
    stage('Build and publish images') {
      when { branch 'main' }
      steps {
        withCredentials([usernamePassword(credentialsId: 'ghcr-credentials', usernameVariable: 'GHCR_USER', passwordVariable: 'GHCR_TOKEN')]) {
          sh '''#!/usr/bin/env bash
            set -euo pipefail
            printf '%s' "$GHCR_TOKEN" | docker login ghcr.io --username "$GHCR_USER" --password-stdin
            for service in gateway ui profile orchestrator scouts tools kb analyst ideation validators scorer verdict critic agentops; do
              docker build -f "services/$service/Dockerfile" -t "$IMAGE_REGISTRY/$service:$IMAGE_TAG" .
              docker push "$IMAGE_REGISTRY/$service:$IMAGE_TAG"
            done
            docker logout ghcr.io
          '''
        }
      }
    }
    stage('Deploy test cluster') {
      when { branch 'main' }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-test-cluster', variable: 'KUBECONFIG')]) {
          sh 'IMAGE_TAG="$IMAGE_TAG" scripts/deploy_k8s.sh'
          sh 'scripts/k8s_smoke_test.sh'
          sh 'scripts/network_policy_test.sh'
        }
      }
    }
    stage('Nightly evaluation') {
      when {
        allOf {
          branch 'main'
          expression { currentBuild.getBuildCauses('hudson.triggers.TimerTrigger$TimerTriggerCause').size() > 0 }
        }
      }
      steps { sh 'scripts/check_eval.sh' }
    }
  }
  post {
    always { sh 'docker logout ghcr.io || true' }
  }
}
