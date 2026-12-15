#!/usr/bin/env bash
set -euo pipefail

TAG="${1:-latest}"
NAMESPACE="wonder"
REGISTRY="gitlab.control.lth.se:5050/regler/frtn90/2026/agroup04/music_game"

echo "Rolling out tag '$TAG' in namespace '$NAMESPACE'..."

kubectl -n "$NAMESPACE" set image deployment/app app="$REGISTRY/app:$TAG"
kubectl -n "$NAMESPACE" set image deployment/worker worker="$REGISTRY/worker:$TAG"
kubectl -n "$NAMESPACE" set image deployment/nginx nginx="$REGISTRY/frontend:$TAG"
kubectl -n "$NAMESPACE" set image deployment/prefetcher prefetcher="$REGISTRY/prefetcher:$TAG"

if [ "$TAG" = "latest" ]; then
  for dep in app worker nginx prefetcher; do
    kubectl -n "$NAMESPACE" rollout restart "deployment/$dep"
  done
fi

for dep in app worker nginx prefetcher; do
  kubectl -n "$NAMESPACE" rollout status "deployment/$dep"
done

echo "Rolling update to '$TAG' complete!"
