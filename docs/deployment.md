# 部署架构

## 1. 部署目标

一期采用 Docker Compose 在单机环境完成开发、测试和中小规模生产验证。部署设计需要满足以下目标：

- 前后端、数据库、消息队列、Worker 环境一致。
- 模型文件、原始数据、日志等关键产物可持久化。
- API 服务与异步任务服务可独立扩展和重启。
- 为后续迁移至 Kubernetes 保留容器边界和配置规范。

## 2. 部署拓扑

### 2.1 容器组成

- `nginx`：统一入口，代理前端静态资源与后端 API
- `frontend`：Vue 3 构建产物服务
- `backend`：FastAPI 应用服务
- `worker`：Celery Worker，执行预处理、训练、预测
- `scheduler`：Celery Beat，可选
- `redis`：Broker、Result Backend、短期缓存
- `postgres`：PostgreSQL + TimescaleDB

### 2.2 网络关系

```text
Browser
  -> nginx:80
     -> frontend:80
     -> backend:8000

backend
  -> redis:6379
  -> postgres:5432

worker / scheduler
  -> redis:6379
  -> postgres:5432
  -> shared storage volume
```

## 3. 部署分层说明

### 3.1 接入层

- 使用 `nginx` 暴露统一入口
- 静态资源和 API 统一域名，简化跨域配置
- 可按路径将 `/api/` 转发至 `backend:8000`

### 3.2 应用层

- `backend` 提供同步 API
- `worker` 执行异步业务
- `scheduler` 触发定时任务，例如清理、压缩、归档

### 3.3 数据层

- `postgres` 提供元数据与时序数据存储
- `redis` 提供消息队列和轻量缓存

### 3.4 存储层

- 原始文件、处理结果、模型权重、预测导出、日志均挂载宿主机卷
- `backend` 与 `worker` 共享相同目录结构

## 4. 挂载卷规划

建议目录：

- `./storage/raw:/app/storage/raw`
- `./storage/processed:/app/storage/processed`
- `./storage/models:/app/storage/models`
- `./storage/predictions:/app/storage/predictions`
- `./storage/logs:/app/storage/logs`
- `postgres_data:/var/lib/postgresql/data`
- `redis_data:/data`

目录用途：

- `raw`：上传原始文件
- `processed`：预处理结果
- `models`：模型权重和配置快照
- `predictions`：批量预测导出结果
- `logs`：应用日志、任务日志、训练日志

## 5. 环境变量规范

### 5.1 通用变量

- `APP_ENV`
- `APP_NAME`
- `LOG_LEVEL`
- `SECRET_KEY`
- `TZ`

### 5.2 后端与 Worker

- `DATABASE_URL`
- `REDIS_URL`
- `CELERY_BROKER_URL`
- `CELERY_RESULT_BACKEND`
- `STORAGE_ROOT`
- `RAW_DATA_ROOT`
- `PROCESSED_DATA_ROOT`
- `MODEL_ROOT`
- `PREDICTION_ROOT`
- `LOG_ROOT`
- `JWT_EXPIRE_MINUTES`

### 5.3 算法运行时

- `TSLIB_ROOT`
- `PYTORCH_DEVICE`
- `TRAINING_MAX_CONCURRENCY`
- `PREDICTION_BATCH_SIZE`

## 6. 服务运行约束

### 6.1 Backend

- 至少 2 个进程或线程配置用于提高吞吐
- 不执行长耗时计算
- 启动时完成数据库连接、Redis 连接和配置合法性校验

### 6.2 Worker

- 建议按队列拆分并发
- `training` 队列应独立部署，避免阻塞轻量任务
- 如果存在 GPU 环境，训练 Worker 应与普通 Worker 分离

### 6.3 PostgreSQL

- 启用 TimescaleDB 扩展
- 开启定期备份
- 根据数据量调整 shared buffers、work mem 等参数

### 6.4 Redis

- 用于队列与短期缓存，不保存核心业务真相
- 需要配置持久化策略与内存上限

## 7. 观测与运维建议

### 7.1 健康检查

- `backend`：检查 `/healthz` 与 `/readyz`
- `worker`：检查 Celery ping 或自定义心跳
- `postgres`：检查连接与扩展可用性
- `redis`：检查 `PING`

### 7.2 日志

- 应用日志输出到标准输出，容器平台统一采集
- 训练日志和任务明细日志同时落到共享卷
- 日志必须包含 `request_id` 或 `task_id`

### 7.3 监控指标

- API QPS、延迟、错误率
- 队列积压、任务成功率、重试率
- 数据库连接数、慢查询、磁盘占用
- CPU、内存、GPU、卷空间

## 8. 安全要求

- `.env` 文件不入库
- `SECRET_KEY`、数据库密码、令牌密钥必须通过环境注入
- 内部服务默认仅在容器网络暴露，不直接暴露到公网
- 上传目录和模型目录应设置最小权限

## 9. 备份与恢复建议

- PostgreSQL 做每日全量备份和 WAL 或增量备份策略
- `storage/models` 与 `storage/raw` 至少每日增量备份
- 恢复演练至少按月执行一次

## 10. 演进方向

- 二期迁移 Kubernetes 时，保留当前服务拆分边界
- 文件存储替换为对象存储后，应用层只需切换存储适配器
- 监控建议演进到 Prometheus + Grafana，日志建议演进到集中式采集
