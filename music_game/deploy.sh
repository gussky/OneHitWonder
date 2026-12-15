#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

NAMESPACE="wonder"
K8S_DIR="./k8s"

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
echo "Applying Kubernetes manifests..."
kubectl apply -f "$K8S_DIR/"

echo ""
echo "Waiting for deployments to start..."
for dep in redis rabbitmq app worker prefetcher nginx; do
  kubectl -n "$NAMESPACE" rollout status "deployment/$dep"
done

echo "Deployment complete! Frontend is exposed on NodePort 30081."
