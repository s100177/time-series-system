# 预处理管道持久化设计

## 1. 问题描述

当前预处理配置在任务执行后不保留为可复用实体：
- `PreprocessConfigRequest` 仅保存在 `preprocess_jobs.config_snapshot` (JSONB)
- `dataset_versions.preprocess_snapshot` 仅记录单次版本的处理配置
- 无法在多次上传/预处理任务间复用相同的管道配置

## 2. 设计方案

### 2.1 数据库变更

新增 `preprocess_pipelines` 表：

```sql
CREATE TABLE preprocess_pipelines (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    owner_id INTEGER REFERENCES users(id),
    
    -- 管道配置 (JSONB)
    missing_value_strategy VARCHAR(32) NOT NULL,
    scaling_strategy VARCHAR(32) NOT NULL,
    outlier_strategy VARCHAR(32) DEFAULT 'none',
    outlier_threshold NUMERIC DEFAULT 3.0,
    drop_outliers BOOLEAN DEFAULT FALSE,
    fill_value JSONB,
    window_size INTEGER,
    horizon INTEGER,
    feature_columns JSONB,
    
    -- 使用统计
    usage_count INTEGER DEFAULT 0,
    last_used_at TIMESTAMPTZ,
    
    -- 生命周期
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- 索引
    CONSTRAINT chk_missing_strategy CHECK (
        missing_value_strategy IN ('drop', 'mean', 'median', 'mode', 'forward_fill', 'backward_fill', 'constant')
    ),
    CONSTRAINT chk_scaling_strategy CHECK (
        scaling_strategy IN ('none', 'standard', 'minmax', 'robust')
    ),
    CONSTRAINT chk_outlier_strategy CHECK (
        outlier_strategy IN ('none', 'zscore', 'iqr')
    )
);

CREATE INDEX ix_pipelines_owner_active ON preprocess_pipelines(owner_id, is_active);
CREATE INDEX ix_pipelines_usage ON preprocess_pipelines(usage_count DESC);
```

### 2.2 API 设计

#### 2.2.1 创建管道
```
POST /api/v1/preprocess-pipelines
Request:
{
  "name": "standard-numeric-pipeline",
  "description": "Standard preprocessing for numeric time series",
  "missing_value_strategy": "forward_fill",
  "scaling_strategy": "standard",
  "outlier_strategy": "zscore",
  "outlier_threshold": 3.0,
  "drop_outliers": false
}

Response: 201
{
  "code": 0,
  "data": {
    "id": 1,
    "name": "standard-numeric-pipeline",
    "created_at": "2026-03-13T10:00:00Z"
  }
}
```

#### 2.2.2 管道列表
```
GET /api/v1/preprocess-pipelines?page=1&page_size=20&keyword=standard
Response:
{
  "items": [...],
  "page": 1,
  "page_size": 20,
  "total": 5
}
```

#### 2.2.3 管道详情
```
GET /api/v1/preprocess-pipelines/{id}
Response:
{
  "id": 1,
  "name": "standard-numeric-pipeline",
  "description": "...",
  "missing_value_strategy": "forward_fill",
  "scaling_strategy": "standard",
  "outlier_strategy": "zscore",
  "outlier_threshold": 3.0,
  "drop_outliers": false,
  "fill_value": null,
  "window_size": null,
  "horizon": null,
  "feature_columns": null,
  "usage_count": 3,
  "last_used_at": "2026-03-13T09:00:00Z",
  "is_active": true,
  "created_at": "2026-03-13T08:00:00Z",
  "updated_at": "2026-03-13T09:00:00Z"
}
```

#### 2.2.4 更新管道
```
PUT /api/v1/preprocess-pipelines/{id}
Request:
{
  "name": "updated-name",
  "description": "updated description",
  "scaling_strategy": "minmax"
}
```

#### 2.2.5 删除管道
```
DELETE /api/v1/preprocess-pipelines/{id}
Response: 204 No Content
```

#### 2.2.6 上传数据集时引用管道
```
POST /api/v1/datasets/upload
multipart/form-data:
- file: (binary)
- name: "my-dataset"
- time_column: "timestamp"
- target_columns: "value"
- frequency: "1h"
- pipeline_id: 1  # 新增字段，可选

Response:
{
  "dataset_id": 1,
  "dataset_version_id": 1,
  "preprocess_task_id": 1,
  "status": "processing"
}
```

### 2.3 服务层接口

```python
class PreprocessPipelineService:
    async def create_pipeline(
        self,
        session: AsyncSession,
        *,
        name: str,
        config: PreprocessConfigRequest,
        description: str | None = None,
        owner_id: int | None = None,
        audit: AuditContext | None = None,
    ) -> PreprocessPipeline
    
    async def get_pipeline(
        self,
        session: AsyncSession,
        pipeline_id: int,
    ) -> PreprocessPipeline
    
    async def list_pipelines(
        self,
        session: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        owner_id: int | None = None,
    ) -> PaginatedResponse[PreprocessPipelineRead]
    
    async def update_pipeline(
        self,
        session: AsyncSession,
        pipeline_id: int,
        *,
        name: str | None = None,
        description: str | None = None,
        config: PreprocessConfigRequest | None = None,
        audit: AuditContext | None = None,
    ) -> PreprocessPipeline
    
    async def delete_pipeline(
        self,
        session: AsyncSession,
        pipeline_id: int,
        audit: AuditContext | None = None,
    ) -> None
    
    async def increment_usage(
        self,
        session: AsyncSession,
        pipeline_id: int,
    ) -> None
    
    def to_config_request(self, pipeline: PreprocessPipeline) -> PreprocessConfigRequest:
        """将管道转换为预处理配置请求对象"""
```

### 2.4 与现有流程集成

#### 2.4.1 上传数据集时
```python
# backend/app/routers/datasets.py
async def upload_dataset(
    file: UploadFile,
    name: str = Form(...),
    pipeline_id: int | None = Form(default=None),  # 新增
    ...
):
    if pipeline_id is not None:
        # 从管道加载配置
        pipeline = await pipeline_service.get_pipeline(session, pipeline_id)
        config = pipeline_service.to_config_request(pipeline)
        await pipeline_service.increment_usage(session, pipeline_id)
    else:
        # 使用传入的配置
        config = PreprocessConfigRequest(...)
    
    # 继续原有流程
    version = await dataset_service.create_dataset_with_file(...)
```

## 3. 实现顺序

1. 创建数据库模型 `backend/app/models/preprocess_pipeline.py`
2. 创建 Schema `backend/app/schemas/pipeline.py`
3. 创建服务 `backend/app/services/pipeline_service.py`
4. 创建路由 `backend/app/routers/pipelines.py`
5. 修改上传接口支持 `pipeline_id` 参数
6. 编写真实测试
7. 运行回归测试

## 4. 测试策略

### 4.1 单元测试
- 管道 CRUD 操作
- 配置转换逻辑
- 使用计数更新

### 4.2 集成测试
- 上传数据集时引用管道
- 管道配置正确应用到预处理任务

### 4.3 契约测试
- API 响应结构验证
- 枚举约束校验
