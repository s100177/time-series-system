# Algorithm

该目录提供一个独立的时序预测训练子系统，接口与 Time-Series-Library 常见训练范式保持一致：

- `datasets.py` 负责滑窗样本构造和 `DataLoader` 创建
- `models/` 包含 `Informer`、`Autoformer`、`Transformer`
- `engine/trainer.py` 提供训练、验证、测试、AMP、检查点和多 GPU 包装
- `train.py` 通过 JSON 超参数配置启动完整训练流程

示例命令：

```bash
python3 -m algorithm.train --config algorithm/configs/example.json
```
