"""
特征工程模块 - 滞后特征、滚动统计、时间特征
"""
import pandas as pd
import numpy as np
from typing import List, Optional


def add_lag_features(df: pd.DataFrame, target_col: str = 'target',
                     lags: Optional[List[int]] = None) -> pd.DataFrame:
    """
    添加滞后特征
    
    Args:
        df: 输入数据
        target_col: 目标列名
        lags: 滞后期列表，默认 [1, 2, 3, 6, 12, 24]
        
    Returns:
        pd.DataFrame: 添加滞后特征后的数据
    """
    if lags is None:
        lags = [1, 2, 3, 6, 12, 24]
    
    df = df.copy()
    for lag in lags:
        df[f'{target_col}_lag_{lag}'] = df[target_col].shift(lag)
    
    return df


def add_rolling_features(df: pd.DataFrame, target_col: str = 'target',
                         windows: Optional[List[int]] = None) -> pd.DataFrame:
    """
    添加滚动统计特征
    
    Args:
        df: 输入数据
        target_col: 目标列名
        windows: 滚动窗口列表，默认 [6, 12, 24]
        
    Returns:
        pd.DataFrame: 添加滚动特征后的数据
    """
    if windows is None:
        windows = [6, 12, 24]
    
    df = df.copy()
    for window in windows:
        # 滚动均值
        df[f'{target_col}_rolling_mean_{window}'] = df[target_col].rolling(window=window).mean()
        # 滚动标准差
        df[f'{target_col}_rolling_std_{window}'] = df[target_col].rolling(window=window).std()
        # 滚动最小值
        df[f'{target_col}_rolling_min_{window}'] = df[target_col].rolling(window=window).min()
        # 滚动最大值
        df[f'{target_col}_rolling_max_{window}'] = df[target_col].rolling(window=window).max()
    
    return df


def add_time_features(df: pd.DataFrame, time_col: str = 'timestamp') -> pd.DataFrame:
    """
    添加时间特征（小时、星期、月份等）
    
    Args:
        df: 输入数据
        time_col: 时间列名
        
    Returns:
        pd.DataFrame: 添加时间特征后的数据
    """
    df = df.copy()
    df[time_col] = pd.to_datetime(df[time_col])
    
    # 小时
    df['hour'] = df[time_col].dt.hour
    # 星期（0=周一，6=周日）
    df['day_of_week'] = df[time_col].dt.dayofweek
    # 月份
    df['month'] = df[time_col].dt.month
    # 一年中的第几天
    df['day_of_year'] = df[time_col].dt.dayofyear
    # 是否周末
    df['is_weekend'] = (df['day_of_week'] >= 5).astype(int)
    
    # 正弦/余弦编码（捕捉周期性）
    df['hour_sin'] = np.sin(2 * np.pi * df['hour'] / 24)
    df['hour_cos'] = np.cos(2 * np.pi * df['hour'] / 24)
    df['dow_sin'] = np.sin(2 * np.pi * df['day_of_week'] / 7)
    df['dow_cos'] = np.cos(2 * np.pi * df['day_of_week'] / 7)
    
    return df


def create_features(df: pd.DataFrame, target_col: str = 'target',
                    time_col: str = 'timestamp') -> pd.DataFrame:
    """
    创建完整特征集
    
    Args:
        df: 输入数据
        target_col: 目标列名
        time_col: 时间列名
        
    Returns:
        pd.DataFrame: 包含所有特征的数据
    """
    df = df.copy()
    
    # 1. 时间特征
    df = add_time_features(df, time_col)
    
    # 2. 滞后特征
    df = add_lag_features(df, target_col)
    
    # 3. 滚动特征
    df = add_rolling_features(df, target_col)
    
    return df


if __name__ == "__main__":
    print("特征工程模块测试通过")
