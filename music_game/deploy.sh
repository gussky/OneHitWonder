#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

NAMESPACE="wonder"
K8S_DIR="./k8s"

kubectl apply -f "$DIR/00-namespace.yaml"

echo "Creating namespace '$NAMESPACE'..."
kubectl apply -f "$K8S_DIR/00-namespace.yaml"

# 3. Log in to GitLab Container Registry (if secret not already created)
if ! kubectl -n "$NAMESPACE" get secret gitlab-registry-credentials >/dev/null 2>&1; then
  echo ""
  echo "=== GitLab Container Registry Login ==="
  read -rp "GitLab username: " GITLAB_USER
  read -rsp "GitLab personal access token: " GITLAB_TOKEN
  echo ""

  kubectl -n "$NAMESPACE" create secret docker-registry gitlab-registry-credentials \
    --docker-server=gitlab.control.lth.se:5050 \
    --docker-username="$GITLAB_USER" \
    --docker-password="$GITLAB_TOKEN"
fi

ansible-vault view spotify-secrets.vault.yaml | kubectl apply -f -

echo ""
echo "Applying Kubernetes manifests..."
kubectl apply -f "$K8S_DIR/"

echo ""
echo "Waiting for deployments to start..."
for dep in redis rabbitmq app worker prefetcher nginx; do
  kubectl -n "$NAMESPACE" rollout status "deployment/$dep"
done

echo "Deployment complete! Frontend is exposed on NodePort 30081."
