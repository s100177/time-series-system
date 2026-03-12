# 运维手册

## 1. 目录说明

- 根目录 `docker-compose.yml`：单机或测试环境完整编排，默认启动业务栈，可用 profile 启动监控与日志栈
- `deploy/k8s`：Kubernetes 资源清单，包含 `Deployment`、`Service`、`Ingress`、`ConfigMap`、`Secret` 与 PVC
- `deploy/monitoring`：Prometheus、Grafana、Alertmanager 和导出的告警规则
- `deploy/logging`：ELK Stack 与 Filebeat 采集配置
- `.github/workflows/ci-cd.yml`：GitHub Actions 流水线

## 2. Docker Compose 部署

### 2.1 前置条件

- Docker Engine 24+
- Docker Compose v2+
- 至少 4 CPU / 8 GB 内存

### 2.2 环境变量

建议以 `.env` 文件注入以下变量：

```bash
APP_ENV=production
LOG_LEVEL=INFO
POSTGRES_DB=time_series_system
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
SECRET_KEY=replace-with-a-long-random-string
JWT_EXPIRE_MINUTES=60
DEFAULT_ADMIN_EMAIL=admin@example.com
DEFAULT_ADMIN_PASSWORD=admin123
FRONTEND_PORT=80
TZ=Asia/Shanghai
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=admin
```

### 2.3 启动命令

仅启动业务栈：

```bash
docker compose up -d --build
```

增加监控：

```bash
docker compose --profile monitoring up -d --build
```

增加日志平台：

```bash
docker compose --profile logging up -d --build
```

全部启动：

```bash
docker compose --profile monitoring --profile logging up -d --build
```

### 2.4 访问入口

- 业务入口：`http://localhost/`
- 后端健康检查：`http://localhost/api/v1/healthz`
- Prometheus：`http://localhost:9090`
- Grafana：`http://localhost:3000`
- Kibana：`http://localhost:5601`

## 3. Kubernetes 部署

### 3.1 资源说明

- `namespace.yaml`：命名空间
- `configmap.yaml`：应用运行参数与 PostgreSQL 初始化 SQL
- `secret.yaml`：数据库与签名密钥
- `persistent-volume-claims.yaml`：应用共享存储与数据库存储
- `deployments.yaml`：后端、Worker、前端、Redis、PostgreSQL
- `services.yaml`：集群内服务发现
- `ingress.yaml`：统一域名入口

### 3.2 部署命令

```bash
kubectl apply -f deploy/k8s/namespace.yaml
kubectl apply -f deploy/k8s/configmap.yaml
kubectl apply -f deploy/k8s/secret.yaml
kubectl apply -f deploy/k8s/persistent-volume-claims.yaml
kubectl apply -f deploy/k8s/services.yaml
kubectl apply -f deploy/k8s/deployments.yaml
kubectl apply -f deploy/k8s/ingress.yaml
```

### 3.3 上线前需要替换

- `deploy/k8s/secret.yaml` 中的默认密钥
- `deploy/k8s/deployments.yaml` 中的镜像地址 `ghcr.io/example/...`
- `deploy/k8s/ingress.yaml` 中的业务域名 `time-series.local`
- `app-storage-pvc` 的 `ReadWriteMany` 存储类能力

## 4. GitHub Actions 流水线

流水线阶段：

- `test-backend`：安装 `backend/requirements.txt` 并执行 `pytest`
- `test-frontend`：安装前端依赖，执行 `npm run test` 和 `npm run build`
- `build-images`：为后端和前端构建镜像并推送到 GHCR
- `deploy`：在 `master` 分支 push 时应用 Kubernetes 清单并滚动更新镜像

需要配置的仓库 Secret：

- `KUBE_CONFIG_DATA`：base64 编码后的 kubeconfig

## 5. 监控与告警

### 5.1 指标采集

- `Prometheus` 采集自身、Node Exporter、cAdvisor、Postgres Exporter、Redis Exporter
- `Blackbox Exporter` 通过健康检查探测 `backend` 和 `frontend`
- `Grafana` 自动加载 Prometheus 数据源和系统概览看板

### 5.2 默认告警

- `BackendUnavailable`
- `FrontendUnavailable`
- `RedisDown`
- `PostgresDown`
- `HighContainerCpuUsage`
- `HighHostMemoryUsage`

### 5.3 告警落地建议

当前 `Alertmanager` 使用占位 webhook。上线前应替换为企业微信、钉钉、Slack 或 PagerDuty 接收端。

## 6. 日志管理

日志链路：

```text
Docker Container Logs -> Filebeat -> Logstash -> Elasticsearch -> Kibana
```

说明：

- 容器日志以标准输出为主，便于统一采集
- Logstash 会尝试解析 JSON 日志，并补充容器元数据
- Kibana 默认连接本地单节点 Elasticsearch

## 7. 日常运维

### 7.1 健康检查

- 后端：`curl http://localhost/api/v1/healthz`
- 前端：`curl http://localhost/healthz`
- Redis：`docker compose exec redis redis-cli ping`
- PostgreSQL：`docker compose exec postgres pg_isready -U postgres`

### 7.2 扩缩容

- Compose 环境可通过 `docker compose up -d --scale worker=2`
- Kubernetes 环境可通过 `kubectl scale deployment/worker -n time-series-system --replicas=2`

### 7.3 备份建议

- PostgreSQL 每日全量备份
- `app_storage` 中的 `raw`、`models`、`predictions` 目录至少每日增量备份
- Grafana 与 Elasticsearch 数据卷纳入平台级备份

## 8. 风险说明

- 当前 Kubernetes 中 `postgres` 和 `redis` 采用 `Deployment`，适合示例和轻量环境；正式生产更建议改为 `StatefulSet`
- `Alertmanager`、镜像地址、密钥和域名均为模板值，需要在上线前替换
- ELK 与监控栈资源占用较高，单机环境建议按需启用 profile
