<template>
  <div class="page-grid page-grid--two-columns">
    <SectionCard eyebrow="Batch Prediction" title="创建批量预测任务">
      <el-form label-position="top" :model="batchForm" class="stack-form">
        <div class="form-row">
          <el-form-item label="模型版本 ID" required>
            <el-input-number
              v-model="batchForm.model_version_id"
              :min="1"
              controls-position="right"
              placeholder="选择已训练好的模型版本"
            />
          </el-form-item>
          <el-form-item label="数据集版本 ID (可选)">
            <el-input-number
              v-model="batchForm.dataset_version_id"
              :min="1"
              controls-position="right"
              placeholder="对数据集进行批量预测"
            />
          </el-form-item>
        </div>

        <el-form-item label="输入文件 URI (可选)">
          <el-input
            v-model="batchForm.input_file_uri"
            placeholder="s3://bucket/data.csv 或 /path/to/file.csv"
          />
          <div class="form-tip">提供数据集版本 ID 或输入文件 URI 其中之一即可</div>
        </el-form-item>

        <el-form-item label="预测配置 JSON">
          <el-input
            v-model="predictConfigText"
            type="textarea"
            :rows="6"
            placeholder='{"horizon": 24, "batch_size": 64}'
          />
          <div class="form-tip">常用配置：horizon (预测步长), batch_size (批次大小)</div>
        </el-form-item>

        <el-form-item label="输出格式">
          <el-select v-model="batchForm.output_format" style="width: 100%">
            <el-option label="CSV" value="csv" />
          </el-select>
        </el-form-item>

        <el-button type="primary" :loading="creating" @click="submitBatchJob">创建批量预测任务</el-button>
      </el-form>
    </SectionCard>

    <SectionCard eyebrow="Job History" title="批量预测任务列表">
      <template #extra>
        <el-button text @click="loadBatchJobs">刷新</el-button>
      </template>

      <el-table v-loading="loadingJobs" :data="batchJobs" stripe @row-click="handleSelectJob">
        <el-table-column prop="prediction_job_id" label="Job ID" min-width="120" />
        <el-table-column prop="task_id" label="Task ID" min-width="120" />
        <el-table-column prop="status" label="状态" width="140">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" min-width="180">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column prop="finished_at" label="完成时间" min-width="180">
          <template #default="{ row }">{{ row.finished_at ? formatDate(row.finished_at) : '-' }}</template>
        </el-table-column>
      </el-table>
    </SectionCard>

    <SectionCard eyebrow="Results" title="预测结果">
      <template #extra>
        <span class="muted-text">点击上表行可查看结果</span>
      </template>

      <div v-if="selectedJob" class="results-panel">
        <div class="result-header">
          <h4>任务 #{{ selectedJob.prediction_job_id }}</h4>
          <el-tag :type="statusType(selectedJob.status)">{{ selectedJob.status }}</el-tag>
        </div>

        <div v-if="loadingResults" class="loading-results">
          <el-skeleton :rows="3" animated />
        </div>

        <div v-else-if="resultsError" class="error-state">
          <el-alert type="error" :closable="false">
            <p>加载结果失败：{{ resultsError }}</p>
          </el-alert>
        </div>

        <div v-else-if="selectedJobResult" class="result-content">
          <el-descriptions :column="2" border>
            <el-descriptions-item label="状态">
              <el-tag :type="statusType(selectedJobResult.status)">{{ selectedJobResult.status }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="总数据点数">
              {{ selectedJobResult.total_points ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item v-if="selectedJobResult.result_file_uri" label="结果文件" :span="2">
              <el-link type="primary" :href="selectedJobResult.result_file_uri" target="_blank">
                {{ selectedJobResult.result_file_uri }}
              </el-link>
            </el-descriptions-item>
          </el-descriptions>

          <el-divider v-if="selectedJobResult.sample_points?.length" />

          <div v-if="selectedJobResult.sample_points?.length">
            <h5>样本预测点 (前 10 条)</h5>
            <el-table :data="selectedJobResult.sample_points" stripe size="small">
              <el-table-column prop="timestamp" label="时间戳" min-width="180" />
              <el-table-column prop="series_key" label="序列" min-width="120" />
              <el-table-column prop="value" label="预测值" min-width="120">
                <template #default="{ row }">
                  {{ typeof row.value === 'number' ? row.value.toFixed(4) : row.value }}
                </template>
              </el-table-column>
            </el-table>
          </div>

          <div v-if="selectedJobResult.summary_metrics">
            <el-divider />
            <h5>汇总指标</h5>
            <el-table :data="summaryMetricsTableData" stripe size="small">
              <el-table-column prop="metric" label="指标" min-width="150" />
              <el-table-column prop="value" label="值" min-width="150">
                <template #default="{ row }">
                  {{ typeof row.value === 'number' ? row.value.toFixed(4) : row.value }}
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>

        <div v-else class="empty-state">
          <el-empty description="请选择一个任务查看结果" />
        </div>
      </div>
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import SectionCard from '@/components/SectionCard.vue'
import { createBatchJob, listBatchJobs, getBatchResults } from '@/api/predictions'
import type {
  BatchPredictionJobItem,
  BatchPredictionSummary,
  CreateBatchPredictionPayload
} from '@/types/api'

const batchForm = reactive<CreateBatchPredictionPayload>({
  model_version_id: 1,
  dataset_version_id: undefined,
  input_file_uri: '',
  predict_config: {
    horizon: 24,
    batch_size: 64
  },
  output_format: 'csv'
})

const predictConfigText = ref('{"horizon": 24, "batch_size": 64}')

const batchJobs = ref<BatchPredictionJobItem[]>([])
const selectedJob = ref<BatchPredictionJobItem | null>(null)
const selectedJobResult = ref<BatchPredictionSummary | null>(null)

const loadingJobs = ref(false)
const loadingResults = ref(false)
const creating = ref(false)
const resultsError = ref<string | null>(null)

const summaryMetricsTableData = computed(() => {
  if (!selectedJobResult.value?.summary_metrics) return []
  return Object.entries(selectedJobResult.value.summary_metrics).map(([metric, value]) => ({
    metric,
    value
  }))
})

function statusType(status: string): '' | 'success' | 'warning' | 'danger' | 'info' {
  const map: Record<string, '' | 'success' | 'warning' | 'danger' | 'info'> = {
    created: 'info',
    queued: 'warning',
    running: 'warning',
    succeeded: 'success',
    failed: 'danger',
    cancel_requested: 'warning',
    cancelled: 'info'
  }
  return map[status] || 'info'
}

function formatDate(dateStr: string | undefined | null): string {
  if (!dateStr) return '-'
  try {
    return new Date(dateStr).toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit'
    })
  } catch {
    return dateStr
  }
}

async function loadBatchJobs() {
  loadingJobs.value = true
  try {
    const response = await listBatchJobs({ page: 1, page_size: 50 })
    batchJobs.value = response.items || []
    if (batchJobs.value.length > 0 && !selectedJob.value) {
      handleSelectJob(batchJobs.value[0])
    }
  } catch (error) {
    console.error('Failed to load batch jobs:', error)
    ElMessage.error('加载批量预测任务失败')
  } finally {
    loadingJobs.value = false
  }
}

async function handleSelectJob(job: BatchPredictionJobItem) {
  selectedJob.value = job
  selectedJobResult.value = null
  resultsError.value = null

  if (job.status === 'succeeded') {
    loadingResults.value = true
    try {
      const result = await getBatchResults(job.prediction_job_id || job.id || 0)
      selectedJobResult.value = result
    } catch (error) {
      console.error('Failed to load job results:', error)
      resultsError.value = '加载结果失败'
    } finally {
      loadingResults.value = false
    }
  }
}

async function submitBatchJob() {
  if (!batchForm.model_version_id) {
    ElMessage.warning('请选择模型版本 ID')
    return
  }

  if (!batchForm.dataset_version_id && !batchForm.input_file_uri) {
    ElMessage.warning('请提供数据集版本 ID 或输入文件 URI')
    return
  }

  let predictConfig: Record<string, string | number | boolean>
  try {
    predictConfig = JSON.parse(predictConfigText.value)
  } catch (error) {
    ElMessage.error('预测配置 JSON 格式错误')
    return
  }

  creating.value = true
  try {
    const payload: CreateBatchPredictionPayload = {
      model_version_id: batchForm.model_version_id,
      dataset_version_id: batchForm.dataset_version_id,
      input_file_uri: batchForm.input_file_uri || undefined,
      predict_config: predictConfig,
      output_format: batchForm.output_format
    }

    const result = await createBatchJob(payload)
    ElMessage.success(`批量预测任务创建成功！Job ID: ${result.prediction_job_id}`)

    await loadBatchJobs()

    batchForm.model_version_id = 1
    batchForm.dataset_version_id = undefined
    batchForm.input_file_uri = ''
    predictConfigText.value = '{"horizon": 24, "batch_size": 64}'
  } catch (error) {
    console.error('Failed to create batch job:', error)
    ElMessage.error('创建批量预测任务失败')
  } finally {
    creating.value = false
  }
}

onMounted(() => {
  loadBatchJobs()
})
</script>

<style scoped>
.page-grid--two-columns {
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
}

@media (min-width: 1200px) {
  .page-grid--two-columns {
    grid-template-columns: 1fr 1fr;
  }

  .page-grid--two-columns > :last-child {
    grid-column: 1 / -1;
  }
}

.stack-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.form-tip {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 4px;
}

.muted-text {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.results-panel {
  padding: 8px 0;
}

.result-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.result-header h4 {
  margin: 0;
  font-size: 16px;
}

.loading-results,
.error-state,
.empty-state {
  padding: 24px 0;
}

.result-content h5 {
  margin: 16px 0 12px;
  font-size: 14px;
  font-weight: 600;
}
</style>
