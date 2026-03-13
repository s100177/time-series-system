# 模型对比分析功能设计

## 1. 功能概述

模型对比分析功能允许用户对比多个模型版本的评估指标，帮助选择最优模型。

## 2. API 设计

### 2.1 端点

```
POST /api/v1/model-versions/compare
```

### 2.2 请求体

```json
{
  "model_version_ids": [1, 2, 3],
  "metric_names": ["MSE", "MAE", "MAPE"],
  "split_type": "test"
}
```

字段说明：
- `model_version_ids`: 必填，要对比的模型版本 ID 列表（2-10 个）
- `metric_names`: 可选，要对比的指标名称列表，默认返回所有指标
- `split_type`: 可选，数据划分类型（train/val/test），默认 test

### 2.3 响应体

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "models": [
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
      },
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
  },
  "request_id": "req_20260313_xyz789"
}
```

## 3. 业务规则

### 3.1 参数校验
- `model_version_ids`: 必须提供 2-10 个 ID
- 所有 ID 必须存在且状态为 `ready`
- `metric_names`: 如果提供，必须是非空列表
- `split_type`: 必须是 train/val/test 之一

### 3.2 排名规则
- 默认按 MSE 升序排名（越小越好）
- 如果 MSE 不存在，按 MAE 升序
- 如果都不存在，按第一个指标升序

### 3.3 指标聚合
- 每个模型版本取指定 split_type 的最新指标
- 如果某个指标不存在，该字段为 null

## 4. 错误码

| 错误码 | HTTP 状态 | 说明 |
|-------|----------|------|
| 10001 | 422 | 参数校验失败 |
| 10004 | 404 | 模型版本不存在 |
| 40006 | 422 | 模型版本未就绪 |

## 5. 实现文件

- `backend/app/schemas/model.py`: 新增对比相关 schema
- `backend/app/services/model_service.py`: 新增 `compare_model_versions` 方法
- `backend/app/routers/training.py`: 新增对比端点
- `docs/api-design.md`: 补充 API 契约
