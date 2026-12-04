# ShopPulse — Production End-to-End DevOps Platform

**ShopPulse** is a real-world, cloud-native **Order Processing & Telemetry Microservice** engineered to demonstrate modern DevOps, DevSecOps, CI/CD automation, container hardening, Kubernetes autoscaling, and observability.

---

## Architecture Overview

```mermaid
flowchart LR
    Dev["Developer Push (GitHub)"] --> GH["GitHub Actions CI + GHCR"]
    Dev --> WH["GitHub Webhook"]
    WH --> JK["Jenkins Pipeline (Jenkinsfile)"]
    JK --> Test["Unit Tests + JUnit XML"]
    Test --> Build["Multi-Stage Docker Build"]
    Build --> Scan["Trivy Vulnerability Scan"]
    Scan --> Push["Container Registry (Docker Hub / GHCR)"]
    Push --> K8s["Kubernetes RollingUpdate (Zero-Downtime)"]
    K8s --> HPA["HPA Auto-Scaling (2 -> 10 Pods)"]
    K8s --> Prom["Prometheus /metrics + Grafana"]
```

---

## Key Features Included

| Area | What Is Implemented |
| :--- | :--- |
| **Microservice (`app/`)** | Python 3.12 REST API + SQLite persistence, live HTML dashboard, structured JSON logs, graceful `SIGTERM` shutdown |
| **Health & Telemetry** | Kubernetes `/healthz` (liveness), `/readyz` (readiness), `/metrics` (Prometheus exposition format), `/api/stress` (HPA load demo) |
| **Docker (`Dockerfile`)** | Multi-stage build, non-root `appuser`, pinned `python:3.12-slim`, `.dockerignore`, built-in `HEALTHCHECK` |
| **Jenkins (`Jenkinsfile`)** | Declarative 8-stage pipeline: SCM -> JUnit Tests -> Compile Check -> Docker Build -> Trivy Scan -> Push -> K8s Rollout + Auto-Rollback -> Smoke Test |
| **GitHub (`ci-cd.yml`)** | Automated CI tests, GHCR image build/push, Trivy scan, and `kubeconform` Kubernetes YAML validation |
| **Kubernetes (`k8s/`)** | Dedicated `Namespace`, `ConfigMap`, `Secret`, `Deployment` (zero-downtime `RollingUpdate`, securityContext, probes, topology spread), `Service`, `Ingress`, `HPA`, `PDB` |
| **Monitoring (`monitoring/`)** | `docker-compose.yml` bringing up ShopPulse + Prometheus + Grafana together |

---

## Quick Start (Local Run Without Docker)

Verify the application and automated tests with Python 3.12:

```powershell
# 1. Run all unit & integration tests (generates JUnit XML report)
python scripts/run_tests_junit.py test-results.xml

# 2. Start the microservice locally
python -m app.server
```

Open **http://localhost:8080** in your browser to view the live ShopPulse dashboard.

---

## 1. Deploy with Docker & Monitoring Stack

```bash
# Build and start ShopPulse + Prometheus + Grafana
docker compose up -d --build

# Verify running containers
docker compose ps
```

- **App Dashboard:** `http://localhost:8080`
- **Prometheus:** `http://localhost:9090`
- **Grafana:** `http://localhost:3000` (default: `admin` / `admin_change_me`)

---

## 2. Deploy & Auto-Scale on Kubernetes (Minikube / Kind / Docker Desktop K8s)

```bash
# 1. Enable metrics-server (required for HPA)
minikube addons enable metrics-server

# 2. Apply all production manifests
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secret.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml
kubectl apply -f k8s/hpa.yaml
kubectl apply -f k8s/pdb.yaml

# 3. Verify pods & HPA status
kubectl -n shoppulse get pods,svc,hpa,pdb
```

### Live Kubernetes Auto-Scaling Demo (Show this in Interviews!)

Terminal 1 — watch pods and HPA scale in real time:
```bash
kubectl -n shoppulse get hpa,pods -w
```

Terminal 2 — generate CPU load across pods:
```bash
python scripts/load_test.py --url http://localhost:30080 --requests 120 --concurrency 16 --duration-ms 600
```

You will see `shoppulse-hpa` scale replicas up from **2** toward **10** as CPU crosses **60%**, and `load_test.py` will print exact request counts served per pod hostname.

---

## 3. Set Up Jenkins CI/CD Pipeline

1. Start local Jenkins with Docker socket access:
   ```bash
   docker compose -f docker-compose.jenkins.yml up -d
   ```
2. Open `http://localhost:8081` and unlock Jenkins using the initial admin password:
   ```bash
   docker exec shoppulse-jenkins cat /var/jenkins_home/secrets/initialAdminPassword
   ```
3. Install recommended plugins + **Docker Pipeline** + **Kubernetes CLI** plugins.
4. Add Jenkins Credentials (`Manage Jenkins -> Credentials`):
   - `dockerhub-creds` (Username/Password for Docker Hub)
   - `kubeconfig-file` (Secret File containing your `~/.kube/config`)
5. Update `IMAGE_REPO` in [`Jenkinsfile`](Jenkinsfile) with your Docker Hub username.
6. Create a **Pipeline** job -> **Pipeline script from SCM** -> **Git** -> paste your GitHub repo URL -> enable **GitHub hook trigger for GITScm polling**.

---

## 4. Push to GitHub & Automate Deployments

```bash
git init
git add .
git commit -m "feat: initial ShopPulse DevOps CI/CD and Kubernetes platform"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/shoppulse-devops.git
git push -u origin main
```

Once pushed:
- **GitHub Actions** (`.github/workflows/ci-cd.yml`) runs unit tests, builds and scans the Docker image, pushes it to `ghcr.io/<your-username>/shoppulse-devops`, and validates all `k8s/` manifests automatically.
- Add a **GitHub Webhook** (`Settings -> Webhooks -> Add webhook`) pointing to `http://<YOUR_JENKINS_PUBLIC_URL>/github-webhook/` (`application/json`, `Just the push event`) so every `git push` triggers Jenkins end-to-end.
