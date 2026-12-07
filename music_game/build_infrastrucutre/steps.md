# run playbooks:
    ansible-playbook build_infrastrucutre/create_bastion_and_workers.yaml
    ansible-playbook build_infrastrucutre/install-k3s.yaml

# set sshkeys and export kube credentials
    #ssh key setup, must be before the playbooks
    export SSH_KEY_PAIR=Boysens-Keys
    export SSH_KEY_PATH=${SSH_KEY_PATH:-$HOME/.ssh/id_ed25519}

    eval $(ssh-agent -s)
    ssh-add $SSH_KEY_PATH

    rm ~/.ssh/known_hosts

# put secrets
## 1. GitLab registry pull secret (use your GitLab username & deploy token / password)
    kubectl -n wonder create secret docker-registry gitlab-registry-credentials \
    --docker-server=gitlab.control.lth.se:5050 \
    --docker-username="<GITLAB_USERNAME>" \
    --docker-password="<GITLAB_TOKEN_OR_PASSWORD>"

## 2. App/RabbitMQ credentials secret (needed by rabbitmq, app, and worker)
    kubectl -n wonder create secret generic app-secrets \
    --from-literal=RABBIT_USER="user" \
    --from-literal=RABBIT_PASS="<YOUR_PASSWORD>"

# deploy to the cluster (run from music_game/ after every rebuild):
    export KUBECONFIG=../k3s.yaml
    kubectl apply -f k8s/00-namespace.yaml
    ansible-vault view secrets.vault.yaml | kubectl apply -f -
    kubectl apply -f k8s/

A new cluster has no secrets, so they are kept encrypted in secrets.vault.yaml
(RabbitMQ login and GitLab registry token). The namespace has to exist before
they can be added. ansible-vault asks for the vault password.
