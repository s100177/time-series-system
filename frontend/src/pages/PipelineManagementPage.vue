<template>
  <div class="page-grid">
    <SectionCard eyebrow="Pipeline Management" title="预处理管道管理">
      <template #extra>
        <el-button type="primary" @click="showCreateDialog">新建管道</el-button>
      </template>

      <el-form inline class="pipeline-filter" @submit.prevent>
        <el-form-item label="关键词">
          <el-input v-model="filters.keyword" placeholder="搜索管道名称" clearable @clear="loadPipelines" />
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="filters.include_inactive">包含未激活</el-checkbox>
        </el-form-item>
        <el-form-item>
          <el-space>
            <el-button type="primary" @click="loadPipelines">查询</el-button>
            <el-button @click="resetFilters">重置</el-button>
          </el-space>
        </el-form-item>
      </el-form>

      <el-table v-loading="loading" :data="pipelines" stripe>
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="名称" min-width="180" />
        <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
        <el-table-column prop="usage_count" label="使用次数" width="100" sortable />
        <el-table-column prop="is_active" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'">
              {{ row.is_active ? '激活' : '未激活' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="missing_value_strategy" label="缺失值处理" width="120" />
        <el-table-column prop="scaling_strategy" label="标准化" width="100" />
        <el-table-column prop="last_used_at" label="最后使用" width="180">
          <template #default="{ row }">{{ formatDate(row.last_used_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-space>
              <el-button text type="primary" @click="viewPipeline(row.id)">详情</el-button>
              <el-button text @click="editPipeline(row)">编辑</el-button>
              <el-button text type="danger" @click="deletePipeline(row.id)">删除</el-button>
            </el-space>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager-wrap">
        <el-pagination
          v-model:current-page="page.page"
          v-model:page-size="page.pageSize"
          layout="total, sizes, prev, pager, next"
          :total="page.total"
          :page-sizes="[10, 20, 50, 100]"
          @current-change="loadPipelines"
          @size-change="loadPipelines"
        />
      </div>
    </SectionCard>

    <!-- Create/Edit Dialog -->
    <el-dialog
      v-model="dialogVisible"
      :title="isEditing ? '编辑管道' : '新建管道'"
      width="700px"
      @close="resetForm"
    >
      <el-form ref="formRef" :model="pipelineForm" :rules="rules" label-width="140px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="pipelineForm.name" placeholder="管道名称" />
        </el-form-item>

        <el-form-item label="描述" prop="description">
          <el-input v-model="pipelineForm.description" type="textarea" :rows="3" placeholder="可选描述" />
        </el-form-item>

        <el-divider content-position="left">数据处理策略</el-divider>

        <el-form-item label="缺失值处理" prop="missing_value_strategy">
          <el-select v-model="pipelineForm.missing_value_strategy" style="width: 100%">
            <el-option label="删除" value="drop" />
            <el-option label="均值填充" value="mean" />
            <el-option label="中位数填充" value="median" />
            <el-option label="众数填充" value="mode" />
            <el-option label="前向填充" value="forward_fill" />
            <el-option label="后向填充" value="backward_fill" />
            <el-option label="常数填充" value="constant" />
          </el-select>
        </el-form-item>

        <el-form-item label="标准化方法" prop="scaling_strategy">
          <el-select v-model="pipelineForm.scaling_strategy" style="width: 100%">
            <el-option label="无" value="none" />
            <el-option label="Z-Score 标准化" value="standard" />
            <el-option label="Min-Max 标准化" value="minmax" />
            <el-option label="Robust 标准化" value="robust" />
          </el-select>
        </el-form-item>

        <el-divider content-position="left">异常值处理</el-divider>

        <el-form-item label="异常值检测" prop="outlier_strategy">
          <el-select v-model="pipelineForm.outlier_strategy" style="width: 100%">
            <el-option label="无" value="none" />
            <el-option label="Z-Score" value="zscore" />
            <el-option label="IQR" value="iqr" />
          </el-select>
        </el-form-item>

        <el-form-item v-if="pipelineForm.outlier_strategy !== 'none'" label="异常值阈值" prop="outlier_threshold">
          <el-input-number v-model="pipelineForm.outlier_threshold" :min="0.1" :max="10" :step="0.1" />
        </el-form-item>

        <el-form-item v-if="pipelineForm.outlier_strategy !== 'none'" label="删除异常值" prop="drop_outliers">
          <el-switch v-model="pipelineForm.drop_outliers" />
        </el-form-item>

        <el-form-item v-if="pipelineForm.missing_value_strategy === 'constant'" label="填充值" prop="fill_value">
          <el-input-number v-model="pipelineForm.fill_value" :precision="2" :step="0.1" />
        </el-form-item>

        <el-divider content-position="left">序列配置</el-divider>

        <el-form-item label="窗口大小" prop="window_size">
          <el-input-number v-model="pipelineForm.window_size" :min="1" :max="1000" placeholder="输入序列长度" />
        </el-form-item>

        <el-form-item label="预测步长" prop="horizon">
          <el-input-number v-model="pipelineForm.horizon" :min="1" :max="100" placeholder="预测未来步数" />
        </el-form-item>

        <el-form-item label="特征列" prop="feature_columns">
          <el-select v-model="pipelineForm.feature_columns" multiple filterable placeholder="选择特征列" style="width: 100%">
            <el-option label="col_1" value="col_1" />
            <el-option label="col_2" value="col_2" />
            <el-option label="col_3" value="col_3" />
          </el-select>
          <div class="form-tip">留空表示使用所有数值列</div>
        </el-form-item>

        <el-form-item label="激活状态" prop="is_active">
          <el-switch v-model="pipelineForm.is_active" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">确定</el-button>
      </template>
    </el-dialog>

    <!-- View Detail Dialog -->
    <el-dialog v-model="detailVisible" title="管道详情" width="700px">
      <el-descriptions v-if="selectedPipeline" :column="2" border>
        <el-descriptions-item label="ID">{{ selectedPipeline.id }}</el-descriptions-item>
        <el-descriptions-item label="名称">{{ selectedPipeline.name }}</el-descriptions-item>
        <el-descriptions-item label="描述" :span="2">{{ selectedPipeline.description ?? '--' }}</el-descriptions-item>
        <el-descriptions-item label="缺失值处理">{{ selectedPipeline.missing_value_strategy }}</el-descriptions-item>
        <el-descriptions-item label="标准化">{{ selectedPipeline.scaling_strategy }}</el-descriptions-item>
        <el-descriptions-item label="异常值策略">{{ selectedPipeline.outlier_strategy }}</el-descriptions-item>
        <el-descriptions-item label="异常值阈值">{{ selectedPipeline.outlier_threshold }}</el-descriptions-item>
        <el-descriptions-item label="删除异常值">{{ selectedPipeline.drop_outliers ? '是' : '否' }}</el-descriptions-item>
        <el-descriptions-item label="填充值">{{ selectedPipeline.fill_value ?? '--' }}</el-descriptions-item>
        <el-descriptions-item label="窗口大小">{{ selectedPipeline.window_size ?? '--' }}</el-descriptions-item>
        <el-descriptions-item label="预测步长">{{ selectedPipeline.horizon ?? '--' }}</el-descriptions-item>
        <el-descriptions-item label="特征列" :span="2">{{ selectedPipeline.feature_columns?.join(', ') ?? '全部' }}</el-descriptions-item>
        <el-descriptions-item label="使用次数">{{ selectedPipeline.usage_count }}</el-descriptions-item>
        <el-descriptions-item label="最后使用">{{ formatDate(selectedPipeline.last_used_at) }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="selectedPipeline.is_active ? 'success' : 'info'">
            {{ selectedPipeline.is_active ? '激活' : '未激活' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ formatDate(selectedPipeline.created_at) }}</el-descriptions-item>
        <el-descriptions-item label="更新时间">{{ formatDate(selectedPipeline.updated_at) }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'

import { createPipeline, deletePipeline, getPipeline, listPipelines, updatePipeline } from '@/api/pipelines'
import type { PreprocessPipeline, PreprocessPipelineCreate, PreprocessPipelineListItem, PreprocessPipelineUpdate } from '@/types/api'

interface Filters {
  keyword: string
  include_inactive: boolean
}

interface Page {
  page: number
  pageSize: number
  total: number
}

const loading = ref(false)
const submitting = ref(false)
const pipelines = ref<PreprocessPipelineListItem[]>([])
const dialogVisible = ref(false)
const detailVisible = ref(false)
const isEditing = ref(false)
const editingId = ref<number | null>(null)
const selectedPipeline = ref<PreprocessPipeline | null>(null)
const formRef = ref<FormInstance | null>(null)

const filters = reactive<Filters>({
  keyword: '',
  include_inactive: false
})

const page = reactive<Page>({
  page: 1,
  pageSize: 20,
  total: 0
})

const pipelineForm = reactive<PreprocessPipelineCreate & { is_active: boolean }>({
  name: '',
  description: '',
  missing_value_strategy: 'forward_fill',
  scaling_strategy: 'standard',
  outlier_strategy: 'none',
  outlier_threshold: 3.0,
  drop_outliers: false,
  fill_value: undefined,
  window_size: undefined,
  horizon: undefined,
  feature_columns: [],
  is_active: true
})

const rules: FormRules = {
  name: [{ required: true, message: '请输入管道名称', trigger: 'blur' }]
}

onMounted(() => {
  loadPipelines()
})

async function loadPipelines() {
  loading.value = true
  try {
    const data = await listPipelines({
      page: page.page,
      page_size: page.pageSize,
      keyword: filters.keyword || undefined,
      include_inactive: filters.include_inactive
    })
    pipelines.value = data.items
    page.total = data.total
  } catch (error) {
    ElMessage.error('加载管道列表失败')
    console.error(error)
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.keyword = ''
  filters.include_inactive = false
  page.page = 1
  loadPipelines()
}

function showCreateDialog() {
  isEditing.value = false
  editingId.value = null
  dialogVisible.value = true
}

async function viewPipeline(id: number) {
  try {
    selectedPipeline.value = await getPipeline(id)
    detailVisible.value = true
  } catch (error) {
    ElMessage.error('加载管道详情失败')
    console.error(error)
  }
}

function editPipeline(pipeline: PreprocessPipelineListItem) {
  isEditing.value = true
  editingId.value = pipeline.id
  pipelineForm.name = pipeline.name
  pipelineForm.description = pipeline.description ?? ''
  pipelineForm.is_active = pipeline.is_active
  dialogVisible.value = true
}

async function submitForm() {
  if (!formRef.value) return

  await formRef.value.validate(async (valid) => {
    if (!valid) return

    submitting.value = true
    try {
      const payload: PreprocessPipelineCreate = {
        name: pipelineForm.name,
        description: pipelineForm.description || undefined,
        missing_value_strategy: pipelineForm.missing_value_strategy,
        scaling_strategy: pipelineForm.scaling_strategy,
        outlier_strategy: pipelineForm.outlier_strategy,
        outlier_threshold: pipelineForm.outlier_threshold,
        drop_outliers: pipelineForm.drop_outliers,
        fill_value: pipelineForm.fill_value,
        window_size: pipelineForm.window_size,
        horizon: pipelineForm.horizon,
        feature_columns: pipelineForm.feature_columns?.length ? pipelineForm.feature_columns : undefined
      }

      if (isEditing.value && editingId.value) {
        await updatePipeline(editingId.value, {
          ...payload,
          is_active: pipelineForm.is_active
        } as PreprocessPipelineUpdate)
        ElMessage.success('更新成功')
      } else {
        await createPipeline(payload)
        ElMessage.success('创建成功')
      }

      dialogVisible.value = false
      loadPipelines()
    } catch (error) {
      ElMessage.error(isEditing.value ? '更新失败' : '创建失败')
      console.error(error)
    } finally {
      submitting.value = false
    }
  })
}

async function deletePipeline(id: number) {
  try {
    await ElMessageBox.confirm('确定要删除此管道吗？', '确认删除', {
      type: 'warning'
    })
    await deletePipeline(id)
    ElMessage.success('删除成功')
    loadPipelines()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除失败')
      console.error(error)
    }
  }
}

function resetForm() {
  pipelineForm.name = ''
  pipelineForm.description = ''
  pipelineForm.missing_value_strategy = 'forward_fill'
  pipelineForm.scaling_strategy = 'standard'
  pipelineForm.outlier_strategy = 'none'
  pipelineForm.outlier_threshold = 3.0
  pipelineForm.drop_outliers = false
  pipelineForm.fill_value = undefined
  pipelineForm.window_size = undefined
  pipelineForm.horizon = undefined
  pipelineForm.feature_columns = []
  pipelineForm.is_active = true
  formRef.value?.resetFields()
}

function formatDate(dateStr: string | null | undefined): string {
  if (!dateStr) return '--'
  return new Date(dateStr).toLocaleString('zh-CN')
}
</script>

<style scoped lang="scss">
.pipeline-filter {
  margin-bottom: 16px;
}

.pager-wrap {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}

.form-tip {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 4px;
}
</style>
