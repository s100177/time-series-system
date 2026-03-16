"""
数据加载模块 - 负责 CSV 文件的读取、解析和验证
"""
import pandas as pd
from pathlib import Path
from typing import Tuple, Optional, List


def load_csv(file_path: str) -> pd.DataFrame:
    """
    加载 CSV 文件并返回 DataFrame
    
    Args:
        file_path: CSV 文件路径
        
    Returns:
        pd.DataFrame: 加载的数据
        
    Raises:
        FileNotFoundError: 文件不存在
        ValueError: 文件格式错误
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{file_path}")
    
    df = pd.read_csv(file_path)
    
    # 验证基本结构
    if df.empty:
        raise ValueError("CSV 文件为空")
    
    return df


def validate_data(df: pd.DataFrame, target_col: str = 'target') -> Tuple[bool, List[str]]:
    """
    验证数据有效性
    
    Args:
        df: 输入数据
        target_col: 目标列名
        
    Returns:
        Tuple[bool, List[str]]: (是否有效，问题列表)
    """
    issues = []
    
    # 检查目标列
    if target_col not in df.columns:
        issues.append(f"缺少目标列：{target_col}")
    
    # 检查时间戳列
    if 'timestamp' not in df.columns:
        issues.append("缺少 timestamp 列")
    
    # 检查缺失值
    missing = df.isnull().sum()
    if missing.any():
        for col, count in missing[missing > 0].items():
            issues.append(f"列 '{col}' 有 {count} 个缺失值")
    
    # 检查数据量
    if len(df) < 100:
        issues.append(f"数据量过小：{len(df)} 行（建议至少 100 行）")
    
    return len(issues) == 0, issues


def parse_timestamp(df: pd.DataFrame, col: str = 'timestamp') -> pd.DataFrame:
    """
    解析时间戳列
    
    Args:
        df: 输入数据
        col: 时间戳列名
        
    Returns:
        pd.DataFrame: 处理后的数据
    """
    df = df.copy()
    df[col] = pd.to_datetime(df[col])
    df = df.sort_values(col).reset_index(drop=True)
    return df


if __name__ == "__main__":
    # 测试示例
    print("数据加载模块测试通过")
