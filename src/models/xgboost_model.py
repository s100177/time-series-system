"""
XGBoost 模型 - 用于时序预测的梯度提升树模型
使用 Direct Multioutput 策略进行多步预测
"""
import numpy as np
import pandas as pd
from typing import Tuple, Optional, Dict, Any
import warnings
warnings.filterwarnings('ignore')

try:
    import xgboost as xgb
    XGB_AVAILABLE = True
except ImportError:
    XGB_AVAILABLE = False


class XGBoostModel:
    """
    XGBoost 时序预测模型
    
    使用 Direct Multioutput 策略：为每个预测步训练一个模型
    """
    
    def __init__(self, max_depth: int = 6, n_estimators: int = 100,
                 learning_rate: float = 0.1, subsample: float = 0.8,
                 colsample_bytree: float = 0.8, random_state: int = 42):
        """
        初始化模型
        
        Args:
            max_depth: 树的最大深度
            n_estimators: 树的数量
            learning_rate: 学习率
            subsample: 样本采样比例
            colsample_bytree: 特征采样比例
            random_state: 随机种子
        """
        if not XGB_AVAILABLE:
            raise ImportError("需要安装 xgboost: pip install xgboost")
        
        self.max_depth = max_depth
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.subsample = subsample
        self.colsample_bytree = colsample_bytree
        self.random_state = random_state
        
        self.models = []  # 每个预测步一个模型
        self.pred_horizon = None
        self.feature_names = None
    
    def create_sequences(self, X: np.ndarray, y: np.ndarray,
                         seq_len: int = 24) -> Tuple[np.ndarray, np.ndarray]:
        """
        创建序列样本
        
        Args:
            X: 特征数据
            y: 目标数据
            seq_len: 序列长度
            
        Returns:
            Tuple: (X_seq, y_seq)
        """
        X_seq, y_seq = [], []
        for i in range(len(X) - seq_len):
            # 使用过去 seq_len 步的特征
            X_seq.append(X[i:i + seq_len].flatten())
            # 预测下一步
            y_seq.append(y[i + seq_len])
        
        return np.array(X_seq), np.array(y_seq)
    
    def fit(self, X_train: np.ndarray, y_train: np.ndarray,
            X_val: Optional[np.ndarray] = None,
            y_val: Optional[np.ndarray] = None,
            seq_len: int = 24, verbose: bool = True) -> Dict[str, Any]:
        """
        训练模型（多步预测）
        
        Args:
            X_train: 训练特征 (n_samples, n_features)
            y_train: 训练目标 (n_samples, pred_horizon) - 多步
            X_val: 验证特征（可选）
            y_val: 验证目标（可选）
            seq_len: 序列长度
            verbose: 是否打印训练信息
            
        Returns:
            Dict: 训练历史
        """
        self.pred_horizon = y_train.shape[1] if len(y_train.shape) > 1 else 1
        self.models = []
        
        # 为每个预测步训练一个模型（Direct Multioutput）
        for step in range(self.pred_horizon):
            if verbose and step % 6 == 0:
                print(f"训练第 {step + 1}/{self.pred_horizon} 步模型...")
            
            # 创建该步的序列数据
            y_target = y_train[:, step] if len(y_train.shape) > 1 else y_train
            
            X_seq, y_seq = self.create_sequences(X_train, y_target, seq_len)
            
            # 处理验证集
            eval_set = None
            if X_val is not None:
                y_val_step = y_val[:, step] if len(y_val.shape) > 1 else y_val
                X_val_seq, y_val_seq = self.create_sequences(X_val, y_val_step, seq_len)
                # 对齐训练集和验证集
                min_len = min(len(X_seq), len(X_val_seq))
                X_seq = X_seq[:min_len]
                y_seq = y_seq[:min_len]
                X_val_seq = X_val_seq[:min_len]
                y_val_seq = y_val_seq[:min_len]
                eval_set = [(X_val_seq, y_val_seq)]
            
            # 创建模型
            model = xgb.XGBRegressor(
                max_depth=self.max_depth,
                n_estimators=self.n_estimators,
                learning_rate=self.learning_rate,
                subsample=self.subsample,
                colsample_bytree=self.colsample_bytree,
                random_state=self.random_state,
                n_jobs=-1
            )
            
            model.fit(X_seq, y_seq, eval_set=eval_set, verbose=False)
            self.models.append(model)
        
        if verbose:
            print(f"完成训练 {len(self.models)} 个模型")
        
        return {'n_models': len(self.models)}
    
    def predict(self, X: np.ndarray, seq_len: int = 24) -> np.ndarray:
        """
        预测多步结果
        
        Args:
            X: 输入特征 (n_samples, n_features)
            seq_len: 序列长度
            
        Returns:
            np.ndarray: 预测结果 (n_samples, pred_horizon)
        """
        if not self.models:
            raise ValueError("模型未训练")
        
        predictions = []
        for step, model in enumerate(self.models):
            # 为每一步创建序列
            y_dummy = np.zeros(len(X))  # 虚拟目标
            X_seq, _ = self.create_sequences(X, y_dummy, seq_len)
            
            # 预测
            pred = model.predict(X_seq)
            predictions.append(pred)
        
        return np.array(predictions).T
    
    def get_feature_importance(self) -> Optional[pd.DataFrame]:
        """获取特征重要性"""
        if not self.models:
            return None
        
        # 平均所有模型的特征重要性
        importance = np.zeros(self.models[0].feature_importances_.shape)
        for model in self.models:
            importance += model.feature_importances_
        importance /= len(self.models)
        
        return pd.DataFrame({
            'feature': range(len(importance)),
            'importance': importance
        }).sort_values('importance', ascending=False)
    
    def save(self, path: str):
        """保存模型"""
        import pickle
        with open(path, 'wb') as f:
            pickle.dump({
                'models': self.models,
                'pred_horizon': self.pred_horizon,
                'config': {
                    'max_depth': self.max_depth,
                    'n_estimators': self.n_estimators,
                    'learning_rate': self.learning_rate,
                    'subsample': self.subsample,
                    'colsample_bytree': self.colsample_bytree,
                    'random_state': self.random_state
                }
            }, f)
    
    def load(self, path: str):
        """加载模型"""
        import pickle
        with open(path, 'rb') as f:
            data = pickle.load(f)
        
        self.models = data['models']
        self.pred_horizon = data['pred_horizon']
        self.max_depth = data['config']['max_depth']
        self.n_estimators = data['config']['n_estimators']
        self.learning_rate = data['config']['learning_rate']
        self.subsample = data['config']['subsample']
        self.colsample_bytree = data['config']['colsample_bytree']
        self.random_state = data['config']['random_state']


if __name__ == "__main__":
    print("XGBoost 模型模块加载成功")
    if XGB_AVAILABLE:
        print("XGBoost 可用")
    else:
        print("XGBoost 不可用，请安装：pip install xgboost")
