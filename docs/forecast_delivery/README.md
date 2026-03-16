# 时序预测系统

工厂设备能耗预测系统，支持多变量输入，预测未来 N 步的数值。

## 功能特性

- ✅ 多变量时序数据支持
- ✅ 24 小时提前预测
- ✅ 两种模型：LSTM（深度学习）和 XGBoost（梯度提升树）
- ✅ 完整的特征工程（滞后特征、滚动统计、时间特征）
- ✅ MAE/RMSE 评估指标
- ✅ 可运行的训练、评估、推理脚本

## 项目结构

```
time-series-system/
├── src/
│   ├── data_loader.py      # 数据加载模块
│   ├── preprocessing.py    # 数据预处理模块
│   ├── features.py         # 特征工程模块
│   ├── train.py            # 训练脚本
│   ├── evaluate.py         # 评估脚本
│   ├── predict.py          # 推理脚本
│   └── models/
│       ├── __init__.py
│       ├── lstm_model.py   # LSTM 模型
│       └── xgboost_model.py # XGBoost 模型
├── docs/forecast_delivery/
│   ├── plan.md             # 开发计划
│   ├── model_selection_report.md  # 模型选型报告
│   ├── metrics_results.md  # 评估结果
│   └── README.md           # 本文档
├── requirements.txt        # Python 依赖
└── README.md               # 项目说明
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 准备数据

数据格式：CSV，包含以下列：
- `timestamp`: 时间戳（可解析为 datetime）
- `feature1`, `feature2`, ...: 特征列
- `target`: 目标列（要预测的值）

示例：
```csv
timestamp,feature1,feature2,target
2024-01-01 00:00:00,23.5,45.2,100.5
2024-01-01 01:00:00,24.1,46.0,102.3
...
```

### 3. 训练模型

```bash
# 使用 XGBoost 模型
python src/train.py --data your_data.csv --output ./models --model xgboost

# 或使用 LSTM 模型
python src/train.py --data your_data.csv --output ./models --model lstm
```

### 4. 评估模型

```bash
python src/evaluate.py \
    --model ./models/xgboost_model.pkl \
    --data your_data.csv \
    --config ./models/train_config.json \
    --output ./eval_results
```

### 5. 进行预测

```bash
python src/predict.py \
    --model ./models/xgboost_model.pkl \
    --config ./models/train_config.json \
    --data your_data.csv \
    --output ./predictions.csv
```

## 模型说明

### XGBoost 模型（推荐）

- **优势**: 训练快、可解释性好、不需要 GPU
- **策略**: Direct Multioutput（为每个预测步训练独立模型）
- **适用场景**: 中小规模数据、需要快速迭代

### LSTM 模型

- **优势**: 捕捉长期依赖、适合复杂时序模式
- **策略**: Seq2Seq 架构
- **适用场景**: 大规模数据、有 GPU 资源

## 特征工程

系统自动创建以下特征：

1. **时间特征**: 小时、星期、月份、是否周末、正弦/余弦编码
2. **滞后特征**: target 的 1, 2, 3, 6, 12, 24 小时滞后
3. **滚动统计**: 滚动均值、标准差、最小值、最大值（窗口 6, 12, 24 小时）

## 评估指标

- **MAE (Mean Absolute Error)**: 平均绝对误差
- **RMSE (Root Mean Square Error)**: 均方根误差

## 技术栈

- Python 3.8+
- pandas, numpy, scikit-learn
- XGBoost 或 PyTorch

## 许可证

MIT
