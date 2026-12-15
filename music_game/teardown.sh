#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

# use the cluster's k3s.yaml unless KUBECONFIG is already set
if [ -z "${KUBECONFIG:-}" ] && [ -f k3s.yaml ]; then
  export KUBECONFIG="$PWD/k3s.yaml"
fi

NAMESPACE="wonder"
K8S_DIR="./k8s"

echo "Removing Kubernetes manifests..."
kubectl delete -f "$K8S_DIR/" --ignore-not-found

echo "Deleting namespace '$NAMESPACE' (and its secrets)..."
kubectl delete namespace "$NAMESPACE" --ignore-not-found

echo "Removing Prometheus and Grafana..."
if kubectl get namespace monitoring >/dev/null 2>&1; then
  helm uninstall monitoring --namespace monitoring --ignore-not-found --wait
  kubectl delete namespace monitoring --ignore-not-found
fi
# helm leaves these behind
kubectl -n kube-system delete service monitoring-kube-prometheus-kubelet --ignore-not-found
crds=$(kubectl get crd -o name | grep 'monitoring.coreos.com' || true)
if [ -n "$crds" ]; then
  kubectl delete $crds
fi

echo "Teardown complete."
