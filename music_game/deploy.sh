#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="wonder"

export KUBECONFIG="${KUBECONFIG:-$(pwd)/k3s.yaml}"

eval $(ssh-agent -s)
ssh-add "${SSH_KEY_PATH:-$HOME/.ssh/id_ed25519}"
rm -f ~/.ssh/known_hosts

echo "Creating VMs and installing k3s..."
ansible-playbook build_infrastrucutre/create_bastion_and_workers.yaml
ansible-playbook build_infrastrucutre/install-k3s.yaml

echo "Applying namespace..."
kubectl apply -f k8s/00-namespace.yaml

echo "Applying secrets from Ansible Vaults..."
ansible-vault view secrets.vault.yaml | kubectl apply -f -
ansible-vault view spotify-secrets.vault.yaml | kubectl apply -f -

echo "Applying Kubernetes manifests..."
kubectl apply -f k8s/

echo "Waiting for deployments..."
for dep in redis rabbitmq app worker prefetcher nginx; do
  if kubectl -n "$NAMESPACE" get deployment "$dep" >/dev/null 2>&1; then
    kubectl -n "$NAMESPACE" rollout status "deployment/$dep"
  fi
done

echo "Deployment complete."
