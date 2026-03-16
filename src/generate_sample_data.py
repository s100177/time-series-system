#!/usr/bin/env python3
"""
生成模拟数据用于测试
"""
import numpy as np
import pandas as pd
from pathlib import Path


def generate_sample_data(n_hours: int = 100000, output_path: str = 'sample_data.csv'):
    """
    生成模拟的工厂设备能耗数据
    
    Args:
        n_hours: 数据小时数
        output_path: 输出文件路径
    """
    np.random.seed(42)
    
    # 生成时间戳
    timestamps = pd.date_range(start='2024-01-01', periods=n_hours, freq='H')
    
    # 生成特征（模拟工厂数据）
    # 特征 1: 温度（有日周期和年周期）
    hour_of_day = np.array([t.hour for t in timestamps])
    day_of_year = np.array([t.dayofyear for t in timestamps])
    temperature = (
        25 +  # 基础温度
        10 * np.sin(2 * np.pi * hour_of_day / 24) +  # 日周期
        15 * np.sin(2 * np.pi * day_of_year / 365) +  # 年周期
        np.random.normal(0, 3, n_hours)  # 噪声
    )
    
    # 特征 2: 生产负荷（有工作日效应）
    is_weekend = np.array([t.dayofweek >= 5 for t in timestamps]).astype(float)
    production_load = (
        80 +  # 基础负荷
        20 * np.sin(2 * np.pi * hour_of_day / 24) +  # 日周期
        -30 * is_weekend +  # 周末降低
        np.random.normal(0, 10, n_hours)  # 噪声
    )
    
    # 特征 3: 设备运行时间（累积效应）
    equipment_hours = np.arange(n_hours) % (24 * 30)  # 每月重置
    
    # 目标：能耗（与特征相关）
    energy_consumption = (
        100 +  # 基础能耗
        2 * temperature +  # 温度影响
        1.5 * production_load +  # 生产负荷影响
        0.1 * equipment_hours +  # 设备运行时间影响
        np.random.normal(0, 5, n_hours)  # 噪声
    )
    
    # 确保非负
    energy_consumption = np.maximum(energy_consumption, 0)
    
    # 创建 DataFrame
    df = pd.DataFrame({
        'timestamp': timestamps,
        'temperature': temperature.round(2),
        'production_load': production_load.round(2),
        'equipment_hours': equipment_hours,
        'target': energy_consumption.round(2)
    })
    
    # 保存
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    
    print(f"生成模拟数据：{output_path}")
    print(f"  数据形状：{df.shape}")
    print(f"  时间范围：{timestamps[0]} 到 {timestamps[-1]}")
    print(f"  特征列：{list(df.columns)}")
    
    return df


if __name__ == "__main__":
    generate_sample_data(n_hours=100000, output_path='data/sample_energy_data.csv')
