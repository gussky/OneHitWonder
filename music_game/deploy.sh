#!/usr/bin/env bash
# Usage: ./deploy.sh [image tag]
# The tag is a commit that CI has built. Default: the latest commit on origin/main.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

# use the cluster's k3s.yaml unless KUBECONFIG is already set
if [ -z "${KUBECONFIG:-}" ] && [ -f k3s.yaml ]; then
  export KUBECONFIG="$PWD/k3s.yaml"
fi

for tool in kubectl ansible-vault helm; do
  command -v "$tool" >/dev/null || { echo "ERROR: $tool is not installed" >&2; exit 1; }
done

NAMESPACE="wonder"
K8S_DIR="./k8s"
TAG="${1:-$(git rev-parse --short=8 origin/main)}"

echo "Creating namespace '$NAMESPACE'..."
kubectl apply -f "$K8S_DIR/00-namespace.yaml"

if ! kubectl -n "$NAMESPACE" get secret gitlab-registry-credentials >/dev/null 2>&1; then
  echo ""
  echo "=== GitLab Container Registry Login ==="
  read -rp "GitLab username: " GITLAB_USER
  read -rsp "GitLab personal password: " GITLAB_PASSWORD
  echo ""

  kubectl -n "$NAMESPACE" create secret docker-registry gitlab-registry-credentials \
    --docker-server=gitlab.control.lth.se:5050 \
    --docker-username="$GITLAB_USER" \
    --docker-password="$GITLAB_PASSWORD"
fi

ansible-vault view spotify-secrets.vault.yaml | kubectl apply -f -

echo ""
echo "Labeling cluster nodes (bastion / worker)..."
kubectl label nodes -l node-role.kubernetes.io/control-plane node-role=bastion --overwrite
kubectl label nodes -l '!node-role.kubernetes.io/control-plane' node-role=worker --overwrite

echo ""
echo "Applying Kubernetes manifests with image tag '$TAG'..."
# our own images say :latest in the manifests, replace that with the exact version
for file in "$K8S_DIR"/*.yaml; do
  sed -E "s#(/agroup04/[a-z]+):latest#\1:$TAG#" "$file" | kubectl apply -f -
done

echo ""
echo "Waiting for deployments to start..."
for dep in redis rabbitmq app worker prefetcher nginx; do
  kubectl -n "$NAMESPACE" rollout status "deployment/$dep"
done

echo ""
echo "Installing Prometheus and Grafana (takes a few minutes the first time)..."
helm upgrade --install monitoring kube-prometheus-stack \
  --repo https://prometheus-community.github.io/helm-charts --version 96.2.2 \
  --namespace monitoring --create-namespace \
  -f monitoring/values.yaml --wait --timeout 10m
kubectl apply -f monitoring/worker-podmonitor.yaml

echo ""
echo "Deployment complete! Frontend is exposed on NodePort 30081."
echo "Run ./grafana.sh to open Grafana (queries are listed in the README)."
