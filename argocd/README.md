# GitOps Deployment with Argo CD & Observability (Prometheus + Grafana)

This directory manages declarative GitOps delivery for the **Retail Store** microservices and the **Prometheus + Grafana** observability stack using the Argo CD **App-of-Apps** pattern.

## Structure

- `argocd/project.yaml` — `AppProject` (`retail-store`) scoping allowed Git/Helm sources and target namespaces (`retail-store`, `monitoring`, `argocd`).
- `argocd/root-app.yaml` — Root `Application` watching `argocd/applications/`.
- `argocd/applications/monitoring-app.yaml` — Sync wave `0`: installs `kube-prometheus-stack` (Prometheus, Alertmanager, Grafana, kube-state-metrics, node-exporter) using `monitoring/kube-prometheus-stack-values.yaml`.
- `argocd/applications/retail-store-app.yaml` — Sync wave `1`: deploys `helm/retail-store` with `values.yaml` + `values-prod.yaml`, including `ServiceMonitor`s, `PrometheusRule` alerts, and an auto-provisioned Grafana dashboard.
- `argocd/applications/argocd-monitoring-app.yaml` — Sync wave `1`: scrapes Argo CD controller, server, and repo-server metrics into Prometheus.

## Before Deploying

1. Update `imageRegistry` in `helm/retail-store/values-prod.yaml` (replace `YOUR_DOCKERHUB_USERNAME` with your Docker Hub username).
2. If you forked this repository, update `repoURL` in `argocd/project.yaml`, `argocd/root-app.yaml`, and `argocd/applications/*.yaml`.

## Quick Start

### 1. Install Argo CD

```bash
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl rollout status deployment/argocd-server -n argocd --timeout=300s
```

### 2. Bootstrap the AppProject and Root App

```bash
kubectl apply -f argocd/project.yaml
kubectl apply -f argocd/root-app.yaml
```

Argo CD will automatically sync `kube-prometheus-stack` first (wave `0`), followed by `retail-store` and `argocd-monitoring` (wave `1`).

### 3. Access the Dashboards

#### Argo CD UI

```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo
kubectl port-forward svc/argocd-server -n argocd 8080:443
# Open https://localhost:8080 (username: admin)
```

#### Grafana UI

```bash
kubectl -n monitoring get secret kube-prometheus-stack-grafana -o jsonpath="{.data.admin-password}" | base64 -d; echo
kubectl port-forward svc/kube-prometheus-stack-grafana -n monitoring 3000:80
# Open http://localhost:3000 (username: admin)
# Dashboard "Retail Store Microservices Overview" is auto-provisioned via sidecar ConfigMap.
```

#### Prometheus UI

```bash
kubectl port-forward svc/kube-prometheus-stack-prometheus -n monitoring 9090:9090
# Open http://localhost:9090 -> Status -> Targets to verify all 5 microservices and Argo CD targets are UP.
```

## Metrics Scraped

| Service  | Runtime      | Endpoint              | Selector Label                        |
| -------- | ------------ | --------------------- | ------------------------------------- |
| UI       | Java (Spring)| `/actuator/prometheus`| `monitoring-type: spring-boot`        |
| Cart     | Java (Spring)| `/actuator/prometheus`| `monitoring-type: spring-boot`        |
| Orders   | Java (Spring)| `/actuator/prometheus`| `monitoring-type: spring-boot`        |
| Catalog  | Go (Gin)     | `/metrics`            | `monitoring-type: prometheus-default` |
| Checkout | Node.js      | `/metrics`            | `monitoring-type: prometheus-default` |
