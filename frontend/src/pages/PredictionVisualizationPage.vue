<template>
  <div class="page-grid">
    <SectionCard eyebrow="Realtime" title="实时预测请求">
      <template #extra>
        <el-tag :type="predictionStore.usingMock ? 'warning' : 'success'">
          {{ predictionStore.usingMock ? 'Mock 曲线' : 'API 驱动' }}
        </el-tag>
      </template>

      <el-form label-position="top" :model="form" class="stack-form">
        <div class="form-row">
          <el-form-item label="模型版本">
            <el-select v-model="form.modelId" placeholder="选择模型">
              <el-option
                v-for="item in modelStore.modelOptions"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="关联数据集">
            <el-select v-model="form.datasetId" clearable placeholder="可选">
              <el-option
                v-for="dataset in datasetStore.latestDatasets"
                :key="dataset.id"
                :label="dataset.name"
                :value="dataset.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="预测步长">
            <el-input-number v-model="form.horizon" :min="1" :max="168" />
          </el-form-item>
        </div>

        <el-form-item label="输入序列 JSON">
          <el-input v-model="form.seriesText" type="textarea" :rows="10" />
        </el-form-item>

        <el-space>
          <el-button type="primary" :loading="predictionStore.loading" @click="handlePredict">提交预测</el-button>
          <span v-if="predictionStore.latestTask" class="muted-text">
            最近任务：{{ predictionStore.latestTask.task_id }} / {{ predictionStore.latestTask.status }}
          </span>
        </el-space>
      </el-form>
    </SectionCard>

    <SectionCard eyebrow="Visualization" title="预测结果时序图">
      <TimeSeriesChart
        :history="predictionStore.chartData.history"
        :forecast="predictionStore.chartData.forecast"
      />
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive } from 'vue'
import { ElMessage } from 'element-plus'

import SectionCard from '@/components/SectionCard.vue'
import TimeSeriesChart from '@/components/TimeSeriesChart.vue'
import { useDatasetStore } from '@/stores/datasets'
import { useModelStore } from '@/stores/models'
import { usePredictionStore } from '@/stores/predictions'
import { mockPredictionSeries } from '@/utils/mock-data'
import type { PredictionPoint } from '@/types/api'
import type { PredictionFormState } from '@/types/forms'

const modelStore = useModelStore()
const datasetStore = useDatasetStore()
const predictionStore = usePredictionStore()

const defaultSeries = mockPredictionSeries().history.map((item) => ({
  ts: item.ts,
  values: {
    load: item.values.actual ?? 0
  }
}))

const form = reactive<PredictionFormState>({
  modelId: null,
  datasetId: null,
  horizon: 24,
  seriesText: JSON.stringify(defaultSeries, null, 2)
})

async function handlePredict() {
  if (!form.modelId) {
    ElMessage.warning('请选择模型')
    return
  }

  let series: PredictionPoint[]
  try {
    series = JSON.parse(form.seriesText) as PredictionPoint[]
  } catch {
    ElMessage.error('输入序列必须是合法 JSON')
    return
  }

  const result = await predictionStore.submitPrediction({
    model_id: form.modelId,
    dataset_id: form.datasetId ?? undefined,
    series,
    predict_config: {
      horizon: form.horizon
    }
  })

  ElMessage.success(`预测任务已提交: ${result.task_id}`)
}

onMounted(() => {
  void Promise.all([modelStore.fetchModels(), datasetStore.fetchDatasets()])
})
</script>
