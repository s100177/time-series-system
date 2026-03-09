# 数据库设计

## 1. 设计目标

数据库设计服务于以下目标：

- 统一管理业务元数据、任务状态、时序数据和预测结果。
- 支持数据集版本、模型版本、任务执行记录的全链路追溯。
- 兼顾关系型事务能力和时序查询性能。
- 与 API 契约、任务状态机、文件存储路径保持一致。

一期统一采用 PostgreSQL + TimescaleDB。

## 2. 数据域划分

数据库按四类数据域划分：

1. 身份与访问控制域
2. 数据集与预处理域
3. 训练与模型域
4. 预测与任务运行域

## 3. 核心实体设计

### 3.1 身份与访问控制

- `users`
- `user_tokens`：可选，用于刷新令牌或会话管理
- `audit_logs`

### 3.2 数据集与预处理

- `datasets`
- `dataset_versions`
- `preprocess_jobs`
- `data_quality_reports`

### 3.3 训练与模型

- `training_jobs`
- `model_versions`
- `model_metrics`

### 3.4 预测与任务运行

- `prediction_jobs`
- `task_runs`
- `task_logs`

### 3.5 时序明细表

- `timeseries_points`
- `processed_timeseries_points`
- `prediction_points`
- `system_metrics`

## 4. 核心表说明

### 4.1 `datasets`

作用：

- 表示逻辑数据集实体。
- 保存名称、描述、业务归属、当前激活版本等元信息。

关键字段建议：

- `id`
- `name`
- `description`
- `owner_id`
- `status`
- `current_version_id`
- `created_at`
- `updated_at`

### 4.2 `dataset_versions`

作用：

- 保存每次上传或预处理产出的具体版本。
- 作为训练与预测的数据输入基准。

关键字段建议：

- `id`
- `dataset_id`
- `version_no`
- `source_type`
- `raw_file_uri`
- `processed_file_uri`
- `time_column`
- `target_columns`
- `feature_columns`
- `frequency`
- `row_count`
- `status`
- `schema_snapshot`
- `preprocess_snapshot`
- `created_by`
- `created_at`
- `updated_at`

状态建议：

- `uploaded`
- `processing`
- `ready`
- `failed`
- `archived`

### 4.3 `preprocess_jobs`

作用：

- 表示预处理业务记录，与统一 `task_runs` 关联。

关键字段建议：

- `id`
- `dataset_version_id`
- `task_run_id`
- `config_snapshot`
- `output_summary`
- `status`
- `started_at`
- `finished_at`

### 4.4 `training_jobs`

作用：

- 保存训练请求、训练配置和训练结果摘要。

关键字段建议：

- `id`
- `dataset_version_id`
- `task_run_id`
- `model_type`
- `train_config`
- `runtime_config`
- `status`
- `best_model_version_id`
- `started_at`
- `finished_at`

状态建议：

- `created`
- `queued`
- `running`
- `succeeded`
- `failed`
- `cancelled`

### 4.5 `model_versions`

作用：

- 保存模型版本元数据和模型产物路径。

关键字段建议：

- `id`
- `training_job_id`
- `model_name`
- `model_type`
- `version_no`
- `status`
- `model_file_uri`
- `config_snapshot_uri`
- `train_metrics_snapshot`
- `framework`
- `framework_version`
- `created_at`
- `updated_at`

状态建议：

- `draft`
- `training`
- `ready`
- `deprecated`
- `archived`

### 4.6 `prediction_jobs`

作用：

- 保存批量预测业务记录。

关键字段建议：

- `id`
- `model_version_id`
- `dataset_version_id`
- `task_run_id`
- `input_file_uri`
- `predict_config`
- `result_summary`
- `result_file_uri`
- `status`
- `started_at`
- `finished_at`

### 4.7 `task_runs`

作用：

- 统一承载所有异步任务执行记录。
- 提供任务状态流转、重试、取消和进度跟踪能力。

关键字段建议：

- `id`
- `task_type`
- `business_type`
- `business_id`
- `queue_name`
- `celery_task_id`
- `status`
- `progress`
- `input_snapshot`
- `result_snapshot`
- `retry_count`
- `worker_name`
- `error_code`
- `error_message`
- `requested_by`
- `created_at`
- `started_at`
- `finished_at`

状态建议：

- `created`
- `queued`
- `running`
- `succeeded`
- `failed`
- `cancel_requested`
- `cancelled`

## 5. 时序表设计

### 5.1 `timeseries_points`

作用：

- 保存原始时序点位。

关键字段建议：

- `dataset_version_id`
- `ts`
- `series_key`
- `values`
- `tags`
- `created_at`

说明：

- 建议以 `(dataset_version_id, ts)` 为核心查询维度。
- `values` 可采用 JSONB 保存多指标场景。

### 5.2 `processed_timeseries_points`

作用：

- 保存清洗、标准化、滑窗处理后的标准序列。

关键字段建议：

- `dataset_version_id`
- `ts`
- `series_key`
- `values`
- `window_id`
- `split_type`
- `created_at`

### 5.3 `prediction_points`

作用：

- 保存批量预测输出点位。

关键字段建议：

- `prediction_job_id`
- `ts`
- `series_key`
- `predicted_value`
- `actual_value`
- `confidence_score`
- `created_at`

### 5.4 `system_metrics`

作用：

- 保存系统运行指标，用于控制台或监控摘要。

关键字段建议：

- `metric_name`
- `metric_value`
- `labels`
- `ts`

## 6. TimescaleDB 设计原则

- `timeseries_points`、`processed_timeseries_points`、`prediction_points`、`system_metrics` 应建为 hypertable
- 分区键统一使用时间字段 `ts`
- 大表按业务量设置 chunk interval，例如按天或按周
- 热数据和冷数据可通过压缩与保留策略做分层

## 7. 约束与索引建议

### 7.1 唯一约束

- `datasets(name)` 可根据业务要求决定是否全局唯一
- `dataset_versions(dataset_id, version_no)` 唯一
- `model_versions(model_name, version_no)` 唯一
- `task_runs(celery_task_id)` 唯一

### 7.2 推荐索引

- `datasets(status, created_at desc)`
- `dataset_versions(dataset_id, status, created_at desc)`
- `training_jobs(dataset_version_id, status, created_at desc)`
- `model_versions(model_type, status, created_at desc)`
- `prediction_jobs(model_version_id, status, created_at desc)`
- `task_runs(task_type, status, created_at desc)`
- `timeseries_points(dataset_version_id, ts desc)`
- `processed_timeseries_points(dataset_version_id, ts desc)`
- `prediction_points(prediction_job_id, ts desc)`

### 7.3 外键策略

- 所有业务主表应使用明确外键维护数据完整性
- 高频时序表如写入压力较大，可在局部场景下减少强外键，改由应用层保证引用完整性

## 8. 配置快照与审计追溯

以下实体建议保存 JSONB 快照：

- `dataset_versions.schema_snapshot`
- `dataset_versions.preprocess_snapshot`
- `preprocess_jobs.config_snapshot`
- `training_jobs.train_config`
- `training_jobs.runtime_config`
- `prediction_jobs.predict_config`
- `task_runs.input_snapshot`
- `task_runs.result_snapshot`

这样可以支持：

- 历史结果复现
- 审计追溯
- 异常排查
- 版本间差异对比

## 9. 生命周期与保留策略

- 原始数据与模型权重默认长期保留
- 中间处理结果可按配置保留，例如 30 到 180 天
- `task_logs` 可滚动保留，避免无限增长
- `system_metrics` 建议保留 30 到 90 天
- 已归档模型版本和数据集版本不得物理删除对应审计记录

## 10. 演进建议

- 二期可增加租户字段 `tenant_id` 以支持多租户隔离
- 当预测结果规模显著增长时，可对 `prediction_points` 做更细粒度分片
- 如需更复杂检索，可将训练日志和全文搜索能力外置到 Elasticsearch，但不在一期范围
