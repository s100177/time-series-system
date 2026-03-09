import type {
  Dataset,
  Model,
  ModelCatalogItem,
  MonitoringMetric,
  PredictionPoint,
  TaskStatusItem
} from '@/types/api'

export const mockDatasets: Dataset[] = [
  {
    id: 1,
    name: '华东电网负荷数据',
    description: '按小时聚合的负荷与气象特征',
    time_column: 'timestamp',
    target_columns: ['load'],
    frequency: '1h',
    status: 'uploaded',
    created_at: '2026-03-09T09:00:00Z'
  },
  {
    id: 2,
    name: '冷站能耗监测',
    description: '包含流量、温度、功率等多变量特征',
    time_column: 'collected_at',
    target_columns: ['power_kw'],
    frequency: '15min',
    status: 'ready',
    created_at: '2026-03-09T11:30:00Z'
  }
]

export const mockModelCatalog: ModelCatalogItem[] = [
  {
    key: 'informer',
    name: 'Informer',
    description: '适合长序列预测场景的基线模型',
    default_train_config: {
      seq_len: 96,
      label_len: 48,
      pred_len: 24,
      batch_size: 32,
      epochs: 20,
      learning_rate: 0.0001
    }
  },
  {
    key: 'autoformer',
    name: 'Autoformer',
    description: '基于序列分解的中长期预测模型',
    default_train_config: {
      seq_len: 96,
      label_len: 48,
      pred_len: 24,
      batch_size: 16,
      epochs: 30,
      learning_rate: 0.0002
    }
  }
]

export const mockModels: Model[] = [
  {
    id: 1,
    model_name: '华东负荷日内预测',
    model_type: 'informer',
    version_no: 'v1.0.0',
    status: 'registered',
    train_config: mockModelCatalog[0].default_train_config,
    created_at: '2026-03-09T12:00:00Z'
  },
  {
    id: 2,
    model_name: '冷站功率预测',
    model_type: 'autoformer',
    version_no: 'v1.1.0',
    status: 'registered',
    train_config: mockModelCatalog[1].default_train_config,
    created_at: '2026-03-09T13:15:00Z'
  }
]

export const mockPredictionSeries = (): {
  history: PredictionPoint[]
  forecast: PredictionPoint[]
} => {
  const history: PredictionPoint[] = []
  const forecast: PredictionPoint[] = []

  for (let index = 0; index < 24; index += 1) {
    history.push({
      ts: new Date(Date.UTC(2026, 2, 9, index)).toISOString(),
      values: {
        actual: 210 + Math.sin(index / 3) * 18 + index * 0.7
      }
    })
  }

  for (let index = 24; index < 36; index += 1) {
    forecast.push({
      ts: new Date(Date.UTC(2026, 2, 9, index)).toISOString(),
      values: {
        forecast: 226 + Math.sin(index / 4) * 14 + index * 0.8,
        upper: 240 + Math.sin(index / 4) * 16 + index * 0.8,
        lower: 212 + Math.sin(index / 4) * 12 + index * 0.8
      }
    })
  }

  return { history, forecast }
}

export const mockMonitoringMetrics: MonitoringMetric[] = [
  {
    label: '在线模型',
    value: '12',
    trend: 8.2,
    description: '最近 24 小时有请求的模型版本数'
  },
  {
    label: '预测吞吐',
    value: '2.4k/min',
    trend: 5.4,
    description: '实时预测接口分钟级平均吞吐'
  },
  {
    label: '平均延迟',
    value: '86 ms',
    trend: -12.6,
    description: 'P95 推理延迟，越低越好'
  },
  {
    label: '任务成功率',
    value: '99.3%',
    trend: 1.1,
    description: '训练与预测异步任务成功率'
  }
]

export const mockTaskStatuses: TaskStatusItem[] = [
  {
    task_id: 'train_20260309_001',
    name: '华东负荷日内训练',
    status: 'running',
    progress: 68,
    updated_at: '2026-03-10T02:18:00Z'
  },
  {
    task_id: 'predict_20260309_087',
    name: '冷站功率实时预测',
    status: 'success',
    progress: 100,
    updated_at: '2026-03-10T02:17:00Z'
  },
  {
    task_id: 'train_20260309_003',
    name: '蒸汽流量模型回放',
    status: 'failed',
    progress: 54,
    updated_at: '2026-03-10T02:16:00Z'
  }
]
