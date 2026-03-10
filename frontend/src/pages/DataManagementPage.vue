<template>
  <div class="page-grid">
    <SectionCard eyebrow="Datasets" title="数据集管理">
      <template #extra>
        <el-space>
          <el-button @click="loadDatasets">刷新</el-button>
          <el-button type="primary" @click="uploadVisible = true">上传数据集</el-button>
        </el-space>
      </template>

      <el-table v-loading="loading" :data="datasets" stripe>
        <el-table-column prop="name" label="数据集名称" min-width="180" />
        <el-table-column prop="frequency" label="频率" width="120" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'ready' ? 'success' : 'info'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="target_columns" label="目标列" min-width="200">
          <template #default="{ row }">
            <el-space wrap>
              <el-tag v-for="col in row.target_columns" :key="col" size="small">{{ col }}</el-tag>
            </el-space>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" min-width="180">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-space>
              <el-button text type="primary" @click="openDatasetDetail(row)">查看详情</el-button>
              <el-button text @click="openDatasetDetail(row, true)">预处理</el-button>
            </el-space>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager-wrap">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.pageSize"
          layout="total, sizes, prev, pager, next"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          @change="loadDatasets"
        />
      </div>
    </SectionCard>

    <el-dialog v-model="uploadVisible" title="上传数据集" width="640px">
      <el-form label-position="top" :model="uploadForm" class="stack-form">
        <el-form-item label="数据文件">
          <el-upload
            drag
            :auto-upload="false"
            :limit="1"
            :on-change="handleFileChange"
            :on-remove="handleFileRemove"
          >
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">拖拽 CSV/Excel 文件到这里，或点击上传</div>
          </el-upload>
        </el-form-item>
        <div class="form-row">
          <el-form-item label="数据集名称">
            <el-input v-model="uploadForm.name" placeholder="例如：华东负荷数据" />
          </el-form-item>
          <el-form-item label="数据频率">
            <el-select v-model="uploadForm.frequency" placeholder="选择频率">
              <el-option label="15 分钟" value="15min" />
              <el-option label="1 小时" value="1h" />
              <el-option label="1 天" value="1d" />
            </el-select>
          </el-form-item>
        </div>
        <div class="form-row">
          <el-form-item label="时间列">
            <el-input v-model="uploadForm.time_column" placeholder="timestamp" />
          </el-form-item>
          <el-form-item label="目标列">
            <el-input v-model="uploadForm.targetColumnsText" placeholder="load, temperature" />
          </el-form-item>
        </div>
        <el-form-item label="描述">
          <el-input v-model="uploadForm.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="uploadVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploading" @click="submitUpload">确认上传</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="drawerVisible" size="58%" :title="activeDataset?.name ?? '数据集详情'">
      <el-space direction="vertical" fill :size="20">
        <SectionCard eyebrow="Preview" title="数据预览">
          <el-table v-loading="previewLoading" :data="previewRows" max-height="260" stripe>
            <el-table-column
              v-for="column in previewColumns"
              :key="column"
              :label="column"
              :prop="column"
              min-width="140"
            />
          </el-table>
        </SectionCard>

        <SectionCard eyebrow="Quality" title="质量报告">
          <el-descriptions :column="2" border>
            <el-descriptions-item label="缺失率">{{ qualityDisplay.missing_ratio }}</el-descriptions-item>
            <el-descriptions-item label="异常值">{{ qualityDisplay.outlier_count }}</el-descriptions-item>
            <el-descriptions-item label="摘要">{{ qualityDisplay.summary }}</el-descriptions-item>
            <el-descriptions-item label="版本号">{{ activeVersionId ?? '--' }}</el-descriptions-item>
          </el-descriptions>
        </SectionCard>

        <SectionCard eyebrow="Visual" title="时序曲线">
          <TimeSeriesLineChart :points="chartPoints" title="数据预览曲线" />
        </SectionCard>

        <SectionCard eyebrow="Preprocess" title="创建预处理任务">
          <el-form label-position="top" :model="preprocessForm" class="stack-form">
            <div class="form-row">
              <el-form-item label="缺失值策略">
                <el-select v-model="preprocessForm.missing_value_strategy">
                  <el-option label="前向填充" value="forward_fill" />
                  <el-option label="均值填充" value="mean" />
                  <el-option label="删除" value="drop" />
                </el-select>
              </el-form-item>
              <el-form-item label="归一化策略">
                <el-select v-model="preprocessForm.scaling_strategy">
                  <el-option label="标准化" value="standard" />
                  <el-option label="Min-Max" value="minmax" />
                  <el-option label="Robust" value="robust" />
                </el-select>
              </el-form-item>
            </div>
            <div class="form-row">
              <el-form-item label="窗口长度">
                <el-input-number v-model="preprocessForm.window_size" :min="8" :max="512" />
              </el-form-item>
              <el-form-item label="预测步长">
                <el-input-number v-model="preprocessForm.horizon" :min="1" :max="168" />
              </el-form-item>
            </div>
            <el-form-item label="特征列">
              <el-input v-model="preprocessFeatureText" placeholder="load,temperature" />
            </el-form-item>
            <el-button type="primary" :loading="preprocessing" @click="submitPreprocess">提交预处理任务</el-button>
          </el-form>
        </SectionCard>
      </el-space>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { UploadFile } from 'element-plus'

import SectionCard from '@/components/SectionCard.vue'
import TimeSeriesLineChart from '@/components/TimeSeriesLineChart.vue'
import {
  getDataset,
  getQualityReport,
  listDatasets,
  preprocessDataset,
  previewDataset,
  uploadDataset
} from '@/api/datasets'
import type { Dataset, PreprocessPayload, QualityReport } from '@/types/api'

const datasets = ref<Dataset[]>([])
const total = ref(0)
const loading = ref(false)
const uploading = ref(false)
const previewLoading = ref(false)
const preprocessing = ref(false)

const query = reactive({
  page: 1,
  pageSize: 10
})

const uploadVisible = ref(false)
const uploadFile = ref<File | null>(null)
const uploadForm = reactive({
  name: '',
  description: '',
  time_column: 'timestamp',
  targetColumnsText: 'load',
  frequency: '1h'
})

const drawerVisible = ref(false)
const activeDataset = ref<Dataset | null>(null)
const activeVersionId = ref<number | null>(null)
const previewColumns = ref<string[]>([])
const previewRows = ref<Array<Record<string, unknown>>>([])
const qualityReport = ref<QualityReport>({})

const preprocessForm = reactive<PreprocessPayload>({
  missing_value_strategy: 'forward_fill',
  scaling_strategy: 'standard',
  window_size: 96,
  horizon: 24,
  feature_columns: ['load']
})
const preprocessFeatureText = ref('load')

const qualityDisplay = computed(() => ({
  missing_ratio:
    typeof qualityReport.value.missing_ratio === 'number'
      ? `${(qualityReport.value.missing_ratio * 100).toFixed(2)}%`
      : '--',
  outlier_count:
    typeof qualityReport.value.outlier_count === 'number' ? String(qualityReport.value.outlier_count) : '--',
  summary: qualityReport.value.summary ? JSON.stringify(qualityReport.value.summary) : '--'
}))

const chartPoints = computed(() => {
  if (!activeDataset.value || previewRows.value.length === 0) {
    return []
  }

  const timeColumn = activeDataset.value.time_column
  const targetColumn = activeDataset.value.target_columns[0]

  return previewRows.value
    .map((row) => {
      const rawTs = row[timeColumn]
      const rawValue = row[targetColumn]
      if (!rawTs || rawValue === undefined || rawValue === null) {
        return null
      }

      const value = typeof rawValue === 'number' ? rawValue : Number(rawValue)
      if (Number.isNaN(value)) {
        return null
      }

      return {
        ts: String(rawTs),
        value
      }
    })
    .filter((item): item is { ts: string; value: number } => item !== null)
})

function datasetIdOf(dataset: Dataset) {
  return dataset.dataset_id ?? dataset.id ?? 0
}

function formatDate(value?: string) {
  if (!value) {
    return '--'
  }
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function handleFileChange(file: UploadFile) {
  uploadFile.value = file.raw ?? null
}

function handleFileRemove() {
  uploadFile.value = null
}

async function loadDatasets() {
  loading.value = true
  try {
    const response = await listDatasets({ page: query.page, page_size: query.pageSize, sort_order: 'desc' })
    datasets.value = response.items
    total.value = response.total
  } finally {
    loading.value = false
  }
}

async function submitUpload() {
  if (!uploadFile.value || !uploadForm.name.trim()) {
    ElMessage.warning('请先选择文件并填写数据集名称')
    return
  }

  const targetColumns = uploadForm.targetColumnsText
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)

  if (targetColumns.length === 0) {
    ElMessage.warning('请至少填写一个目标列')
    return
  }

  uploading.value = true
  try {
    await uploadDataset({
      file: uploadFile.value,
      name: uploadForm.name.trim(),
      description: uploadForm.description.trim() || undefined,
      time_column: uploadForm.time_column.trim(),
      target_columns: targetColumns,
      frequency: uploadForm.frequency
    })
    ElMessage.success('数据集上传成功')
    uploadVisible.value = false
    uploadForm.name = ''
    uploadForm.description = ''
    uploadFile.value = null
    await loadDatasets()
  } finally {
    uploading.value = false
  }
}

async function openDatasetDetail(dataset: Dataset, openPreprocess = false) {
  const datasetId = datasetIdOf(dataset)
  if (!datasetId) {
    ElMessage.error('缺少数据集 ID')
    return
  }

  drawerVisible.value = true
  previewLoading.value = true

  try {
    const detail = await getDataset(datasetId)
    activeDataset.value = detail

    const versionId = detail.current_version_id ?? detail.latest_version_id ?? null
    activeVersionId.value = versionId

    const preview = await previewDataset(datasetId, 100)
    previewColumns.value = preview.columns
    previewRows.value = preview.rows

    if (versionId) {
      qualityReport.value = await getQualityReport(versionId)
    } else {
      qualityReport.value = {}
    }

    if (openPreprocess) {
      preprocessFeatureText.value = detail.target_columns.join(',')
    }
  } finally {
    previewLoading.value = false
  }
}

async function submitPreprocess() {
  if (!activeVersionId.value) {
    ElMessage.warning('当前数据集没有可用版本，无法创建预处理任务')
    return
  }

  preprocessForm.feature_columns = preprocessFeatureText.value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)

  preprocessing.value = true
  try {
    const result = await preprocessDataset(activeVersionId.value, preprocessForm)
    ElMessage.success(`预处理任务已创建：${result.task_id}`)
  } finally {
    preprocessing.value = false
  }
}

onMounted(() => {
  void loadDatasets()
})
</script>
