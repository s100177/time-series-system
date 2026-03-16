#!/usr/bin/env python3
"""
评估脚本 - 评估模型性能，计算 MAE/RMSE
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from models.lstm_model import LSTMModel
from models.xgboost_model import XGBoostModel


def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """
    计算评估指标
    
    Args:
        y_true: 真实值 (n_samples, pred_horizon)
        y_pred: 预测值 (n_samples, pred_horizon)
        
    Returns:
        dict: 评估指标
    """
    # 整体 MAE 和 RMSE
    mae = np.mean(np.abs(y_true - y_pred))
    rmse = np.sqrt(np.mean((y_true - y_pred) ** 2))
    
    # 每个预测步的 MAE
    step_mae = np.mean(np.abs(y_true - y_pred), axis=0)
    
    # 每个预测步的 RMSE
    step_rmse = np.sqrt(np.mean((y_true - y_pred) ** 2, axis=0))
    
    return {
        'mae': float(mae),
        'rmse': float(rmse),
        'step_mae': step_mae.tolist(),
        'step_rmse': step_rmse.tolist()
    }


def evaluate_model(model_path: str, data_path: str, config_path: str,
                   output_dir: str, test_ratio: float = 0.2):
    """
    评估模型
    
    Args:
        model_path: 模型文件路径
        data_path: 数据文件路径
        config_path: 训练配置路径
        output_dir: 输出目录
        test_ratio: 测试集比例
    """
    print(f"=" * 60)
    print(f"时序预测系统 - 评估脚本")
    print(f"=" * 60)
    
    # 加载配置
    print(f"\n[1/4] 加载训练配置")
    with open(config_path, 'r') as f:
        config = json.load(f)
    
    model_type = config['model_type']
    pred_horizon = config['pred_horizon']
    feature_cols = config['feature_cols']
    
    print(f"  模型类型：{model_type}")
    print(f"  预测步长：{pred_horizon}")
    print(f"  特征数：{len(feature_cols)}")
    
    # 加载数据
    print(f"\n[2/4] 加载数据")
    from data_loader import load_csv, parse_timestamp
    from preprocessing import handle_missing_values
    from features import create_features
    from preprocessing import normalize_data
    
    df = load_csv(data_path)
    df = parse_timestamp(df)
    df = handle_missing_values(df)
    df = create_features(df)
    df = df.dropna().reset_index(drop=True)
    
    print(f"  数据形状：{df.shape}")
    
    # 准备测试数据
    print(f"\n[3/4] 准备测试数据")
    
    X = df[feature_cols].values
    y = df['target'].values
    
    # 创建多步预测目标
    y_multi = np.array([y[i:i+pred_horizon] for i in range(len(y) - pred_horizon)])
    X = X[:len(y_multi)]
    
    # 划分测试集
    split_idx = int(len(X) * (1 - test_ratio))
    X_test = X[split_idx:]
    y_test = y_multi[split_idx:]
    
    # 归一化（使用训练时的 scaler）
    X_test_df = pd.DataFrame(X_test, columns=feature_cols)
    X_test_norm, _, _ = normalize_data(X_test_df, method='standard', 
                                        feature_cols=list(range(len(feature_cols))))
    X_test_norm = X_test_norm.values
    
    print(f"  测试集大小：{len(X_test_norm)}")
    
    # 加载模型
    print(f"\n[4/4] 加载模型并评估")
    
    if model_type == 'lstm':
        model = LSTMModel(input_size=len(feature_cols), pred_horizon=pred_horizon)
    else:
        model = XGBoostModel()
    
    model.load(model_path)
    
    # 预测
    y_pred = model.predict(X_test_norm, seq_len=24)
    
    # 确保形状匹配
    min_len = min(len(y_test), len(y_pred))
    y_test = y_test[:min_len]
    y_pred = y_pred[:min_len]
    
    # 计算指标
    metrics = calculate_metrics(y_test, y_pred)
    
    print(f"\n  整体 MAE: {metrics['mae']:.4f}")
    print(f"  整体 RMSE: {metrics['rmse']:.4f}")
    
    # 保存结果
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    
    # 保存详细结果
    results = {
        'model_type': model_type,
        'pred_horizon': pred_horizon,
        'test_size': min_len,
        'mae': metrics['mae'],
        'rmse': metrics['rmse'],
        'step_mae': metrics['step_mae'],
        'step_rmse': metrics['step_rmse']
    }
    
    results_path = os.path.join(output_dir, 'metrics_results.json')
    with open(results_path, 'w') as f:
        json.dump(results, f, indent=2)
    print(f"\n  结果已保存：{results_path}")
    
    # 生成 Markdown 报告
    md_report = generate_markdown_report(results)
    md_path = os.path.join(output_dir, 'metrics_results.md')
    with open(md_path, 'w') as f:
        f.write(md_report)
    print(f"  Markdown 报告：{md_path}")
    
    print(f"\n" + "=" * 60)
    print(f"评估完成!")
    print(f"=" * 60)
    
    return results


def generate_markdown_report(results: dict) -> str:
    """生成 Markdown 格式的报告"""
    report = f"""# 时序预测模型评估报告

## 模型信息
- **模型类型**: {results['model_type']}
- **预测步长**: {results['pred_horizon']} 小时
- **测试集大小**: {results['test_size']} 样本

## 整体指标

| 指标 | 值 |
|------|-----|
| MAE | {results['mae']:.4f} |
| RMSE | {results['rmse']:.4f} |

## 各预测步指标

### MAE (按预测步)

| 步长 | MAE |
|------|-----|
"""
    
    for i, mae in enumerate(results['step_mae']):
        report += f"| {i+1}h | {mae:.4f} |\n"
    
    report += f"""
### RMSE (按预测步)

| 步长 | RMSE |
|------|------|
"""
    
    for i, rmse in enumerate(results['step_rmse']):
        report += f"| {i+1}h | {rmse:.4f} |\n"
    
    report += f"""
## 说明
- MAE (Mean Absolute Error): 平均绝对误差
- RMSE (Root Mean Square Error): 均方根误差
- 步长 1h 表示预测未来第 1 小时，步长 24h 表示预测未来第 24 小时
"""
    
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='时序预测模型评估')
    parser.add_argument('--model', type=str, required=True, help='模型文件路径')
    parser.add_argument('--data', type=str, required=True, help='数据文件路径')
    parser.add_argument('--config', type=str, required=True, help='训练配置路径')
    parser.add_argument('--output', type=str, default='./eval_results', help='输出目录')
    parser.add_argument('--test-ratio', type=float, default=0.2, help='测试集比例')
    
    args = parser.parse_args()
    
    evaluate_model(
        model_path=args.model,
        data_path=args.data,
        config_path=args.config,
        output_dir=args.output,
        test_ratio=args.test_ratio
    )
