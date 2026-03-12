<template>
  <div class="page-grid page-grid--two-columns">
    <SectionCard eyebrow="Model Types" title="模型类型选择">
      <el-row :gutter="12">
        <el-col v-for="item in modelTypes" :key="item.model_type" :xs="24" :sm="12">
          <div
            class="catalog-card"
            :class="{ 'catalog-card--active': selectedModelType === item.model_type }"
            @click="selectModelType(item.model_type)"
          >
            <div class="catalog-card__header">
              <h4>{{ item.name ?? item.model_type }}</h4>
              <el-tag>{{ item.model_type }}</el-tag>
            </div>
            <p>{{ item.description ?? '暂无说明' }}</p>
            <pre>{{ stringifyConfig(item.default_train_config ?? {}) }}</pre>
          </div>
        </el-col>
      </el-row>
    </SectionCard>

    <SectionCard eyebrow="Training" title="训练配置与任务列表">
      <template #extra>
        <el-button text @click="loadTrainingData">刷新</el-button>
      </template>

      <el-form label-position="top" :model="trainForm" class="stack-form">
        <div class="form-row">
          <el-form-item label="数据集版本 ID">
            <el-input-number v-model="trainForm.dataset_version_id" :min="1" controls-position="right" />
          </el-form-item>
          <el-form-item label="模型类型">
            <el-input :model-value="selectedModelType" disabled />
          </el-form-item>
        </div>

        <el-form-item label="训练参数 JSON">
          <el-input v-model="trainConfigText" type="textarea" :rows="9" />
        </el-form-item>

        <div class="form-row">
          <el-form-item label="运行设备">
            <el-input v-model="runtime.device" placeholder="cuda:0 或 cpu" />
          </el-form-item>
          <el-form-item label="workers">
            <el-input-number v-model="runtime.num_workers" :min="0" :max="16" />
          </el-form-item>
        </div>

        <el-button type="primary" :loading="creating" @click="submitTrainingJob">创建训练任务</el-button>
      </el-form>

      <el-divider />

      <el-table v-loading="loadingJobs" :data="trainingJobs" stripe @row-click="handleSelectJob">
        <el-table-column prop="task_id" label="Task ID" min-width="220" />
        <el-table-column prop="model_type" label="模型类型" width="140" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="progress" label="进度" min-width="180">
          <template #default="{ row }">
            <el-progress :percentage="normalizeProgress(row.progress)" />
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" min-width="180">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </SectionCard>

    <SectionCard eyebrow="Loss" title="训练结果曲线">
      <template #extra>
        <span class="muted-text">点击上表行可切换任务</span>
      </template>
      <LossCurveChart :losses="selectedLosses" />
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import SectionCard from '@/components/SectionCard.vue'
import LossCurveChart from '@/components/LossCurveChart.vue'
import { createTrainingJob, getModelTypes, listTrainingJobs } from '@/api/models'
import type { ModelTypeItem, TrainingJobItem } from '@/types/api'

const modelTypes = ref<ModelTypeItem[]>([])
const selectedModelType = ref('')
const trainingJobs = ref<TrainingJobItem[]>([])
const selectedJobTaskId = ref<number | null>(null)

const loadingJobs = ref(false)
const creating = ref(false)

const trainForm = reactive({
  dataset_version_id: 1
})

const runtime = reactive({
  device: 'cuda:0',
  num_workers: 4
})

const trainConfigText = ref(
  JSON.stringify(
    {
      seq_len: 96,
      label_len: 48,
      pred_len: 24,
      batch_size: 32,
      epochs: 20,
      learning_rate: 0.0001
    },
    null,
    2
  )
)

const selectedLosses = computed(() => {
  if (selectedJobTaskId.value === null) {
    return []
  }
  const current = trainingJobs.value.find((item) => item.task_id === selectedJobTaskId.value)
  if (!current?.loss_curve || current.loss_curve.length === 0) {
    return []
  }
  return current.loss_curve
})

function stringifyConfig(config: Record<string, string | number | boolean>) {
  return JSON.stringify(config, null, 2)
}

function selectModelType(modelType: string) {
  selectedModelType.value = modelType
  const target = modelTypes.value.find((item) => item.model_type === modelType)
  if (target?.default_train_config) {
    trainConfigText.value = stringifyConfig(target.default_train_config)
  }
}

function statusType(status: string) {
  if (status === 'succeeded') return 'success'
  if (status === 'running') return 'warning'
  if (status === 'failed') return 'danger'
  return 'info'
}

function normalizeProgress(progress?: number) {
  if (!progress || Number.isNaN(progress)) {
    return 0
  }
  return Math.max(0, Math.min(100, Math.round(progress)))
}

function formatDate(value?: string) {
  if (!value) {
    return '--'
  }
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function handleSelectJob(row: TrainingJobItem) {
  selectedJobTaskId.value = row.task_id
}

async function loadTrainingData() {
  loadingJobs.value = true
  try {
    const [typesResp, jobsResp] = await Promise.all([
      getModelTypes(),
      listTrainingJobs({ page: 1, page_size: 20 })
    ])

    modelTypes.value = typesResp
    if (!selectedModelType.value && modelTypes.value.length > 0) {
      selectModelType(modelTypes.value[0].model_type)
    }

    trainingJobs.value = jobsResp.items
    if (selectedJobTaskId.value === null && trainingJobs.value.length > 0) {
      selectedJobTaskId.value = trainingJobs.value[0].task_id
    }
  } finally {
    loadingJobs.value = false
  }
}

async function submitTrainingJob() {
  if (!selectedModelType.value) {
    ElMessage.warning('请先选择模型类型')
    return
  }

  let parsedTrainConfig: Record<string, string | number | boolean>
  try {
    parsedTrainConfig = JSON.parse(trainConfigText.value) as Record<string, string | number | boolean>
  } catch {
    ElMessage.error('训练参数 JSON 格式错误')
    return
  }

  creating.value = true
  try {
    const result = await createTrainingJob({
      dataset_version_id: trainForm.dataset_version_id,
      model_type: selectedModelType.value,
      train_config: parsedTrainConfig,
      runtime_config: {
        device: runtime.device,
        num_workers: runtime.num_workers
      }
    })
    ElMessage.success(`训练任务已创建：${result.task_id}`)
    await loadTrainingData()
  } finally {
    creating.value = false
  }
}

onMounted(() => {
  void loadTrainingData()
})
</script>
