"""
LSTM 模型 - 用于时序预测的深度学习模型
支持多步预测（seq2seq 架构）
"""
import numpy as np
import pandas as pd
from typing import Tuple, Optional, Dict, Any
import warnings
warnings.filterwarnings('ignore')

try:
    import torch
    import torch.nn as nn
    from torch.utils.data import Dataset, DataLoader
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


class TimeSeriesDataset(Dataset):
    """时序数据集"""
    
    def __init__(self, X: np.ndarray, y: np.ndarray):
        self.X = torch.FloatTensor(X)
        self.y = torch.FloatTensor(y)
    
    def __len__(self):
        return len(self.X)
    
    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]


class LSTMNet(nn.Module):
    """LSTM 网络"""
    
    def __init__(self, input_size: int, hidden_size: int = 64, 
                 num_layers: int = 2, output_size: int = 24, dropout: float = 0.2):
        super().__init__()
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0
        )
        
        self.fc = nn.Linear(hidden_size, output_size)
        self.dropout = nn.Dropout(dropout)
    
    def forward(self, x):
        # x: (batch, seq_len, input_size)
        lstm_out, _ = self.lstm(x)
        # 取最后一个时间步的输出
        last_out = lstm_out[:, -1, :]
        out = self.dropout(last_out)
        out = self.fc(out)
        return out


class LSTMModel:
    """
    LSTM 时序预测模型
    
    支持多步预测，使用 seq2seq 架构
    """
    
    def __init__(self, input_size: int, pred_horizon: int = 24,
                 hidden_size: int = 64, num_layers: int = 2,
                 learning_rate: float = 0.001, batch_size: int = 32,
                 epochs: int = 100, early_stopping_patience: int = 10):
        """
        初始化模型
        
        Args:
            input_size: 输入特征数
            pred_horizon: 预测步长（默认 24 小时）
            hidden_size: LSTM 隐藏层大小
            num_layers: LSTM 层数
            learning_rate: 学习率
            batch_size: 批次大小
            epochs: 最大训练轮数
            early_stopping_patience: 早停耐心值
        """
        if not TORCH_AVAILABLE:
            raise ImportError("需要安装 torch: pip install torch")
        
        self.input_size = input_size
        self.pred_horizon = pred_horizon
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.learning_rate = learning_rate
        self.batch_size = batch_size
        self.epochs = epochs
        self.early_stopping_patience = early_stopping_patience
        
        self.model = None
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.train_history = []
    
    def create_sequences(self, X: np.ndarray, y: np.ndarray, 
                         seq_len: int = 24) -> Tuple[np.ndarray, np.ndarray]:
        """
        创建序列样本
        
        Args:
            X: 特征数据
            y: 目标数据
            seq_len: 序列长度（看过去多少步）
            
        Returns:
            Tuple: (X_seq, y_seq)
        """
        X_seq, y_seq = [], []
        for i in range(len(X) - seq_len - self.pred_horizon + 1):
            X_seq.append(X[i:i + seq_len])
            # 多步预测：预测未来 pred_horizon 步
            y_seq.append(y[i + seq_len:i + seq_len + self.pred_horizon])
        
        return np.array(X_seq), np.array(y_seq)
    
    def fit(self, X_train: np.ndarray, y_train: np.ndarray,
            X_val: Optional[np.ndarray] = None,
            y_val: Optional[np.ndarray] = None,
            seq_len: int = 24, verbose: bool = True) -> Dict[str, Any]:
        """
        训练模型
        
        Args:
            X_train: 训练特征 (n_samples, n_features)
            y_train: 训练目标 (n_samples,)
            X_val: 验证特征（可选）
            y_val: 验证目标（可选）
            seq_len: 序列长度
            verbose: 是否打印训练信息
            
        Returns:
            Dict: 训练历史
        """
        # 创建序列
        X_train_seq, y_train_seq = self.create_sequences(X_train, y_train, seq_len)
        
        if X_val is not None:
            X_val_seq, y_val_seq = self.create_sequences(X_val, y_val, seq_len)
        else:
            X_val_seq, y_val_seq = None, None
        
        # 创建数据加载器
        train_dataset = TimeSeriesDataset(X_train_seq, y_train_seq)
        train_loader = DataLoader(train_dataset, batch_size=self.batch_size, shuffle=True)
        
        # 初始化模型
        self.model = LSTMNet(
            input_size=self.input_size,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            output_size=self.pred_horizon
        ).to(self.device)
        
        criterion = nn.MSELoss()
        optimizer = torch.optim.Adam(self.model.parameters(), lr=self.learning_rate)
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode='min', factor=0.5, patience=5
        )
        
        best_val_loss = float('inf')
        patience_counter = 0
        history = {'train_loss': [], 'val_loss': []}
        
        for epoch in range(self.epochs):
            # 训练
            self.model.train()
            train_loss = 0
            for X_batch, y_batch in train_loader:
                X_batch, y_batch = X_batch.to(self.device), y_batch.to(self.device)
                
                optimizer.zero_grad()
                output = self.model(X_batch)
                loss = criterion(output, y_batch)
                loss.backward()
                optimizer.step()
                
                train_loss += loss.item()
            
            train_loss /= len(train_loader)
            history['train_loss'].append(train_loss)
            
            # 验证
            val_loss = None
            if X_val_seq is not None:
                self.model.eval()
                with torch.no_grad():
                    X_val_tensor = torch.FloatTensor(X_val_seq).to(self.device)
                    y_val_tensor = torch.FloatTensor(y_val_seq).to(self.device)
                    val_output = self.model(X_val_tensor)
                    val_loss = criterion(val_output, y_val_tensor).item()
                history['val_loss'].append(val_loss)
                scheduler.step(val_loss)
                
                if val_loss < best_val_loss:
                    best_val_loss = val_loss
                    patience_counter = 0
                else:
                    patience_counter += 1
            
            if verbose and (epoch + 1) % 10 == 0:
                msg = f"Epoch {epoch+1}/{self.epochs}, Train Loss: {train_loss:.6f}"
                if val_loss is not None:
                    msg += f", Val Loss: {val_loss:.6f}"
                print(msg)
            
            # 早停
            if patience_counter >= self.early_stopping_patience:
                if verbose:
                    print(f"早停于 epoch {epoch+1}")
                break
        
        self.train_history = history
        return history
    
    def predict(self, X: np.ndarray, seq_len: int = 24) -> np.ndarray:
        """
        预测
        
        Args:
            X: 输入特征
            seq_len: 序列长度
            
        Returns:
            np.ndarray: 预测结果 (n_samples, pred_horizon)
        """
        if self.model is None:
            raise ValueError("模型未训练")
        
        self.model.eval()
        with torch.no_grad():
            # 创建序列
            X_seq = []
            for i in range(len(X) - seq_len - self.pred_horizon + 1):
                X_seq.append(X[i:i + seq_len])
            X_seq = np.array(X_seq)
            
            X_tensor = torch.FloatTensor(X_seq).to(self.device)
            predictions = self.model(X_tensor).cpu().numpy()
        
        return predictions
    
    def save(self, path: str):
        """保存模型"""
        if self.model is not None:
            torch.save({
                'model_state_dict': self.model.state_dict(),
                'input_size': self.input_size,
                'pred_horizon': self.pred_horizon,
                'hidden_size': self.hidden_size,
                'num_layers': self.num_layers
            }, path)
    
    def load(self, path: str):
        """加载模型"""
        checkpoint = torch.load(path, map_location=self.device)
        self.input_size = checkpoint['input_size']
        self.pred_horizon = checkpoint['pred_horizon']
        self.hidden_size = checkpoint['hidden_size']
        self.num_layers = checkpoint['num_layers']
        
        self.model = LSTMNet(
            input_size=self.input_size,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            output_size=self.pred_horizon
        ).to(self.device)
        self.model.load_state_dict(checkpoint['model_state_dict'])


if __name__ == "__main__":
    print("LSTM 模型模块加载成功")
    if TORCH_AVAILABLE:
        print("PyTorch 可用")
    else:
        print("PyTorch 不可用，请安装：pip install torch")
