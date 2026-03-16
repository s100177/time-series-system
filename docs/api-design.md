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
- `page_size`：每页条数，默认 `20`，最大 `100`（若接口有单独约束，以接口定义为准）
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
  - `status` 仅允许：`uploaded`、`processing`、`ready`、`failed`、`archived`
  - `status` 过滤语义绑定 `dataset.current_version.status`（不是 `datasets.status`）
  - 列表项中的 `status` 字段与过滤口径一致，返回当前版本状态
- `GET /training-jobs`：支持 `page`、`page_size`、`status`，固定按 `created_at desc`。
  - `status` 仅允许：`created`、`queued`、`running`、`succeeded`、`failed`、`cancel_requested`、`cancelled`
- `GET /model-versions`：支持 `page`、`page_size`、`model_type`、`status`，固定按 `created_at desc`。
  - `status` 仅允许：`draft`、`training`、`ready`、`deprecated`、`archived`
- `GET /prediction-jobs`：支持 `page`、`page_size`、`status`，固定按 `created_at desc`。
  - `status` 仅允许：`created`、`queued`、`running`、`succeeded`、`failed`、`cancel_requested`、`cancelled`
- `GET /tasks`：支持 `page`、`page_size`、`task_type`、`status`，固定按 `created_at desc`。
  - `task_type` 仅允许：`preprocess`、`training`、`prediction`
  - `status` 仅允许：`created`、`queued`、`running`、`succeeded`、`failed`、`cancel_requested`、`cancelled`
- `GET /tasks/{task_id}/logs`：支持 `page`、`page_size`，固定按 `created_at desc`（默认 `50`，最大 `100`）。
- `GET /model-versions/{version_id}/metrics`：支持 `page`、`page_size`、`metric_name`、`split_type`，固定按 `created_at desc`。
- `GET /dataset-versions/{version_id}/quality-reports`：支持 `page`、`page_size`、`report_type`，固定按 `created_at desc`。

说明：

- 当前版本不支持客户端传入 `sort_by`、`sort_order` 自定义排序；服务端统一按 `created_at desc` 返回。
- `status` / `task_type` 等枚举过滤属于领域约束：除了 API 参数校验外，service 层直调也必须拒绝非法值（`422` + `10001`）。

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
- `30005`：数据集预处理任务已在执行中
- `40006`：模型版本未就绪
- `50003`：预测输入长度非法
- `90001`：内部服务异常

## 6. API 资源划分

### 6.1 认证与会话

- `POST /auth/register`：用户注册
- `POST /auth/login`：用户登录
- `POST /auth/refresh`：刷新令牌
- `GET /auth/me`：获取当前用户信息
- `POST /auth/token`：兼容历史调用（deprecated，仍需记录审计日志）

### 6.8 预处理管道

- `POST /preprocess-pipelines`：创建预处理管道
- `GET /preprocess-pipelines`：管道列表（支持分页、关键字、所有者过滤）
- `GET /preprocess-pipelines/{id}`：管道详情
- `PUT /preprocess-pipelines/{id}`：更新管道
- `DELETE /preprocess-pipelines/{id}`：删除管道（软删除）

### 6.2 数据集管理

- `POST /datasets/upload`：上传数据集文件并创建数据集版本，同时自动触发预处理任务
- `GET /datasets`：分页查询数据集
- `GET /datasets/{dataset_id}`：查询数据集详情
- `GET /dataset-versions/{version_id}`：查询数据集版本详情
- `GET /datasets/{dataset_id}/preview`：预览数据样本
- `POST /dataset-versions/{version_id}/preprocess`：创建预处理任务
- `GET /dataset-versions/{version_id}/quality-report`：查询质量报告
- `GET /dataset-versions/{version_id}/quality-reports`：分页查询质量报告记录（可按 `report_type` 过滤）
- `POST /dataset-versions/{version_id}/quality-reports`：创建质量报告记录

### 6.3 模型训练与版本

- `GET /models`：查询已支持的模型类型与默认参数模板
- `POST /training-jobs`：创建训练任务
- `GET /training-jobs`：分页查询训练任务
- `GET /training-jobs/{job_id}`：查询训练任务详情
- `GET /model-versions`：分页查询模型版本
- `GET /model-versions/{version_id}`：查询模型版本详情
- `GET /model-versions/{version_id}/metrics`：查询模型指标（可按 `metric_name`、`split_type` 过滤）
- `POST /model-versions/{version_id}/metrics`：创建单条模型指标
- `POST /model-versions/{version_id}/metrics/bulk`：批量写入模型指标（训练历史）
- `POST /model-versions/compare`：对比多个模型版本的评估指标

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
- `target_columns`：目标列列表（`multipart/form-data`）
- `frequency`：数据频率，例如 `15min`、`1h`、`1d`

`target_columns` 编码约定：

- 推荐：以数组字段传递（重复键），例如 `target_columns=load`、`target_columns=temperature`。
- 兼容：单个 JSON 数组字符串（如 `["load","temperature"]`）。
- 兼容：单个逗号分隔字符串（如 `load,temperature`）。

响应字段：

- `dataset_id`
- `dataset_version_id`
- `preprocess_task_id`：上传后自动创建的预处理任务 ID
- `status`

行为说明：

- 该接口在完成数据集版本创建后，会立即按默认预处理配置触发一次预处理任务（等价于内部调用 `POST /dataset-versions/{version_id}/preprocess`）。
- 因为存在自动触发，`status` 可能直接返回 `processing`（而非仅 `uploaded`）。

`GET /api/v1/datasets` 列表过滤约束：

- `status`：可选，仅允许 `uploaded`、`processing`、`ready`、`failed`、`archived`
- `status` 传入非枚举值时，接口应返回参数校验错误（HTTP `422`）
- service 层直接调用也必须执行同等约束，拒绝非法 `status`（`422` + `10001`）
- `status` 的过滤字段为当前数据集版本状态（`dataset.current_version.status`），不使用 `datasets.status`
- 列表项 `status` 字段返回当前数据集版本状态；若数据集尚无 `current_version`，可回退为数据集自身状态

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

并发约束：

- 同一 `dataset_version_id` 同一时间只允许一个活动预处理任务。
- 活动状态定义：`created`、`queued`、`running`、`cancel_requested`。
- 若重复提交且已有活动任务，接口应返回 `409`，错误码 `30005`。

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

查询参数校验约束：

- `status`：可选，仅允许 `created`、`queued`、`running`、`succeeded`、`failed`、`cancel_requested`、`cancelled`
- `status` 传入非枚举值时，接口应返回参数校验错误（HTTP `422`）
- service 层直接调用也必须执行同等约束，拒绝非法 `status`（`422` + `10001`）

`GET /api/v1/model-versions` 列表过滤约束：

- `status`：可选，仅允许 `draft`、`training`、`ready`、`deprecated`、`archived`
- `status` 传入非枚举值时，接口应返回参数校验错误（HTTP `422`）
- service 层直接调用也必须执行同等约束，拒绝非法 `status`（`422` + `10001`）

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

查询参数校验约束：

- `status`：可选，仅允许 `created`、`queued`、`running`、`succeeded`、`failed`、`cancel_requested`、`cancelled`
- `status` 传入非枚举值时，接口应返回参数校验错误（HTTP `422`）
- service 层直接调用也必须执行同等约束，拒绝非法 `status`（`422` + `10001`）

### 7.6 模型指标接口

`GET /api/v1/model-versions/{version_id}/metrics`

请求参数：

- `page`：页码，从 `1` 开始，默认 `1`
- `page_size`：每页条数，默认 `20`，最大 `100`
- `metric_name`：可选，按指标名过滤
- `split_type`：可选，`train/val/test`

校验约束：

- `split_type` 传入非 `train/val/test` 时，接口应返回参数校验错误（HTTP `422`）。
- 该枚举约束属于领域数据约束，除 API 入参外，服务层直接写入也必须执行同样校验，禁止写入 `train/val/test` 之外的值。

响应字段：

- `metrics`
- `page`
- `page_size`
- `total`

`POST /api/v1/model-versions/{version_id}/metrics`

请求字段：

- `metric_name`
- `metric_value`
- `split_type`：可选，`train/val/test`
- `epoch`：可选
- `labels`：可选标签

响应字段：

- `id`
- `model_version_id`
- `metric_name`
- `metric_value`
- `split_type`
- `epoch`
- `labels`
- `created_at`

`POST /api/v1/model-versions/{version_id}/metrics/bulk`：

- 请求体为上述对象数组，长度必须在 `1~100`
- 请求体为空或超过 `100` 条时，接口应返回参数校验错误（HTTP `422`）
- 响应结构与 `GET /api/v1/model-versions/{version_id}/metrics` 一致（`metrics` + `page` + `page_size` + `total`）
- `total` 表示本次响应中的指标条数（批量创建时应等于成功写入条数）

响应示例：

```json
{
  "metrics": [
    {
      "id": 101,
      "model_version_id": 8,
      "metric_name": "mse",
      "metric_value": 0.12,
      "split_type": "train",
      "epoch": 1,
      "labels": null,
      "created_at": "2026-03-12T15:05:11Z"
    }
  ],
  "page": 1,
  "page_size": 1,
  "total": 1
}
```

### 7.6.1 模型对比接口

`POST /api/v1/model-versions/compare`

请求字段：

- `model_version_ids`: 必填，要对比的模型版本 ID 列表（2-10 个）
- `metric_names`: 可选，要对比的指标名称列表（如 `["MSE", "MAE", "MAPE"]`），默认返回所有指标
- `split_type`: 可选，数据划分类型，仅允许 `train/val/test`，默认 `test`

校验约束：

- `model_version_ids` 必须提供 2-10 个 ID，否则返回参数校验错误（HTTP `422`）
- 所有 ID 必须存在且状态为 `ready`，否则返回 `404` 或 `40006`（模型未就绪）
- `split_type` 非枚举值时返回参数校验错误（HTTP `422`）

排名规则：

- 默认按 `MSE` 升序排名（越小越好）
- 若 `MSE` 不存在，按 `MAE` 升序
- 若都不存在，按第一个可用指标升序

响应字段：

- `models`: 模型对比列表，包含：
  - `model_version_id`: 模型版本 ID
  - `model_name`: 模型名称
  - `model_type`: 模型类型
  - `version_no`: 版本号
  - `metrics`: 指标字典（`{metric_name: value}`）
  - `rank`: 排名（1 为最优）
- `best_model`: 最优模型信息：
  - `model_version_id`: 最优模型 ID
  - `model_name`: 最优模型名称
  - `primary_metric`: 主要对比指标
  - `primary_value`: 主要指标值
- `comparison_summary`: 对比摘要：
  - `metric_count`: 对比指标数量
  - `model_count`: 对比模型数量
  - `split_type`: 数据划分类型
  - `primary_metric`: 主要对比指标

响应示例：

```json
{
  "models": [
    {
      "model_version_id": 2,
      "model_name": "autoformer-v1",
      "model_type": "autoformer",
      "version_no": "v1",
      "metrics": {
        "MSE": 0.0198,
        "MAE": 0.1234,
        "MAPE": 0.0489
      },
      "rank": 1
    },
    {
      "model_version_id": 1,
      "model_name": "informer-v1",
      "model_type": "informer",
      "version_no": "v1",
      "metrics": {
        "MSE": 0.0234,
        "MAE": 0.1456,
        "MAPE": 0.0523
      },
      "rank": 2
    }
  ],
  "best_model": {
    "model_version_id": 2,
    "model_name": "autoformer-v1",
    "primary_metric": "MSE",
    "primary_value": 0.0198
  },
  "comparison_summary": {
    "metric_count": 3,
    "model_count": 2,
    "split_type": "test",
    "primary_metric": "MSE"
  }
}
```

### 7.7 质量报告接口

`GET /api/v1/dataset-versions/{version_id}/quality-reports`

请求参数：

- `page`：页码，从 `1` 开始，默认 `1`
- `page_size`：每页条数，默认 `20`，最大 `100`
- `report_type`：可选，`completeness/uniqueness/freshness/accuracy`

校验约束：

- `report_type` 传入非枚举值时，接口应返回参数校验错误（HTTP `422`）。
- 该枚举约束属于领域数据约束，除 API 入参外，服务层直接写入也必须执行同样校验。

响应字段：

- `reports`
- `page`
- `page_size`
- `total`

`POST /api/v1/dataset-versions/{version_id}/quality-reports`

请求字段：

- `report_type`：仅允许 `completeness/uniqueness/freshness/accuracy`
- `overall_score`：可选，0-1
- `metrics`：指标字典
- `issues`：可选，问题字典
- `recommendations`：可选，建议字典

响应字段：

- `id`
- `dataset_version_id`
- `report_type`
- `overall_score`
- `created_at`

### 7.8 预处理管道接口

`POST /api/v1/preprocess-pipelines`

鉴权与审计约束：

- `preprocess-pipelines` 资源的所有接口均需 JWT Bearer Token。
- 写操作（`POST/PUT/DELETE`）必须记录审计日志，`user_id` 来源于 JWT claims，`request_id` 来源于请求上下文（`X-Request-Id` 透传或服务端生成值）。

请求字段：

- `name`：管道名称（1-255 字符）
- `description`：可选，描述（最大 2000 字符）
- `missing_value_strategy`：缺失值策略，仅允许 `drop/mean/median/mode/forward_fill/backward_fill/constant`
- `scaling_strategy`：归一化策略，仅允许 `none/standard/minmax/robust`，默认 `standard`
- `outlier_strategy`：异常值策略，仅允许 `none/zscore/iqr`，默认 `none`
- `outlier_threshold`：异常值阈值，默认 `3.0`
- `drop_outliers`：是否删除异常值，默认 `false`
- `fill_value`：可选，常数值填充时的填充值
- `window_size`：可选，滑窗大小
- `horizon`：可选，预测步长
- `feature_columns`：可选，特征列列表

响应字段：

- `id`
- `name`
- `description`
- `owner_id`
- `missing_value_strategy`
- `scaling_strategy`
- `outlier_strategy`
- `outlier_threshold`
- `drop_outliers`
- `fill_value`
- `window_size`
- `horizon`
- `feature_columns`
- `usage_count`
- `last_used_at`
- `is_active`
- `created_at`
- `updated_at`

`GET /api/v1/preprocess-pipelines`

请求参数：

- `page`：页码，从 `1` 开始，默认 `1`
- `page_size`：每页条数，默认 `20`，最大 `100`
- `keyword`：可选，按名称或描述关键字搜索
- `owner_id`：可选，按所有者过滤
- `include_inactive`：可选，是否包含非活跃管道，默认 `false`

响应字段：

- `items`：管道列表项（`id/name/description/owner_id/usage_count/last_used_at/is_active/created_at/updated_at`）
- `page`
- `page_size`
- `total`

`GET /api/v1/preprocess-pipelines/{id}`

响应字段：同创建响应

`PUT /api/v1/preprocess-pipelines/{id}`

请求字段：同创建字段，所有字段可选

响应字段：同创建响应

`DELETE /api/v1/preprocess-pipelines/{id}`

响应：`204 No Content`

**上传数据集时引用管道：**

`POST /api/v1/datasets/upload` 支持可选字段：

- `pipeline_id`：可选，预处理的管道 ID。若提供，则使用该管道的配置执行预处理，并递增管道使用计数。


请求参数：

- `page`：页码，从 `1` 开始，默认 `1`
- `page_size`：每页条数，默认 `20`，最大 `100`
- `report_type`：可选，`completeness/uniqueness/freshness/accuracy`

校验约束：

- `report_type` 传入非 `completeness/uniqueness/freshness/accuracy` 时，接口应返回参数校验错误（HTTP `422`）。

响应字段：

- `reports`
- `page`
- `page_size`
- `total`

`POST /api/v1/dataset-versions/{version_id}/quality-reports`

请求字段：

- `report_type`：仅允许 `completeness`、`uniqueness`、`freshness`、`accuracy`
- `metrics`
- `overall_score`：可选，范围 `0~1`
- `issues`：可选
- `recommendations`：可选
- `row_count`：可选
- `analyzed_columns`：可选

校验约束：

- `report_type` 传入非上述枚举值时，接口应返回参数校验错误（HTTP `422`）。
- 该枚举约束属于领域数据约束，除 API 入参外，服务层直接写入也必须执行同样校验，禁止写入枚举外值。

响应字段：

- `id`
- `dataset_version_id`
- `report_type`
- `overall_score`
- `metrics`
- `issues`
- `recommendations`
- `row_count`
- `analyzed_columns`
- `created_at`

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

`business_type` 与 `business_id` 语义约束：

- `task_type=preprocess` 时，`business_type` 应为 `preprocess_job`，`business_id` 应为 `preprocess_jobs.id`
- `task_type=training` 时，`business_type` 应为 `training_job`，`business_id` 应为 `training_jobs.id`
- `task_type=prediction` 时，`business_type` 应为 `prediction_job`，`business_id` 应为 `prediction_jobs.id`

说明：

- 取消/重试链路依赖上述映射回写业务表状态；若 `business_id` 指向错误资源，将导致任务状态与业务状态不一致。

### 8.2 取消与重试规则

- 成功终态统一使用 `succeeded`（不使用 `completed`）
- 首次取消仅允许 `created`、`queued`、`running` 状态：
  - `created -> cancelled`
  - `queued/running -> cancel_requested`
- 取消操作必须幂等：
  - 对已处于 `cancel_requested` 或 `cancelled` 的任务再次调用取消，返回 `200` 与当前状态，不应报错
- 只有 `failed`、`cancelled` 状态允许重试
- 重试时必须复制原始参数快照，生成新的执行记录
- 重试生成的新任务必须使用规范化业务映射，不能继承历史错误值：
  - `task_type=preprocess` -> `business_type=preprocess_job`，`business_id=新的 preprocess_jobs.id`
  - `task_type=training` -> `business_type=training_job`，`business_id=新的 training_jobs.id`
  - `task_type=prediction` -> `business_type=prediction_job`，`business_id=新的 prediction_jobs.id`

### 8.3 任务日志分页约束

`GET /api/v1/tasks/{task_id}/logs`

查询参数：

- `page`：页码，从 `1` 开始
- `page_size`：每页条数，默认 `50`，最大 `100`

校验要求：

- `page < 1` 或 `page_size < 1` 时返回参数校验错误（HTTP `422`）
- `page_size > 100` 时返回参数校验错误（HTTP `422`）

### 8.4 任务列表过滤约束

`GET /api/v1/tasks`

查询参数：

- `task_type`：可选，仅允许 `preprocess`、`training`、`prediction`
- `status`：可选，仅允许 `created`、`queued`、`running`、`succeeded`、`failed`、`cancel_requested`、`cancelled`

校验要求：

- `task_type` 或 `status` 传入非枚举值时，接口应返回参数校验错误（HTTP `422`）。
- 该枚举约束属于领域约束，service 层直接调用也必须拒绝非法 `task_type/status`（`422` + `10001`）。

## 9. 版本兼容规则

- `/api/v1` 为一期稳定版本
- 非破坏性字段新增允许直接追加
- 删除字段、修改语义、修改必填约束需要升级版本

## 10. 安全与审计要求

- 登录、上传、训练、预测、取消、重试、模型指标写入、质量报告写入必须记录审计日志
- 兼容端点 `POST /auth/token` 也必须记录审计日志（建议 action：`token_compat_issue`）
- 敏感字段在日志中需要脱敏，例如令牌、密码、私钥
- 文件下载接口如后续新增，必须校验资源归属与权限
