#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

NAMESPACE="wonder"
K8S_DIR="./k8s"

if ! kubectl cluster-info >/dev/null 2>&1; then
  echo "Error: Cannot connect to a Kubernetes cluster." >&2
  echo "Make sure KUBECONFIG is set (e.g. export KUBECONFIG=/path/to/k3s.yaml)." >&2
  exit 1
fi

echo "Removing Kubernetes manifests..."
kubectl delete -f "$K8S_DIR/" --ignore-not-found

echo "Deleting namespace '$NAMESPACE' (and its secrets)..."
kubectl delete namespace "$NAMESPACE" --ignore-not-found

echo "Teardown complete."
