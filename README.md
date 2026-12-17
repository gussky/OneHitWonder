# `Wonder`, the Crowd-Rarity Music Trivia

IP: http://129.192.69.2:30081/

A cloud, microservices-based **Crowd-Rarity Music Trivia** web application deployed on a K3s Kubernetes cluster on OpenStack. Players view daily music questions, submit guesses, and earn rarity scores based on how unique their song choice is compared to other players and global listens.
![alt text](image-2.png)
![alt text](image-1.png)
![alt text](image.png)
---

## 1. Description & Microservices

The system is split into microservices running in the `wonder` Kubernetes namespace:

| Service                       | Role                                                                                                                                                                                                               | Location                                                                                                                             |
| :---------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------- |
| **Frontend (`nginx`)**        | Serves the web UI (`index.html`) on NodePort `30081` and proxies API routes (`/questions`, `/submissions`, `/leaderboard`, etc.) to `app`.                                                                         | [`music_game/frontend/`](music_game/frontend/), [`music_game/k8s/51-nginx-deployment.yaml`](music_game/k8s/51-nginx-deployment.yaml) |
| **API Service (`app`)**       | Python/Connexion REST API implementing [`music_game/api/openapi.yaml`](music_game/api/openapi.yaml). Reads prompts/submissions/leaderboards from Redis and publishes new submissions to RabbitMQ (`202 Accepted`). | [`music_game/api/api.py`](music_game/api/api.py), [`music_game/app/app.py`](music_game/app/app.py)                                   |
| **Scoring Worker (`worker`)** | Consumes queued submission jobs from RabbitMQ, checks Redis cache, if missed then queries Spotify & Deezer APIs, computes rarity scores, and updates Redis (`submission:<id>`, `song:...`, `leaderboard:...`).     | [`music_game/worker/worker.py`](music_game/worker/worker.py)                                                                         |
| **Prefetcher (`prefetcher`)** | Background service that choose daily questions from `questions.json` and prefetches answers into Redis.                                                                                                            | [`music_game/prefetcher/prefetcher.py`](music_game/prefetcher/prefetcher.py)                                                         |
| **Message Bus (`rabbitmq`)**  | Decouples API request handling from background verification/scoring via the `jobs` queue.                                                                                                                          | [`music_game/k8s/20-rabbitmq.yaml`](music_game/k8s/20-rabbitmq.yaml)                                                                 |
| **Data Store (`redis`)**      | In-memory store holding daily questions, cached song metadata, submission states/scores, and sorted-set leaderboards.                                                                                              | [`music_game/k8s/10-redis.yaml`](music_game/k8s/10-redis.yaml)                                                                       |

---

## 2. Architecture Diagram

```mermaid
flowchart LR
    Client["Browser / External Workload Generator"]
    NGINX["NGINX Frontend (NodePort :30081)"]
    API["API Service (Connexion / Flask :5000)"]
    MQ["RabbitMQ Message Bus (AMQP :5672)"]
    Worker["Scoring Workers (Replicas: 2+)"]
    Prefetcher["Prefetcher"]
    Redis["Redis Data Store (:6379)"]
    MusicAPI["External Music APIs (Spotify / Deezer)"]

    Client -->|"HTTP :30081"| NGINX
    NGINX -->|"Static UI"| Client
    NGINX -->|"api"| API
    API -->|"Publish Job"| MQ
    API -->|"Read Questions, Leaderboard"| Redis
    Redis --> |"Score"| API
    MQ -->|"Consume Job"| Worker
    Worker -->|"Verify & Fetch Popularity"| MusicAPI
    Worker -->|"Cache Song, Update Score & Leaderboard"| Redis
    Prefetcher -->|"Seed Daily Questions & Cache"| Redis
```

---

## 3. How to Run

### Option A: Local Development (Docker Compose)

1. From `music_game/`, start the entire stack (Redis, RabbitMQ, App, Worker, Prefetcher, Frontend):
   ```bash
   cd music_game
   docker compose up --build
   ```
2. Access the services locally:
   - **Frontend & API:** `http://localhost:8080`
   - **API directly:** `http://localhost:5001`
   - **RabbitMQ Management UI:** `http://localhost:15672` (`guest` / `guest`)
3. Run the automated test suite:
   ```bash
   pytest
   ```

### Option B: Kubernetes Deployment on OpenStack (K3s)

Full infrastructure and cluster deployment steps are documented in [`music_game/build_infrastrucutre/steps.md`](music_game/build_infrastrucutre/steps.md):

1. **Export OpenStack SSH keypair** and provision the bastion, worker VMs, and load generator VM:
   ```bash
   export SSH_KEY_PAIR=*your-key*
   export SSH_KEY_PATH=${SSH_KEY_PATH:-$HOME/.ssh/id_ed25519}
   cd music_game
   *add script command*
   ```
2. **Apply namespace, encrypted secrets, and Kubernetes manifests:**
   ```bash
   export KUBECONFIG=../k3s.yaml
   kubectl apply -f k8s/
   ```
3. **CI/CD & Rolling Updates:**
   Pushing to `main` triggers [`.gitlab-ci.yml`](.gitlab-ci.yml), which builds and pushes `app`, `worker`, and `frontend` images to the GitLab Container Registry (`gitlab.control.lth.se:5050`). Every image is tagged with its commit SHA. When the pipeline is green, run `./rolling-update.sh` from `music_game/` to roll out the latest commit on `main`, or `./rolling-update.sh <tag>` for a specific version.

### Monitoring with Prometheus and Grafana

`deploy.sh` also installs Prometheus and Grafana (requires `helm`). Open Grafana from `music_game/` with:
```bash
./grafana.sh
```
The login is in [`music_game/monitoring/values.yaml`](music_game/monitoring/values.yaml). In **Explore**, choose the Prometheus data source, switch the query from **Builder** to **Code**, and paste one of these:

**Jobs per second, by result** (`scored`, `rejected` or `failed`)
```promql
sum by (result) (rate(worker_jobs_total[2m]))
```

**Time per job, 95th percentile in seconds** (use `0.5` for the median)
```promql
histogram_quantile(0.95, sum by (le) (rate(worker_job_seconds_bucket[2m])))
```

**Cache lookups per second** (`miss` = Spotify was asked, `not_found` = remembered from an earlier failed search)
```promql
sum by (result) (rate(worker_cache_total[2m]))
```

**Cache hit rate, last hour** (share of answers that did not need Spotify)
```promql
sum(increase(worker_cache_total{result=~"hit|not_found"}[1h])) / sum(increase(worker_cache_total[1h]))
```

**Spotify searches per minute, by status** (`429` = blocked by the quota)
```promql
60 * sum by (status) (rate(worker_spotify_searches_total[2m]))
```

**Pods per service** (shows the autoscaling)
```promql
sum by (deployment) (kube_deployment_status_replicas_ready{namespace="wonder", deployment=~"app|worker|nginx"})
```

**CPU per service, in cores**
```promql
sum by (container) (rate(container_cpu_usage_seconds_total{namespace="wonder", container=~"app|worker|nginx"}[2m]))
```

---

## 4. Cloud-Native Architecture and Twelve-Factor Compliance

The `music_game` platform is engineered around the Twelve-Factor App to ensure portability, maintainability, and resilience in a cloud-native environment. The codebase is stored in GitLab, where all the services (`app`, `worker`, `prefetcher`, and `frontend`) can be found. Every service declares its dependencies in `requirements.txt` files (`music_game/app/requirements.txt`, `music_game/worker/requirements.txt`, and `music_game/prefetcher/requirements.txt`) and isolates them inside Docker images. Because both local development (`docker-compose.yml`) and production (`k8s/`) rely on the exact same Dockerfiles, Redis, and RabbitMQ topologies, the local development setup closely matches the live production environment.

Configuration and backing services are seperated from the application logic. Environment variables and credentials are kept out of the codebase with Kubernetes ConfigMaps ([`05-env.yaml`](music_game/k8s/05-env.yaml), [`50-nginx-configmap.yaml`](music_game/k8s/50-nginx-configmap.yaml)) and Secrets (`app-secrets`, `spotify-secrets`, and `gitlab-registry-credentials`, encrypted in `secrets.vault.yaml`). State services such as Redis and RabbitMQ are attached with (`REDIS_HOST=redis`, `RABBIT_HOST=rabbitmq`), allowing them to be swapped without modifying application code. Each service exports its own dedicated port (`app` on `5000`, `nginx` on `80`/`30081`, `redis` on `6379`, and `rabbitmq` on `5672`).

The deployment enforces a separation between build, release, and run stages. GitLab CI builds immutable, tagged Docker images (`:$CI_COMMIT_SHORT_SHA` and `:latest`), which Kubernetes combines with ConfigMaps and Secrets before K3s executes the containers. The `app`, `worker`, and `frontend` components run as completely stateless processes, giving all states to Redis and RabbitMQ. This lack of state enables horizontal scaling: the cluster scales by adding pod replicas to the `app` and `worker`.

---

## 5. Requirements

### Design, Microservices, and Data Flow

Before implementation, the system's architecture were defined in this project plan, complete with a high-level architecture diagram, OpenAPI 3.0 specifications in [`music_game/api/openapi.yaml`](music_game/api/openapi.yaml) and [`music_game/openapi.yaml`](music_game/openapi.yaml), and internal Redis and job schemas in [`music_game/format_redis.txt`](music_game/format_redis.txt) and [`music_game/format_job.txt`](music_game/format_job.txt). The application uses more than three-microservice by coordinating four interacting services (`nginx`/`frontend`, `app`, `worker`, and `prefetcher`) alongside two core infrastructure services (`rabbitmq` and `redis`) Communication between `app` and `worker` is asynchronous through a RabbitMQ message bus (`jobs` queue), while Redis is the data store, holding questions, the song cache, submissions, and leaderboards. Users interact with the system through a web interface ([`music_game/frontend/index.html`](music_game/frontend/index.html)) served alongside the Connexion OpenAPI endpoints via NGINX on `NodePort 30081`.

### Infrastructure, Configuration, and Scripted Lifecycle

The entire platform runs on a self-deployed K3s Kubernetes cluster on top of OpenStack IaaS. Virtual machines (`bastion-vm`, `worker-vm-1`, `worker-vm-2`, and `load-generator-vm`) are created via Ansible ([`create_bastion_and_workers.yaml`](music_game/build_infrastrucutre/create_bastion_and_workers.yaml)), followed by K3s installation via [`install-k3s.yaml`](music_game/build_infrastrucutre/install-k3s.yaml). All runtime configuration parameters and credentials are stored using the `env` and `nginx-conf` ConfigMaps and encrypted Kubernetes Secrets (`secrets.vault.yaml`). To satisfy the requirement for zero manual intervention, the Ansible playbooks and Kubernetes manifests in `music_game/` automate the creating and teardown, implemented in `deploy.sh` and `teardown.sh` scripts.

### Workload Testing, CI/CD, and Operational Resilience

To validate performance and autoscaling, an external `load-generator-vm` is created outside the K3s cluster in [`create_bastion_and_workers.yaml`](music_game/build_infrastrucutre/create_bastion_and_workers.yaml). This generator dynamically adjusts incoming traffic while reporting uptime (request success rate) and latency. Delivery is handled through [`.gitlab-ci.yml`](.gitlab-ci.yml), which automatically builds and pushes updated container images whenever code is committed and pushed to `main`, enabling scripted, zero-downtime rolling updates on the cluster. Because the `app` and `worker` pods are stateless and replicated across both `worker-vm-1` and `worker-vm-2`, the system dynamically autoscales under load and remains resilient when individual pods are terminated or an entire worker node becomes non-functional.
