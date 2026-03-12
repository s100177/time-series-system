# 审计修复报告 - 2026-03-12

**执行时间:** 2026-03-12  
**执行者:** Subagent (agent:ts-dev:subagent:fe20f912-4546-41f7-b992-9c6b47c394a1)  
**任务:** 继续推进 time-series-system 项目，修复审计发现的问题

---

## 执行摘要

本次工作修复了 AUDIT_REPORT.md 中识别的所有 P0 和 P2 优先级问题：
- ✅ 修复 Autoformer 自相关层张量尺寸 bug (P0)
- ✅ 创建 Algorithm 测试配置文件 (P2)
- ✅ 修复已弃用 API 使用 (P3)

**测试结果:**
- Algorithm 测试: 7/7 通过 (之前 6/7，1 失败)
- Backend 测试: 79/79 通过，覆盖率 80%

---

## 修复详情

### 1. Autoformer 自相关层 Bug 修复 (P0)

**问题:** `algorithm/layers/autocorrelation.py` 在处理交叉相关场景时存在张量尺寸不匹配问题。当 decoder queries (seq_len=18) 与 encoder keys (seq_len=24) 长度不同时，FFT 计算失败。

**错误信息:**
```
RuntimeError: The size of tensor a (10) must match the size of tensor b (13) at non-singleton dimension 2
```

**根本原因:**
- 原始代码未处理 queries 和 keys 序列长度不同的情况
- 在 Autoformer decoder 的 cross-correlation 中，queries 来自 decoder (seq_len=label_len+pred_len)，keys/values 来自 encoder (seq_len=seq_len)
- FFT 要求输入尺寸一致，且输出应与 queries 尺寸匹配

**修复方案:**
1. 使用 `max(q_seq_len, k_seq_len)` 作为 FFT 长度
2. 对较短的序列进行 zero-padding
3. FFT 计算后裁剪回 queries 的序列长度
4. 在时间延迟聚合时，确保输出与 queries 尺寸匹配

**修改文件:** `algorithm/layers/autocorrelation.py`

**验证:** `algorithm/tests/test_models.py::test_all_models_forward` 现在通过

---

### 2. Algorithm 测试配置 (P2)

**问题:** Algorithm 目录缺少 pytest 配置，导致无法直接运行测试。

**修复:** 创建 `algorithm/pytest.ini`:
```ini
[pytest]
testpaths = tests
pythonpath = .
cache_dir = /tmp/time-series-system-algorithm-pytest-cache
addopts =
    -v
    --junitxml=/tmp/time-series-system-algorithm-reports/algorithm-junit.xml
markers =
    performance: performance and load tests
```

---

### 3. 已弃用 API 修复 (P3)

#### 3.1 Pandas 频率别名

**问题:** 使用已弃用的 `freq="H"` (大写)

**修复:** 替换为 `freq="h"` (小写)

**修改文件:**
- `algorithm/tests/test_adapter.py`
- `algorithm/tests/test_dataset.py`
- `algorithm/tests/test_trainer.py`

#### 3.2 Python datetime

**问题:** 使用已弃用的 `datetime.utcnow()`

**修复:** 替换为 `datetime.now(timezone.utc)`

**修改文件:** `algorithm/tslib_adapter.py`

**额外修复:** 添加 `timezone` 导入

#### 3.3 PyTorch GradScaler

**问题:** 使用已弃用的 `torch.cuda.amp.GradScaler()`

**修复:** 替换为 `torch.amp.GradScaler('cuda', ...)`

**修改文件:** `algorithm/engine/trainer.py`

---

## 测试结果

### Algorithm 测试
```
algorithm/tests/test_adapter.py::test_adapter_train_predict PASSED
algorithm/tests/test_dataset.py::test_dataset_window_shapes PASSED
algorithm/tests/test_dataset.py::test_create_dataloaders PASSED
algorithm/tests/test_inference_performance.py::test_transformer_inference_latency_under_budget PASSED
algorithm/tests/test_metrics.py::test_metrics_values PASSED
algorithm/tests/test_models.py::test_all_models_forward PASSED
algorithm/tests/test_trainer.py::test_training_end_to_end PASSED

7 passed, 500 warnings in 1.70s
```

### Backend 测试
```
79 passed, 80% coverage
```

---

## 遗留问题 (未修复)

### 设计 - 实现不一致 (P1)

根据 AUDIT_REPORT.md，以下设计文档中定义的表未实现：

| 表名 | 设计文档位置 | 实现状态 | 建议 |
|------|-------------|---------|------|
| `model_metrics` | `docs/database-design.md` §3.3 | ❌ 未实现 | 如需要历史指标趋势分析，建议创建独立表；否则当前 JSONB 方案可接受 |
| `data_quality_reports` | `docs/database-design.md` §3.2 | ❌ 未实现 | 当前存储在 `preprocess_jobs.output_summary` (JSONB)，复杂查询性能受限 |
| `user_tokens` | `docs/database-design.md` §3.1 | ⚠️ 可选未实现 | 设计标注为"可选"，当前使用无状态 JWT |

**建议:** 这些是设计决策问题，需要与产品/架构师讨论是否真的需要独立表。当前 JSONB 方案功能上可行，但复杂查询性能受限。

### PyTorch pin_memory 警告

测试中仍有 500 条警告来自 PyTorch 内部的 `Tensor.pin_memory()` deprecation。这是 PyTorch 库内部问题，不影响功能，等待 PyTorch 后续版本修复。

---

## 文件变更清单

1. `algorithm/layers/autocorrelation.py` - 修复自相关层 FFT 尺寸处理逻辑
2. `algorithm/pytest.ini` - 新建测试配置文件
3. `algorithm/tests/test_adapter.py` - 修复 Pandas freq 警告
4. `algorithm/tests/test_dataset.py` - 修复 Pandas freq 警告
5. `algorithm/tests/test_trainer.py` - 修复 Pandas freq 警告
6. `algorithm/tslib_adapter.py` - 修复 datetime.utcnow() 和添加 timezone 导入
7. `algorithm/engine/trainer.py` - 修复 GradScaler 弃用警告

---

## 下一步建议

1. **评估缺失数据表的影响** - 决定是否需要创建 `model_metrics` 和 `data_quality_reports` 独立表
2. **监控 Autoformer 在生产环境的表现** - 确保修复在不同输入尺寸下都正常工作
3. **考虑升级 PyTorch** - 等待 PyTorch 修复 pin_memory 弃用警告

---

*报告生成时间: 2026-03-12*
