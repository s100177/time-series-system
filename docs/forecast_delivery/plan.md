# 时序预测系统开发计划

## 项目概述
- **目标**：工厂设备能耗预测，提前 24 小时
- **数据**：CSV，10 万行，小时粒度，多变量
- **语言**：Python（无 AutoML 黑盒）

## 任务拆解

### 阶段 1：数据模块（Coder）
- [ ] `src/data_loader.py` — CSV 加载、解析、验证
- [ ] `src/preprocessing.py` — 归一化、缺失值处理、异常值检测
- [ ] `src/features.py` — 滞后特征、滚动统计、时间特征

### 阶段 2：模型模块（Coder）
- [ ] `src/models/lstm_model.py` — LSTM 基线模型
- [ ] `src/models/xgboost_model.py` — XGBoost 对比模型
- [ ] `src/models/ensemble.py` — 模型融合（可选）

### 阶段 3：训练与评估（Coder）
- [ ] `src/train.py` — 训练脚本，支持时序交叉验证
- [ ] `src/evaluate.py` — 评估脚本，输出 MAE/RMSE
- [ ] `src/predict.py` — 推理脚本，支持未来 N 步预测

### 阶段 4：文档（Writer）
- [ ] `docs/forecast_delivery/model_selection_report.md` — 模型选型报告
- [ ] `docs/forecast_delivery/metrics_results.md` — 评估结果
- [ ] `docs/forecast_delivery/README.md` — 使用说明
- [ ] `docs/forecast_delivery/run_log.md` — 运行日志
- [ ] `requirements.txt` — 依赖清单

## 质量门控
- **Critic 评分**：≥18/20 分（需求覆盖/代码质量/实验有效性/可复现性）
- **Reviewer 复核**：必须通过才能交付

## 里程碑
1. 数据模块完成 → Critic 评审
2. 模型模块完成 → Critic 评审
3. 完整训练评估 → Reviewer 复核
4. 文档完成 → 最终交付

## 下一步
启动 Coder 实现数据模块和模型模块。
