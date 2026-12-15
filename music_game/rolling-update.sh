#!/usr/bin/env bash
# usage: ./rolling-update.sh [image tag]
#The tag is a commit that CI has built. Defaults to latest commit on main
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

# use the cluster's k3s.yaml unless KUBECONFIG is already set
if [ -z "${KUBECONFIG:-}" ] && [ -f k3s.yaml ]; then
  export KUBECONFIG="$PWD/k3s.yaml"
fi

TAG="${1:-$(git rev-parse --short=8 origin/main)}"
NAMESPACE="wonder"
REGISTRY="gitlab.control.lth.se:5050/regler/frtn90/2026/agroup04"

echo "Rolling out tag '$TAG' in namespace '$NAMESPACE'..."

kubectl -n "$NAMESPACE" set image deployment/app app="$REGISTRY/app:$TAG"
kubectl -n "$NAMESPACE" set image deployment/worker worker="$REGISTRY/worker:$TAG"
kubectl -n "$NAMESPACE" set image deployment/nginx nginx="$REGISTRY/frontend:$TAG"
kubectl -n "$NAMESPACE" set image deployment/prefetcher prefetcher="$REGISTRY/prefetcher:$TAG"

for dep in app worker nginx prefetcher; do
  if ! kubectl -n "$NAMESPACE" rollout status "deployment/$dep" --timeout=180s; then
    kubectl -n "$NAMESPACE" get pods
    echo "ERROR: $dep did not start. ImagePullBackOff usually means CI hasn't built '$TAG' yet." >&2
    echo "Go back with: kubectl -n $NAMESPACE rollout undo deployment/<name>" >&2
    exit 1
  fi
done

echo "Rolling update to '$TAG' complete!"
