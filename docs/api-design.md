# API 设计规范

## 1. 设计目标

本规范定义时序预测系统对外 API 的统一约束，目标如下：

- 为前端控制台、运维平台和后续外部集成提供稳定接口。
- 将同步查询与异步任务接口做清晰区分。
- 统一认证、错误码、幂等和分页规则。
- 让接口契约与 `docs/architecture.md`、`docs/database-design.md` 保持一致。

## 2. 基础约定

### 2.1 通用规则

- API 前缀统一为 `/api/v1`
- 默认数据格式为 `application/json`
- 文件上传使用 `multipart/form-data`
- 所有响应头返回 `X-Request-Id`
- 所有时间字段统一采用 ISO 8601 UTC 时间格式

### 2.2 认证

- 一期采用 JWT Bearer Token
- 请求头格式：`Authorization: Bearer <token>`
- 写操作接口必须记录审计日志

### 2.3 幂等

以下接口建议支持 `X-Idempotency-Key`：

- 上传数据集
- 创建预处理任务
- 创建训练任务
- 创建批量预测任务
- 取消任务

## 3. 统一响应格式

成功响应：

```json
{
  "code": 0,
  "message": "success",
  "data": {},
  "request_id": "req_20260310_abc123"
}
```

失败响应：

```json
{
  "code": 30004,
  "message": "dataset version is not ready",
  "data": null,
  "request_id": "req_20260310_abc123",
  "details": {
    "dataset_version_id": 12
  }
}
```

字段说明：

- `code`：业务状态码，`0` 表示成功
- `message`：面向调用方的错误或结果说明
- `data`：响应体
- `request_id`：请求链路标识
- `details`：可选，补充错误上下文

## 4. 分页与过滤

列表接口通用参数定义如下（按资源选择性支持）：

- `page`：页码，从 `1` 开始
- `page_size`：每页条数，默认 `20`，最大 `100`
- `keyword`：关键字搜索
- `status`：状态过滤

分页响应建议结构：

```json
{
  "items": [],
  "page": 1,
  "page_size": 20,
  "total": 100
}
```

当前实现支持矩阵（2026-03-12）：

- `GET /datasets`：支持 `page`、`page_size`、`keyword`、`status`，固定按 `created_at desc`。
- `GET /training-jobs`：支持 `page`、`page_size`、`status`，固定按 `created_at desc`。
- `GET /model-versions`：支持 `page`、`page_size`、`model_type`、`status`，固定按 `created_at desc`。
- `GET /prediction-jobs`：支持 `page`、`page_size`、`status`，固定按 `created_at desc`。
- `GET /tasks`：支持 `page`、`page_size`、`task_type`、`status`，固定按 `created_at desc`。

说明：

- 当前版本不支持客户端传入 `sort_by`、`sort_order` 自定义排序；服务端统一按 `created_at desc` 返回。

## 5. 错误码约定

| 范围 | 含义 |
| --- | --- |
| `10000-19999` | 通用请求错误 |
| `20000-29999` | 认证与鉴权错误 |
| `30000-39999` | 数据集与预处理错误 |
| `40000-49999` | 模型训练错误 |
| `50000-59999` | 预测错误 |
| `90000-99999` | 系统内部错误 |

建议保留的典型错误码：

- `10001`：参数校验失败
- `10005`：资源已存在
- `10004`：资源不存在
- `20001`：未认证
- `20003`：权限不足
- `30004`：数据集版本未就绪
- `40006`：模型版本未就绪
- `50003`：预测输入长度非法
- `90001`：内部服务异常

## 6. API 资源划分

### 6.1 认证与会话

- `POST /auth/register`：用户注册
- `POST /auth/login`：用户登录
- `POST /auth/refresh`：刷新令牌
- `GET /auth/me`：获取当前用户信息
- `POST /auth/token`：兼容历史调用（deprecated）

### 6.2 数据集管理

- `POST /datasets/upload`：上传数据集文件并创建数据集版本
- `GET /datasets`：分页查询数据集
- `GET /datasets/{dataset_id}`：查询数据集详情
- `GET /dataset-versions/{version_id}`：查询数据集版本详情
- `GET /datasets/{dataset_id}/preview`：预览数据样本
- `POST /dataset-versions/{version_id}/preprocess`：创建预处理任务
- `GET /dataset-versions/{version_id}/quality-report`：查询质量报告

### 6.3 模型训练与版本

- `GET /models`：查询已支持的模型类型与默认参数模板
- `POST /training-jobs`：创建训练任务
- `GET /training-jobs`：分页查询训练任务
- `GET /training-jobs/{job_id}`：查询训练任务详情
- `GET /model-versions`：分页查询模型版本
- `GET /model-versions/{version_id}`：查询模型版本详情

### 6.4 预测服务

- `POST /predictions/realtime`：实时预测
- `POST /prediction-jobs`：创建批量预测任务
- `GET /prediction-jobs`：分页查询批量预测任务
- `GET /prediction-jobs/{job_id}`：查询批量预测任务详情
- `GET /prediction-jobs/{job_id}/results`：查询批量预测结果摘要

字段约定：

- 实时预测与预测结果中的时间字段统一使用 `timestamp`（ISO 8601）。
- 兼容历史字段 `ts`，服务端会自动映射，但新接入请使用 `timestamp`。

### 6.5 任务中心

- `GET /tasks`：分页查询任务列表
- `GET /tasks/{task_id}`：查询任务详情
- `GET /tasks/{task_id}/logs`：查询任务日志摘要
- `POST /tasks/{task_id}/cancel`：取消任务
- `POST /tasks/{task_id}/retry`：重试任务

### 6.6 系统观测

- `GET /metrics/summary`：查询系统摘要指标
- `GET /healthz`：存活检查
- `GET /readyz`：就绪检查

`GET /metrics/summary` 响应字段约定（`data`）：

- `task_total_today`：UTC 当日创建任务总数
- `task_success_rate`：UTC 当日任务成功率（`succeeded / total`，范围 `0~1`）
- `task_failed_rate`：最近 1 小时任务失败率（范围 `0~1`）
- `queued_tasks`：当前排队任务数
- `running_tasks`：当前运行中任务数
- `failed_tasks`：当前失败任务数
- `total_tasks`：任务总数
- `prediction_jobs`：预测任务总数
- `ready_models`：可用模型版本数
- `ready_datasets`：可用数据集版本数
- `active_workers`：在线 worker 数
- `window`：失败率统计窗口，固定 `1h`

备注：

- `/predict/realtime` 与 `/train`、`/train/{job_id}` 仅用于兼容历史调用，已标记为 deprecated；新接入请使用 `/predictions/realtime` 与 `/training-jobs`、`/training-jobs/{job_id}`。

## 7. 核心请求与响应契约

### 7.1 上传数据集

`POST /api/v1/datasets/upload`

请求字段：

- `file`：CSV、Excel 文件
- `name`：数据集名称
- `description`：描述
- `time_column`：时间列名
- `target_columns`：目标列列表
- `frequency`：数据频率，例如 `15min`、`1h`、`1d`

响应字段：

- `dataset_id`
- `dataset_version_id`
- `status`

### 7.2 创建预处理任务

`POST /api/v1/dataset-versions/{version_id}/preprocess`

请求体：

```json
{
  "missing_value_strategy": "forward_fill",
  "scaling_strategy": "standard",
  "window_size": 96,
  "horizon": 24,
  "feature_columns": ["load", "temperature"]
}
```

响应字段：

- `task_id`
- `job_type`：`preprocess`
- `status`

### 7.3 创建训练任务

`POST /api/v1/training-jobs`

请求体：

```json
{
  "dataset_version_id": 12,
  "model_type": "informer",
  "train_config": {
    "seq_len": 96,
    "label_len": 48,
    "pred_len": 24,
    "batch_size": 32,
    "epochs": 20,
    "learning_rate": 0.0001
  },
  "runtime_config": {
    "device": "cuda:0",
    "num_workers": 4
  }
}
```

响应字段：

- `training_job_id`
- `task_id`
- `status`

`GET /api/v1/training-jobs` 列表项字段：

- `id`
- `dataset_version_id`
- `task_id`
- `model_type`
- `status`

### 7.4 实时预测

`POST /api/v1/predictions/realtime`

请求体：

```json
{
  "model_version_id": 8,
  "series": [
    {"timestamp": "2026-03-10T00:00:00Z", "values": {"load": 231.5, "temperature": 18.2}},
    {"timestamp": "2026-03-10T01:00:00Z", "values": {"load": 228.9, "temperature": 17.8}}
  ],
  "predict_config": {
    "horizon": 24
  }
}
```

响应体：

```json
{
  "model_version_id": 8,
  "prediction_points": [
    {"timestamp": "2026-03-10T02:00:00Z", "value": 229.1}
  ],
  "summary_metrics": {
    "count": 24
  },
  "warnings": []
}
```

### 7.5 创建批量预测任务

`POST /api/v1/prediction-jobs`

请求字段：

- `model_version_id`
- `dataset_version_id` 或 `input_file_uri`
- `predict_config`
- `output_format`：当前仅支持 `csv`

响应字段：

- `prediction_job_id`
- `task_id`
- `status`

`GET /api/v1/prediction-jobs` 列表项字段：

- `id`
- `model_version_id`
- `dataset_version_id`
- `task_id`
- `status`

## 8. 任务中心接口约束

### 8.1 任务详情响应

任务详情建议包含：

- `task_id`
- `task_type`
- `business_id`
- `status`
- `progress`
- `queue_name`
- `retry_count`
- `started_at`
- `finished_at`
- `error_code`
- `error_message`

### 8.2 取消与重试规则

- 成功终态统一使用 `succeeded`（不使用 `completed`）
- 只有 `created`、`queued`、`running` 状态允许取消
- 只有 `failed`、`cancelled` 状态允许重试
- 重试时必须复制原始参数快照，生成新的执行记录

## 9. 版本兼容规则

- `/api/v1` 为一期稳定版本
- 非破坏性字段新增允许直接追加
- 删除字段、修改语义、修改必填约束需要升级版本

## 10. 安全与审计要求

- 登录、上传、训练、预测、取消、重试必须记录审计日志
- 敏感字段在日志中需要脱敏，例如令牌、密码、私钥
- 文件下载接口如后续新增，必须校验资源归属与权限
