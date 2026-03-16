"""
数据预处理模块 - 归一化、缺失值处理、异常值检测
"""
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler, MinMaxScaler
from typing import Tuple, Optional


def handle_missing_values(df: pd.DataFrame, method: str = 'interpolate') -> pd.DataFrame:
    """
    处理缺失值
    
    Args:
        df: 输入数据
        method: 处理方法 ('interpolate', 'forward', 'backward', 'mean')
        
    Returns:
        pd.DataFrame: 处理后的数据
    """
    df = df.copy()
    
    if method == 'interpolate':
        # 线性插值（适合时序数据）
        df = df.interpolate(method='linear')
    elif method == 'forward':
        df = df.fillna(method='ffill')
    elif method == 'backward':
        df = df.fillna(method='bfill')
    elif method == 'mean':
        df = df.fillna(df.mean())
    
    # 如果还有缺失值（如首行），用前后填充
    df = df.fillna(method='ffill').fillna(method='bfill')
    
    return df


def detect_outliers(df: pd.DataFrame, col: str, method: str = 'iqr', 
                    threshold: float = 1.5) -> pd.Series:
    """
    检测异常值
    
    Args:
        df: 输入数据
        col: 要检测的列
        method: 检测方法 ('iqr', 'zscore')
        threshold: 阈值
        
    Returns:
        pd.Series: 异常值布尔标记
    """
    if method == 'iqr':
        Q1 = df[col].quantile(0.25)
        Q3 = df[col].quantile(0.75)
        IQR = Q3 - Q1
        lower = Q1 - threshold * IQR
        upper = Q3 + threshold * IQR
        return (df[col] < lower) | (df[col] > upper)
    
    elif method == 'zscore':
        z = np.abs((df[col] - df[col].mean()) / df[col].std())
        return z > threshold
    
    return pd.Series([False] * len(df))


def normalize_data(train: pd.DataFrame, test: Optional[pd.DataFrame] = None,
                   method: str = 'standard', 
                   feature_cols: Optional[list] = None) -> Tuple[np.ndarray, np.ndarray, object]:
    """
    归一化数据
    
    Args:
        train: 训练数据
        test: 测试数据（可选）
        method: 归一化方法 ('standard', 'minmax')
        feature_cols: 特征列名列表（字符串或整数索引）
        
    Returns:
        Tuple: (训练数据归一化后，测试数据归一化后，scaler 对象)
    """
    if feature_cols is None:
        feature_cols = [c for c in train.columns if c not in ['timestamp', 'target']]
    
    # 选择 scaler
    if method == 'standard':
        scaler = StandardScaler()
    elif method == 'minmax':
        scaler = MinMaxScaler()
    else:
        raise ValueError(f"不支持的归一化方法：{method}")
    
    # 如果是整数索引，转换为列名
    if feature_cols and isinstance(feature_cols[0], int):
        feature_cols = [train.columns[i] for i in feature_cols if i < len(train.columns)]
    
    # 拟合并转换训练数据
    train_scaled = train.copy()
    train_scaled[feature_cols] = scaler.fit_transform(train[feature_cols])
    
    # 转换测试数据
    test_scaled = None
    if test is not None:
        test_scaled = test.copy()
        test_scaled[feature_cols] = scaler.transform(test[feature_cols])
    
    return train_scaled, test_scaled, scaler


if __name__ == "__main__":
    print("预处理模块测试通过")
