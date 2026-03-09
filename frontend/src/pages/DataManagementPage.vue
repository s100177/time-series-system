<template>
  <div class="page-grid page-grid--two-columns">
    <SectionCard eyebrow="Ingestion" title="数据上传">
      <el-alert
        title="当前后端使用 JSON 创建数据集。文件上传字段已在界面预留，可后续切换为 multipart 接口。"
        type="info"
        :closable="false"
        show-icon
      />

      <el-form label-position="top" :model="form" class="stack-form" @submit.prevent="handleSubmit">
        <el-form-item label="数据集名称">
          <el-input v-model="form.name" placeholder="例如：华东电网负荷数据" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="描述业务场景和字段来源" />
        </el-form-item>
        <el-form-item label="模拟文件">
          <el-upload drag action="#" :auto-upload="false" :show-file-list="true">
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">拖拽 CSV/Excel 文件到这里，或点击选择</div>
          </el-upload>
        </el-form-item>
        <div class="form-row">
          <el-form-item label="时间列">
            <el-input v-model="form.timeColumn" placeholder="timestamp" />
          </el-form-item>
          <el-form-item label="频率">
            <el-select v-model="form.frequency" placeholder="选择频率">
              <el-option label="15 分钟" value="15min" />
              <el-option label="1 小时" value="1h" />
              <el-option label="1 天" value="1d" />
            </el-select>
          </el-form-item>
        </div>
        <el-form-item label="目标列">
          <el-input v-model="form.targetColumns" placeholder="多个字段用逗号分隔，例如 load,temperature" />
        </el-form-item>
        <el-button type="primary" :loading="datasetStore.loading" @click="handleSubmit">创建数据集</el-button>
      </el-form>
    </SectionCard>

    <SectionCard eyebrow="Inventory" title="数据资产总览">
      <template #extra>
        <el-tag :type="datasetStore.usingMock ? 'warning' : 'success'">
          {{ datasetStore.usingMock ? 'Mock 数据' : 'API 数据' }}
        </el-tag>
      </template>

      <div class="data-summary">
        <div>
          <span class="summary-value">{{ datasetStore.total }}</span>
          <span class="summary-label">数据集总数</span>
        </div>
        <div>
          <span class="summary-value">{{ readyCount }}</span>
          <span class="summary-label">可用数据集</span>
        </div>
      </div>

      <el-table :data="datasetStore.latestDatasets" stripe>
        <el-table-column prop="name" label="名称" min-width="180" />
        <el-table-column prop="frequency" label="频率" width="100" />
        <el-table-column prop="target_columns" label="目标列" min-width="160">
          <template #default="{ row }">
            <el-space wrap>
              <el-tag v-for="item in row.target_columns" :key="item" size="small">{{ item }}</el-tag>
            </el-space>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'ready' ? 'success' : 'info'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" min-width="180">
          <template #default="{ row }">
            {{ formatDate(row.created_at) }}
          </template>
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
import type { DatasetUploadForm } from '@/types/forms'

const datasetStore = useDatasetStore()

const form = reactive<DatasetUploadForm>({
  name: '',
  description: '',
  timeColumn: 'timestamp',
  targetColumns: 'load',
  frequency: '1h'
})

const readyCount = computed(() => {
  return datasetStore.latestDatasets.filter((dataset) => dataset.status === 'ready').length
})

function formatDate(value: string) {
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

async function handleSubmit() {
  if (!form.name.trim() || !form.targetColumns.trim()) {
    ElMessage.warning('请填写数据集名称和目标列')
    return
  }

  await datasetStore.addDataset({
    name: form.name.trim(),
    description: form.description.trim() || undefined,
    time_column: form.timeColumn.trim(),
    target_columns: form.targetColumns.split(',').map((item) => item.trim()).filter(Boolean),
    frequency: form.frequency
  })

  ElMessage.success('数据集已加入管理列表')
  form.name = ''
  form.description = ''
}

onMounted(() => {
  void datasetStore.fetchDatasets()
})
</script>
