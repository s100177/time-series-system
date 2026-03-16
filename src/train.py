#!/usr/bin/env python3
"""
训练脚本 - 训练时序预测模型
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# 添加 src 到路径
sys.path.insert(0, str(Path(__file__).parent))

from data_loader import load_csv, validate_data, parse_timestamp
from preprocessing import handle_missing_values, normalize_data
from features import create_features
from models.lstm_model import LSTMModel, TORCH_AVAILABLE
from models.xgboost_model import XGBoostModel, XGB_AVAILABLE


def train_model(data_path: str, output_dir: str, model_type: str = 'xgboost',
                pred_horizon: int = 24, test_ratio: float = 0.2):
    """
    训练模型
    
    Args:
        data_path: 数据文件路径
        output_dir: 输出目录
        model_type: 模型类型 ('lstm' 或 'xgboost')
        pred_horizon: 预测步长
        test_ratio: 测试集比例
    """
    print(f"=" * 60)
    print(f"时序预测系统 - 训练脚本")
    print(f"=" * 60)
    
    # 创建输出目录
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    
    # 1. 加载数据
    print(f"\n[1/6] 加载数据：{data_path}")
    df = load_csv(data_path)
    print(f"  数据形状：{df.shape}")
    
    # 2. 验证数据
    print(f"\n[2/6] 验证数据")
    valid, issues = validate_data(df)
    if not valid:
        print(f"  警告：发现以下问题:")
        for issue in issues:
            print(f"    - {issue}")
    
    # 3. 预处理
    print(f"\n[3/6] 数据预处理")
    df = parse_timestamp(df)
    df = handle_missing_values(df)
    print(f"  时间戳解析完成")
    print(f"  缺失值处理完成")
    
    # 4. 特征工程
    print(f"\n[4/6] 特征工程")
    df = create_features(df)
    
    # 删除包含 NaN 的行（由滞后特征和滚动特征产生）
    df = df.dropna().reset_index(drop=True)
    print(f"  特征工程完成，最终形状：{df.shape}")
    
    # 5. 准备训练数据
    print(f"\n[5/6] 准备训练数据")
    
    # 分离特征和目标
    feature_cols = [c for c in df.columns if c not in ['timestamp', 'target']]
    X = df[feature_cols].values
    y = df['target'].values
    
    # 创建多步预测目标
    y_multi = np.array([y[i:i+pred_horizon] for i in range(len(y) - pred_horizon)])
    X = X[:len(y_multi)]
    
    # 划分训练集和测试集
    split_idx = int(len(X) * (1 - test_ratio))
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y_multi[:split_idx], y_multi[split_idx:]
    
    # 归一化
    (X_train_norm, X_test_norm, 
     scaler) = normalize_data(
        pd.DataFrame(X_train, columns=feature_cols),
        pd.DataFrame(X_test, columns=feature_cols),
        method='standard',
        feature_cols=list(range(len(feature_cols)))
    )
    X_train_norm = X_train_norm.values
    X_test_norm = X_test_norm.values
    
    print(f"  训练集：{X_train_norm.shape}")
    print(f"  测试集：{X_test_norm.shape}")
    print(f"  预测步长：{pred_horizon}")
    
    # 6. 训练模型
    print(f"\n[6/6] 训练 {model_type.upper()} 模型")
    
    input_size = X_train_norm.shape[1]
    
    if model_type == 'lstm':
        if not TORCH_AVAILABLE:
            print("  错误：PyTorch 未安装，请运行：pip install torch")
            return
        model = LSTMModel(
            input_size=input_size,
            pred_horizon=pred_horizon,
            hidden_size=64,
            num_layers=2,
            epochs=50,
            batch_size=32
        )
    elif model_type == 'xgboost':
        if not XGB_AVAILABLE:
            print("  错误：XGBoost 未安装，请运行：pip install xgboost")
            return
        model = XGBoostModel(
            max_depth=6,
            n_estimators=100,
            learning_rate=0.1
        )
    else:
        print(f"  错误：不支持的模型类型：{model_type}")
        return
    
    # 训练
    history = model.fit(
        X_train_norm, y_train,
        X_val=X_test_norm, y_val=y_test,
        seq_len=24,
        verbose=True
    )
    
    # 保存模型
    model_path = os.path.join(output_dir, f'{model_type}_model.pkl')
    model.save(model_path)
    print(f"\n  模型已保存：{model_path}")
    
    # 保存训练配置
    config = {
        'model_type': model_type,
        'pred_horizon': pred_horizon,
        'input_size': int(input_size),
        'feature_cols': feature_cols,
        'train_size': int(len(X_train_norm)),
        'test_size': int(len(X_test_norm))
    }
    config_path = os.path.join(output_dir, 'train_config.json')
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)
    print(f"  配置已保存：{config_path}")
    
    print(f"\n" + "=" * 60)
    print(f"训练完成!")
    print(f"=" * 60)
    
    return model, X_test_norm, y_test


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='时序预测模型训练')
    parser.add_argument('--data', type=str, required=True, help='数据文件路径')
    parser.add_argument('--output', type=str, default='./models', help='输出目录')
    parser.add_argument('--model', type=str, default='xgboost', 
                        choices=['lstm', 'xgboost'], help='模型类型')
    parser.add_argument('--horizon', type=int, default=24, help='预测步长')
    parser.add_argument('--test-ratio', type=float, default=0.2, help='测试集比例')
    
    args = parser.parse_args()
    
    train_model(
        data_path=args.data,
        output_dir=args.output,
        model_type=args.model,
        pred_horizon=args.horizon,
        test_ratio=args.test_ratio
    )
