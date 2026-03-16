# 时序预测系统

时序预测系统是一个面向企业业务场景的预测平台，覆盖数据集管理、预处理、模型训练、实时预测、批量预测、任务调度和结果可视化等核心能力。

一期技术架构基于 `FastAPI + Celery + Redis + PostgreSQL/TimescaleDB + PyTorch/TS-Lib + Vue 3`，以 Docker Compose 作为标准部署形态，目标是在保证工程可维护性的前提下，快速交付可扩展的时序预测能力。

## 核心能力

- 数据集上传、预览、版本管理和质量报告
- 统一的预处理任务调度
- Informer、Autoformer、Transformer 等模型训练入口
- 离线基线建模脚本（XGBoost/LSTM），支持训练、评估与预测结果导出
- 实时预测与批量预测
- 统一任务中心与状态跟踪
- 训练指标、预测结果与系统状态可视化

## 技术栈

| 领域 | 技术 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Element Plus、ECharts |
| 后端 | FastAPI、Pydantic |
| 异步任务 | Celery、Redis |
| 算法 | PyTorch、TS-Lib |
| 数据库 | PostgreSQL、TimescaleDB |
| 部署 | Docker、Docker Compose、Nginx |

## 架构文档

- [总体技术架构](docs/architecture.md)
- [API 设计规范](docs/api-design.md)
- [数据库设计](docs/database-design.md)
- [部署架构](docs/deployment.md)
- [运维手册](docs/operations.md)

## 快速开始

### 1. 启动服务

```bash
cp .env.example .env
docker compose up -d --build
```

说明：

- 默认通过前端 Nginx 代理访问 API：`http://localhost/api/v1`
- API 文档：`http://localhost/api/v1/docs`

### 2. 创建首个用户

方式 A（推荐）：通过注册接口创建普通用户。

```bash
curl -X POST http://localhost/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"change-me-123"}'
```

方式 B（可选）：创建默认管理员（用于开发环境）。

```bash
DEFAULT_ADMIN_EMAIL=admin@example.com \
DEFAULT_ADMIN_PASSWORD=admin123 \
python scripts/init_admin.py
```

### 3. 登录并调用实时预测

```bash
# 登录
curl -X POST http://localhost/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"change-me-123"}'

# 实时预测（时间字段统一使用 timestamp）
curl -X POST http://localhost/api/v1/predictions/realtime \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <access_token>" \
  -d '{"model_version_id":1,"series":[{"timestamp":"2026-03-10T00:00:00Z","values":{"load":231.5}}],"predict_config":{"horizon":24}}'
```

## 逻辑架构

```text
Vue3 Console
  -> FastAPI API
     -> PostgreSQL / TimescaleDB
     -> Celery + Redis
        -> TS-Lib / PyTorch
     -> File Storage
```

## 一期范围

- 数据上传、预处理、训练、预测、任务中心和可视化工作台
- 单机 Docker Compose 部署
- 本地挂载卷保存原始数据、模型文件、日志和预测结果

## 设计重点

- 使用统一任务中心管理所有长耗时任务
- 使用数据集版本和模型版本保证可追溯性
- 使用算法适配层屏蔽 TS-Lib 与业务系统的直接耦合
- 使用统一 API 响应、错误码和状态机规范降低联调成本

## 后续演进

- 多租户与更完整的权限体系
- MinIO/S3 对象存储
- Prometheus + Grafana 监控
- Kubernetes 部署与弹性扩缩容
- 自动评估与自动选型能力
