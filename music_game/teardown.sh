#!/usr/bin/env bash
set -euo pipefail

export KUBECONFIG="${KUBECONFIG:-$(pwd)/build_infrastrucutre/k3s.yaml}"

echo "Tearing down Kubernetes resources..."
kubectl delete -f k8s/ --ignore-not-found || true

echo "Deleting OpenStack VMs..."
for vm in bastion-vm worker-vm-1 worker-vm-2; do
  openstack server delete "$vm" 2>/dev/null || true
done

echo "Teardown complete."
