# ShopPulse — DevOps Interview Presentation & Q&A Guide

Use this guide to present **ShopPulse** confidently in DevOps / Cloud / SRE / Platform Engineer interviews.

---

## 2-Minute Elevator Pitch (Say This First!)

> *"I built **ShopPulse**, a containerized order-processing and telemetry microservice with a full DevSecOps CI/CD pipeline. Every commit to GitHub automatically triggers unit tests, a multi-stage non-root Docker build, a Trivy vulnerability scan that blocks CRITICAL/HIGH CVEs, and a zero-downtime Kubernetes rolling deployment with automatic rollback on failure. In Kubernetes, I configured liveness/readiness/startup probes, PodDisruptionBudgets, topology spread constraints, and an HPA v2 policy that auto-scales from 2 to 10 pods under CPU/memory pressure—all monitored via a custom `/metrics` endpoint scraped by Prometheus and visualized in Grafana."*

---

## Top Interview Questions & Strong Answers

### 1. Why did you use a multi-stage Dockerfile and a non-root user?
- **Multi-stage build (`builder` -> `runtime`):** Keeps build/test artifacts out of the final runtime image, shrinking attack surface and image size.
- **Non-root (`appuser`) + `readOnlyRootFilesystem: true` in K8s:** Follows least-privilege container security. Even if an attacker exploits the app process, they cannot gain root or modify `/app` binaries inside the container.

### 2. How does your Jenkins pipeline ensure zero-downtime deployment and safe rollbacks?
- In [`k8s/deployment.yaml`](k8s/deployment.yaml), `strategy.type: RollingUpdate` uses `maxSurge: 1` and `maxUnavailable: 0`. Kubernetes starts a new pod and waits for its `readinessProbe` (`/readyz`, which checks database connectivity) to return `200 OK` before terminating any old pod.
- The app also handles `SIGTERM` gracefully by marking `/readyz` as not ready and cleanly shutting down HTTP connections.
- In [`Jenkinsfile`](Jenkinsfile), `kubectl rollout status --timeout=120s` verifies the rollout; if it fails, `kubectl rollout undo` automatically rolls back to the last healthy revision.

### 3. How does Kubernetes HorizontalPodAutoscaler (HPA) work in your project?
- [`k8s/hpa.yaml`](k8s/hpa.yaml) uses `autoscaling/v2` targeting CPU utilization (`60%`) and Memory (`75%`) with `minReplicas: 2` and `maxReplicas: 10`.
- Notice that `requests` (`100m` CPU, `128Mi` RAM) are explicitly defined in `deployment.yaml`—HPA cannot compute percentage utilization without resource `requests`.
- I also configured `scaleUp` (`stabilizationWindowSeconds: 15`) and `scaleDown` (`stabilizationWindowSeconds: 60`) policies to react quickly to traffic spikes while preventing pod thrashing.

### 4. What is the difference between `/healthz` and `/readyz` in your app?
- **`/healthz` (Liveness Probe):** Checks if the process is alive. If it stops responding, kubelet restarts the container.
- **`/readyz` (Readiness Probe):** Checks if the app is ready to serve traffic (verifies SQLite DB connectivity and graceful-shutdown state). If it returns `503`, Kubernetes removes the pod from Service endpoints without killing it.
- **`startupProbe`:** Protects slow-starting pods from being prematurely killed by liveness checks.

### 5. Why did you add a `PodDisruptionBudget` (`pdb.yaml`)?
- During voluntary cluster operations like node upgrades or `kubectl drain`, `minAvailable: 1` guarantees Kubernetes will never evict all ShopPulse pods simultaneously, preserving availability.

### 6. How did you implement DevSecOps in the CI/CD pipeline?
- **Pipeline Gate:** Stage 5 in `Jenkinsfile` runs **Trivy** (`--exit-code 1 --severity CRITICAL,HIGH`) before pushing the image to the registry. Vulnerable images never reach Kubernetes.
- **K8s Hardening:** `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `runAsNonRoot: true`, `readOnlyRootFilesystem: true`.
- **Manifest Validation:** GitHub Actions runs `kubeconform --strict` on `k8s/` to catch invalid schema or deprecated APIs before merge.
- **Secrets Management:** Credentials live in Jenkins Credential Store / GitHub Secrets (`GITHUB_TOKEN`) and Kubernetes `Secret` objects—never committed in source code.

---

## Live Demo Checklist (5-Minute Walkthrough)

1. **Show Code & Architecture:** Walk through `app/server.py`, `Dockerfile`, `Jenkinsfile`, and `k8s/`.
2. **Run Tests Locally:** `python scripts/run_tests_junit.py test-results.xml`.
3. **Show Live UI & Metrics:** Open `http://localhost:8080`, create an order, inspect `/metrics`.
4. **Demonstrate Scaling:** Run `kubectl -n shoppulse get hpa,pods -w` alongside `python scripts/load_test.py` and show pods scaling up and load balancing across different `pod_name` values.
