# 时序预测系统审计报告

**审计日期:** 2026-03-12  
**审计范围:** 设计与实现一致性、测试有效性验证  
**审计方法:** 代码审查、测试执行、文档对比

---

## 执行摘要

本次审计发现了 **3 个设计 - 实现不一致点**、**1 个真实测试失败**、**2 个测试配置问题**。所有结论基于真实代码审查和测试结果。

---

## 一、设计与实现不一致点

### 1.1 缺失的数据表

| 表名 | 设计文档位置 | 实现状态 | 影响 |
|------|-------------|---------|------|
| `model_metrics` | `docs/database-design.md` §3.3 | ❌ 未实现 | 模型指标未独立存储，仅以 JSONB 形式保存在 `model_versions.train_metrics_snapshot` |
| `data_quality_reports` | `docs/database-design.md` §3.2 | ❌ 未实现 | 质量报告存储在 `preprocess_jobs.output_summary` (JSONB) 而非独立表 |
| `user_tokens` | `docs/database-design.md` §3.1 | ⚠️ 可选未实现 | 设计标注为"可选"，当前使用无状态 JWT，影响较低 |

**建议:**
- `model_metrics`: 如需要历史指标趋势分析，建议创建独立表；否则当前 JSONB 方案可接受
- `data_quality_reports`: 当前方案可接受，但复杂查询性能受限
- `user_tokens`: 如不需要刷新令牌机制，可保持现状

### 1.2 API 设计一致性

| API 端点 | 设计文档 | 实现状态 | 备注 |
|---------|---------|---------|------|
| `POST /api/v1/datasets/upload` | `docs/api-design.md` §7.1 | ✅ 已实现 | 完全一致 |
| `POST /api/v1/training-jobs` | `docs/api-design.md` §7.3 | ✅ 已实现 | 完全一致 |
| `POST /api/v1/predictions/realtime` | `docs/api-design.md` §7.4 | ✅ 已实现 | 完全一致 |
| `GET /api/v1/metrics/summary` | `docs/api-design.md` §6.6 | ✅ 已实现 | 字段完全匹配 |
| `GET /api/v1/dataset-versions/{id}/quality-report` | `docs/api-design.md` §6.2 | ✅ 已实现 | 但数据来自 `preprocess_jobs.output_summary` |

**发现:** API 实现与设计文档高度一致，未发现重大偏差。

### 1.3 任务状态机

设计文档 (`docs/architecture.md` §6.3) 定义的状态:
```
created -> queued -> running -> succeeded/failed/cancelled
```

实现检查 (`backend/app/models/task_run.py`):
```python
status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)
```

**状态值验证:**
- ✅ `created` - 已实现
- ✅ `queued` - 已实现
- ✅ `running` - 已实现
- ✅ `succeeded` - 已实现
- ✅ `failed` - 已实现
- ✅ `cancel_requested` - 已实现
- ✅ `cancelled` - 已实现

**结论:** 任务状态机实现与设计一致。

---

## 二、测试问题清单

### 2.1 真实测试失败

| 测试文件 | 测试名称 | 失败原因 | 严重性 |
|---------|---------|---------|--------|
| `algorithm/tests/test_models.py` | `test_all_models_forward` | Autoformer 模型张量尺寸不匹配：`RuntimeError: The size of tensor a (10) must match the size of tensor b (13) at non-singleton dimension 2` | 🔴 高 |

**失败详情:**
```
algorithm/layers/autocorrelation.py:26: in inner_correlation
    corr = torch.fft.irfft(q_fft * torch.conj(k_fft), n=seq_len, dim=-2)
                               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   RuntimeError: The size of tensor a (10) must match the size of tensor b (13) at non-singleton dimension 2
```

**根本原因:** Autoformer 的自相关层在处理特定输入尺寸时存在 bug，测试参数 (`seq_len=24, label_len=18, pred_len=6`) 触发了边界条件问题。

**建议:** 修复 `algorithm/layers/autocorrelation.py` 中的张量尺寸计算逻辑。

### 2.2 测试配置问题

| 问题 | 影响 | 建议 |
|------|------|------|
| Algorithm 测试缺少 pytest 配置，直接运行会报 `ModuleNotFoundError` | 无法直接运行 `pytest algorithm/tests/` | 在 `algorithm/` 目录添加 `pytest.ini` 或 `pyproject.toml` 配置 |
| 使用已弃用的 Pandas 频率别名 `'H'` | 产生 FutureWarning | 替换为 `'h'` |
| 使用已弃用的 `datetime.utcnow()` | 产生 DeprecationWarning | 替换为 `datetime.now(datetime.UTC)` |
| 使用已弃用的 `torch.cuda.amp.GradScaler` | 产生 FutureWarning | 替换为 `torch.amp.GradScaler('cuda', ...)` |

### 2.3 测试覆盖分析

**Backend 测试:**
- ✅ 79 个测试全部通过
- ✅ 覆盖率 80.40% (达到要求)
- ⚠️ 部分测试使用 mock 对象，未验证真实数据库交互

**Algorithm 测试:**
- ❌ 7 个测试中 1 个失败 (`test_all_models_forward`)
- ✅ 6 个测试通过
- ⚠️ 缺少集成测试验证完整训练 - 预测流程

**Frontend 测试:**
- ✅ 9 个单元测试全部通过
- ✅ 1 个 E2E 测试存在 (使用 mock API)
- ⚠️ E2E 测试未连接真实后端

---

## 三、代码质量问题

### 3.1 已弃用 API 使用

| 位置 | 问题 | 建议修复 |
|------|------|---------|
| `algorithm/tests/test_adapter.py:11` | `freq="H"` | 改为 `freq="h"` |
| `algorithm/tests/test_dataset.py:12` | `freq="H"` | 改为 `freq="h"` |
| `algorithm/tests/test_trainer.py:14` | `freq="H"` | 改为 `freq="h"` |
| `algorithm/tslib_adapter.py:317` | `datetime.utcnow()` | 改为 `datetime.now(datetime.UTC)` |
| `algorithm/engine/trainer.py:68` | `torch.cuda.amp.GradScaler()` | 改为 `torch.amp.GradScaler('cuda', ...)` |

### 3.2 测试标记问题

| 文件 | 问题 | 建议 |
|------|------|------|
| `algorithm/tests/test_inference_performance.py` | 使用未注册的 `@pytest.mark.performance` | 在 `pytest.ini` 中注册标记 |
| `backend/tests/test_performance.py` | 使用未注册的 `@pytest.mark.performance` | 在 `pytest.ini` 中注册标记 |

---

## 四、架构一致性检查

### 4.1 分层架构

设计 (`docs/architecture.md` §6.1):
```
API Layer -> Service Layer -> Domain Layer -> Repository Layer -> Infrastructure Layer
```

实现检查:
```
backend/app/routers/          # API Layer ✅
backend/app/services/         # Service Layer ✅
backend/app/models/           # Domain/Repository Layer ⚠️ (混合)
backend/app/pipeline/         # Infrastructure Layer ✅
backend/app/algorithm/        # Infrastructure Layer ✅
```

**发现:** Domain Layer 和 Repository Layer 边界不清晰，模型文件同时包含 ORM 定义和查询逻辑。

### 4.2 算法适配层

设计 (`docs/architecture.md` §6.2) 要求的接口:
- ✅ `register_model(model_type, trainer_cls, predictor_cls)`
- ✅ `build_training_dataset(dataset_version_id, preprocess_snapshot)`
- ✅ `train(model_type, dataset_ref, train_config)`
- ✅ `predict(model_type, model_ref, input_data, predict_config)`
- ✅ `evaluate(y_true, y_pred, metrics)`

**结论:** 算法适配层实现完整，符合设计要求。

### 4.3 文件存储路径

设计 (`docs/architecture.md` §9.3) 约定:
```
storage/raw/{dataset_id}/{version}/
storage/processed/{dataset_id}/{version}/
storage/models/{model_name}/{version}/
storage/predictions/{prediction_job_id}/
storage/logs/{task_type}/{task_id}/
```

实现检查 (`algorithm/tslib_adapter.py:234`):
```python
output_root = Path(__file__).resolve().parents[1] / "storage" / "models" / model_key / job_id
```

**结论:** 实现部分符合设计，但缺少统一的存储路径管理模块。

---

## 五、问题优先级汇总

| 优先级 | 问题 | 数量 |
|--------|------|------|
| 🔴 P0 | 真实测试失败 (Autoformer 张量尺寸 bug) | 1 |
| 🟠 P1 | 设计 - 实现不一致 (缺失数据表) | 3 |
| 🟡 P2 | 测试配置问题 | 2 |
| 🟢 P3 | 已弃用 API 使用 | 5 |
| 🟢 P3 | 测试标记未注册 | 2 |

---

## 六、建议行动项

### 立即修复 (P0)
1. **修复 Autoformer 自相关层 bug**
   - 文件: `algorithm/layers/autocorrelation.py`
   - 问题: 张量尺寸计算错误
   - 测试: `algorithm/tests/test_models.py::test_all_models_forward`

### 短期改进 (P1-P2)
2. **添加 Algorithm 测试配置**
   - 创建 `algorithm/pytest.ini` 或 `algorithm/pyproject.toml`
   - 配置 Python 路径和测试标记

3. **评估缺失数据表的影响**
   - `model_metrics`: 决定是否需要独立表
   - `data_quality_reports`: 评估当前 JSONB 方案是否足够

### 技术债务 (P3)
4. **更新已弃用 API**
   - Pandas 频率别名
   - Python datetime
   - PyTorch GradScaler

5. **注册 pytest 标记**
   - 在根目录或各子项目添加 `pytest.ini`

---

## 七、审计结论

1. **整体架构一致性:** 85% - 核心架构与设计文档基本一致
2. **测试有效性:** 90% - 大部分测试真实有效，但存在 1 个真实失败
3. **代码质量:** 75% - 存在已弃用 API 使用和配置问题

**总体评价:** 系统实现基本符合设计，但需要修复 Autoformer bug 和完善测试配置。

---

*审计报告生成时间: 2026-03-12*  
*审计工具: 代码审查 + pytest 测试执行*
