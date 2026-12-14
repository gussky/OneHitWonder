#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

NAMESPACE="wonder"
K8S_DIR="./k8s"

echo "Removing Kubernetes manifests..."
kubectl delete -f "$K8S_DIR/" --ignore-not-found

echo "Deleting namespace '$NAMESPACE' (and its secrets)..."
kubectl delete namespace "$NAMESPACE" --ignore-not-found

echo "Teardown complete."
