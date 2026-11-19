#ssh key setup, must be before the playbooks
export SSH_KEY_PAIR=Boysens-Keys
export SSH_KEY_PATH=${SSH_KEY_PATH:-$HOME/.ssh/id_ed25519}

eval $(ssh-agent -s)
ssh-add $SSH_KEY_PATH

rm ~/.ssh/known_hosts

#check that the key pair exist
openstack keypair list


#build, tag and push image to repository
docker build -t visitor_counter .
docker tag visitor_counter gitlab.control.lth.se:5050/regler/frtn90/2026/agroup04/visitor_counter
docker login gitlab.control.lth.se:5050   #stores the credentials in ~/.docker/config.json
docker push gitlab.control.lth.se:5050/regler/frtn90/2026/agroup04/visitor_counter


#build bastion and workers and install k3s (fetches kubeconfig to ./k3s.yaml)
ansible-playbook create-bastion-and-workers.yaml
ansible-playbook install-k3s.yaml -i inventory.ini


#deploy visitor_counter to the cluster
export KUBECONFIG=./k3s.yaml

#secrets referenced by visitor_counter.yaml
#(create --dry-run | apply makes this safe to rerun if the secret already exists)
kubectl create secret generic clouds-yaml --from-file=clouds.yaml=./clouds.yaml \
  --dry-run=client -o yaml | kubectl apply -f -

#pull secret made from the docker login above
kubectl create secret generic gitlab-registry-credentials \
  --from-file=.dockerconfigjson=$HOME/.docker/config.json \
  --type=kubernetes.io/dockerconfigjson \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f visitor_counter.yaml
kubectl rollout restart deployment/visitor-counter   #pull the newest :latest image
kubectl rollout status deployment/visitor-counter --timeout=180s

kubectl get pods,svc -o wide

#print how to reach the cluster (only the bastion has a public IP)
BASTION_IP=$(awk '/^\[bastion\]/{getline; print $1}' inventory.ini)
echo "Bastion public IP: $BASTION_IP"
echo "SSH to bastion:    ssh ubuntu@$BASTION_IP"
