#!/usr/bin/env python3
"""
推理脚本 - 使用训练好的模型进行预测
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from data_loader import load_csv, parse_timestamp
from preprocessing import handle_missing_values
from features import create_features
from preprocessing import normalize_data
from models.lstm_model import LSTMModel
from models.xgboost_model import XGBoostModel


def predict(model_path: str, config_path: str, data_path: str, 
            output_path: str, last_n: int = 168):
    """
    使用模型进行预测
    
    Args:
        model_path: 模型文件路径
        config_path: 训练配置路径
        data_path: 输入数据路径（包含历史数据）
        output_path: 输出预测结果路径
        last_n: 使用最近多少小时的数据进行预测
    """
    print(f"=" * 60)
    print(f"时序预测系统 - 推理脚本")
    print(f"=" * 60)
    
    # 加载配置
    print(f"\n[1/4] 加载配置")
    with open(config_path, 'r') as f:
        config = json.load(f)
    
    model_type = config['model_type']
    pred_horizon = config['pred_horizon']
    feature_cols = config['feature_cols']
    
    print(f"  模型类型：{model_type}")
    print(f"  预测步长：{pred_horizon} 小时")
    
    # 加载数据
    print(f"\n[2/4] 加载数据：{data_path}")
    df = load_csv(data_path)
    df = parse_timestamp(df)
    df = handle_missing_values(df)
    
    # 使用最近 N 小时数据
    df = df.tail(last_n).reset_index(drop=True)
    print(f"  使用最近 {last_n} 小时数据")
    
    # 特征工程
    print(f"\n[3/4] 特征工程")
    df = create_features(df)
    df = df.dropna().reset_index(drop=True)
    
    # 准备输入
    X = df[feature_cols].values
    
    # 归一化
    X_df = pd.DataFrame(X, columns=feature_cols)
    X_norm, _, scaler = normalize_data(X_df, method='standard',
                                        feature_cols=list(range(len(feature_cols))))
    X_norm = X_norm.values
    
    # 加载模型
    print(f"\n[4/4] 加载模型并预测")
    
    if model_type == 'lstm':
        model = LSTMModel(input_size=len(feature_cols), pred_horizon=pred_horizon)
    else:
        model = XGBoostModel()
    
    model.load(model_path)
    
    # 预测
    predictions = model.predict(X_norm, seq_len=24)
    
    # 取最后一个样本的预测
    last_prediction = predictions[-1]
    
    # 生成预测时间戳
    last_timestamp = df['timestamp'].iloc[-1]
    pred_timestamps = pd.date_range(
        start=last_timestamp + pd.Timedelta(hours=1),
        periods=pred_horizon,
        freq='H'
    )
    
    # 创建结果 DataFrame
    result_df = pd.DataFrame({
        'timestamp': pred_timestamps,
        'predicted_target': last_prediction
    })
    
    # 保存结果
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    result_df.to_csv(output_path, index=False)
    print(f"\n  预测结果已保存：{output_path}")
    
    # 打印摘要
    print(f"\n  预测摘要:")
    print(f"    起始时间：{pred_timestamps[0]}")
    print(f"    结束时间：{pred_timestamps[-1]}")
    print(f"    最小值：{last_prediction.min():.4f}")
    print(f"    最大值：{last_prediction.max():.4f}")
    print(f"    平均值：{last_prediction.mean():.4f}")
    
    print(f"\n" + "=" * 60)
    print(f"预测完成!")
    print(f"=" * 60)
    
    return result_df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='时序预测模型推理')
    parser.add_argument('--model', type=str, required=True, help='模型文件路径')
    parser.add_argument('--config', type=str, required=True, help='训练配置路径')
    parser.add_argument('--data', type=str, required=True, help='输入数据路径')
    parser.add_argument('--output', type=str, required=True, help='输出结果路径')
    parser.add_argument('--last-n', type=int, default=168, help='使用最近多少小时数据')
    
    args = parser.parse_args()
    
    predict(
        model_path=args.model,
        config_path=args.config,
        data_path=args.data,
        output_path=args.output,
        last_n=args.last_n
    )
