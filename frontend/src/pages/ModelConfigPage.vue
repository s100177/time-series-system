<template>
  <div class="page-grid page-grid--two-columns">
    <SectionCard eyebrow="Catalog" title="模型模板">
      <template #extra>
        <el-button text @click="refresh">刷新</el-button>
      </template>

      <el-row :gutter="16">
        <el-col v-for="item in modelStore.catalog" :key="item.key" :xs="24" :sm="12">
          <div class="catalog-card" @click="applyTemplate(item)">
            <div class="catalog-card__header">
              <h4>{{ item.name }}</h4>
              <el-tag>{{ item.key }}</el-tag>
            </div>
            <p>{{ item.description }}</p>
            <pre>{{ stringifyConfig(item.default_train_config) }}</pre>
          </div>
        </el-col>
      </el-row>
    </SectionCard>

    <SectionCard eyebrow="Registry" title="模型注册与训练">
      <template #extra>
        <el-tag :type="modelStore.usingMock ? 'warning' : 'success'">
          {{ modelStore.usingMock ? 'Mock 数据' : 'API 数据' }}
        </el-tag>
      </template>

      <el-form label-position="top" :model="form" class="stack-form">
        <div class="form-row">
          <el-form-item label="模型名称">
            <el-input v-model="form.modelName" placeholder="例如：华东负荷日内预测" />
          </el-form-item>
          <el-form-item label="版本号">
            <el-input v-model="form.versionNo" placeholder="v1.0.0" />
          </el-form-item>
        </div>
        <div class="form-row">
          <el-form-item label="模型类型">
            <el-select v-model="form.modelType" placeholder="选择模型">
              <el-option
                v-for="item in modelStore.catalog"
                :key="item.key"
                :label="item.name"
                :value="item.key"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="训练数据集">
            <el-select v-model="form.datasetId" placeholder="选择数据集">
              <el-option
                v-for="dataset in datasetStore.latestDatasets"
                :key="dataset.id"
                :label="dataset.name"
                :value="dataset.id"
              />
            </el-select>
          </el-form-item>
        </div>

        <el-form-item label="训练配置 JSON">
          <el-input v-model="form.trainConfigText" type="textarea" :rows="10" />
        </el-form-item>

        <el-space>
          <el-button type="primary" :loading="modelStore.loading" @click="handleCreateModel">注册模型</el-button>
          <el-button :disabled="!selectedModelId || !form.datasetId" @click="handleTrain">创建训练任务</el-button>
        </el-space>
      </el-form>

      <el-divider />

      <el-table :data="modelStore.models" stripe>
        <el-table-column prop="model_name" label="模型名称" min-width="200" />
        <el-table-column prop="model_type" label="类型" width="120" />
        <el-table-column prop="version_no" label="版本" width="120" />
        <el-table-column prop="status" label="状态" width="120" />
        <el-table-column prop="created_at" label="创建时间" min-width="180">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive } from 'vue'
import { ElMessage } from 'element-plus'

import SectionCard from '@/components/SectionCard.vue'
import { useDatasetStore } from '@/stores/datasets'
import { useModelStore } from '@/stores/models'
import type { ModelCatalogItem } from '@/types/api'
import type { ModelFormState } from '@/types/forms'

const modelStore = useModelStore()
const datasetStore = useDatasetStore()

const form = reactive<ModelFormState>({
  modelName: '',
  modelType: '',
  versionNo: 'v1.0.0',
  datasetId: null,
  trainConfigText: JSON.stringify(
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
})

const selectedModelId = computed(() => modelStore.models[0]?.id ?? null)

function stringifyConfig(config: Record<string, string | number>) {
  return JSON.stringify(config, null, 2)
}

function formatDate(value: string) {
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function applyTemplate(item: ModelCatalogItem) {
  form.modelType = item.key
  form.trainConfigText = stringifyConfig(item.default_train_config)
  if (!form.modelName) {
    form.modelName = `${item.name} 业务模型`
  }
}

async function refresh() {
  await Promise.all([modelStore.fetchCatalog(), modelStore.fetchModels(), datasetStore.fetchDatasets()])
}

async function handleCreateModel() {
  if (!form.modelName.trim() || !form.modelType.trim()) {
    ElMessage.warning('请填写模型名称并选择模型类型')
    return
  }

  let trainConfig: Record<string, string | number>
  try {
    trainConfig = JSON.parse(form.trainConfigText) as Record<string, string | number>
  } catch {
    ElMessage.error('训练配置必须是合法 JSON')
    return
  }

  await modelStore.addModel({
    model_name: form.modelName.trim(),
    model_type: form.modelType,
    version_no: form.versionNo.trim(),
    train_config: trainConfig
  })
  ElMessage.success('模型已注册')
}

async function handleTrain() {
  if (!selectedModelId.value || !form.datasetId) {
    ElMessage.warning('请先注册模型并选择数据集')
    return
  }

  let trainConfig: Record<string, string | number>
  try {
    trainConfig = JSON.parse(form.trainConfigText) as Record<string, string | number>
  } catch {
    ElMessage.error('训练配置必须是合法 JSON')
    return
  }

  const result = await modelStore.submitTraining({
    model_id: selectedModelId.value,
    dataset_id: form.datasetId,
    train_config: trainConfig
  })

  ElMessage.success(`训练任务已提交: ${result.task_id}`)
}

onMounted(() => {
  void refresh()
})
</script>
