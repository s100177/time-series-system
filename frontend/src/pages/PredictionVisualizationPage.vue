<template>
  <div class="page-grid">
    <SectionCard eyebrow="Realtime" title="实时预测">
      <el-form label-position="top" class="stack-form">
        <div class="form-row form-row--three">
          <el-form-item label="模型版本">
            <el-select v-model="form.modelVersionId" placeholder="选择模型版本">
              <el-option
                v-for="item in modelVersions"
                :key="String(item.version_id ?? item.id)"
                :label="`${item.model_type} ${item.version_no ?? ''}`"
                :value="Number(item.version_id ?? item.id)"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="预测步长">
            <el-input-number v-model="form.horizon" :min="1" :max="336" />
          </el-form-item>
          <el-form-item label="目标字段">
            <el-select v-model="form.targetKey" placeholder="选择字段">
              <el-option v-for="field in valueFields" :key="field" :label="field" :value="field" />
            </el-select>
          </el-form-item>
        </div>

        <el-form-item label="输入数据 (CSV)">
          <el-input
            v-model="form.csvText"
            type="textarea"
            :rows="10"
            placeholder="timestamp,load,temperature\n2026-03-10T00:00:00Z,231.5,18.2"
          />
        </el-form-item>

        <el-form-item label="上传 CSV 文件">
          <el-upload :auto-upload="false" :limit="1" :on-change="handleCsvUpload">
            <el-button>选择文件</el-button>
          </el-upload>
        </el-form-item>

        <el-space>
          <el-button type="primary" :loading="predicting" @click="submitRealtime">开始预测</el-button>
          <el-button :disabled="predictionPoints.length === 0" @click="exportPrediction">导出结果</el-button>
        </el-space>
      </el-form>
    </SectionCard>

    <SectionCard eyebrow="Visualization" title="真实值 vs 预测值">
      <TimeSeriesChart :history="historySeries" :predictions="predictionPoints" :target-key="form.targetKey" />
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { UploadFile } from 'element-plus'

import SectionCard from '@/components/SectionCard.vue'
import TimeSeriesChart from '@/components/TimeSeriesChart.vue'
import { listModelVersions } from '@/api/models'
import { realtime } from '@/api/predictions'
import type { ModelVersionItem, RealtimePredictionPoint, RealtimeSeriesPoint } from '@/types/api'

const modelVersions = ref<ModelVersionItem[]>([])
const predicting = ref(false)

const historySeries = ref<RealtimeSeriesPoint[]>([])
const predictionPoints = ref<RealtimePredictionPoint[]>([])
const valueFields = ref<string[]>(['load'])

const form = reactive({
  modelVersionId: 0,
  horizon: 24,
  targetKey: 'load',
  csvText:
    'timestamp,load,temperature\n2026-03-10T00:00:00Z,231.5,18.2\n2026-03-10T01:00:00Z,228.9,17.8'
})

const parsedSeries = computed(() => parseCsvSeries(form.csvText))

function parseCsvSeries(csvText: string) {
  const lines = csvText
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)

  if (lines.length < 2) {
    return { series: [] as RealtimeSeriesPoint[], fields: [] as string[] }
  }

  const headers = lines[0].split(',').map((item) => item.trim())
  const lowerHeaders = headers.map((item) => item.toLowerCase())
  const tsIndex = lowerHeaders.findIndex((item) => item === 'timestamp' || item === 'ts')
  if (tsIndex < 0) {
    return { series: [] as RealtimeSeriesPoint[], fields: [] as string[] }
  }

  const fields = headers.filter((header) => header !== headers[tsIndex])
  const series: RealtimeSeriesPoint[] = []

  for (let i = 1; i < lines.length; i += 1) {
    const columns = lines[i].split(',').map((item) => item.trim())
    if (columns.length !== headers.length) {
      continue
    }

    const timestamp = columns[tsIndex]
    const values: Record<string, number> = {}

    headers.forEach((header, idx) => {
      if (idx === tsIndex) {
        return
      }

      const value = Number(columns[idx])
      if (!Number.isNaN(value)) {
        values[header] = value
      }
    })

    if (Object.keys(values).length > 0) {
      series.push({ timestamp, values })
    }
  }

  return { series, fields }
}

async function loadModelVersions() {
  const response = await listModelVersions({ page: 1, page_size: 100 })
  modelVersions.value = response.items
  const firstVersion = response.items[0]
  if (firstVersion && !form.modelVersionId) {
    form.modelVersionId = Number(firstVersion.version_id ?? firstVersion.id ?? 0)
  }
}

async function submitRealtime() {
  if (!form.modelVersionId) {
    ElMessage.warning('请选择模型版本')
    return
  }

  const { series, fields } = parsedSeries.value
  if (series.length === 0) {
    ElMessage.warning('请输入合法 CSV 数据，且必须包含 timestamp 列（兼容 ts）')
    return
  }

  if (fields.length > 0) {
    valueFields.value = fields
    if (!fields.includes(form.targetKey)) {
      form.targetKey = fields[0]
    }
  }

  predicting.value = true
  try {
    const result = await realtime({
      model_version_id: form.modelVersionId,
      series,
      predict_config: {
        horizon: form.horizon
      }
    })

    historySeries.value = series
    predictionPoints.value = result.prediction_points
    ElMessage.success(`预测完成，共返回 ${result.prediction_points.length} 个点位`)
  } finally {
    predicting.value = false
  }
}

async function handleCsvUpload(file: UploadFile) {
  const raw = file.raw
  if (!raw) {
    return
  }

  const text = await raw.text()
  form.csvText = text
}

function exportPrediction() {
  if (predictionPoints.value.length === 0) {
    return
  }

  const header = 'timestamp,value\n'
  const rows = predictionPoints.value.map((item) => `${item.timestamp},${item.value}`).join('\n')
  const blob = new Blob([header + rows], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)

  const link = document.createElement('a')
  link.href = url
  link.setAttribute('download', `prediction-${Date.now()}.csv`)
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)

  URL.revokeObjectURL(url)
}

onMounted(() => {
  const initial = parsedSeries.value
  if (initial.fields.length > 0) {
    valueFields.value = initial.fields
    form.targetKey = initial.fields[0]
  }

  void loadModelVersions()
})
</script>
