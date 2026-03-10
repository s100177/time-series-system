<template>
  <div class="page-grid">
    <div class="metric-grid">
      <StatMetricCard v-for="metric in metrics" :key="metric.label" :metric="metric" />
    </div>

    <SectionCard eyebrow="Tasks" title="最近任务列表">
      <template #extra>
        <el-space>
          <el-button text @click="loadDashboard">刷新</el-button>
          <el-button type="primary" plain @click="goToTasks">进入任务中心</el-button>
        </el-space>
      </template>

      <el-table v-loading="loading" :data="recentTasks" stripe>
        <el-table-column prop="task_id" label="Task ID" min-width="220" />
        <el-table-column prop="task_type" label="类型" width="140" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)">{{ row.status }}</el-tag>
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

    <SectionCard eyebrow="Quick Actions" title="快捷入口">
      <el-row :gutter="12">
        <el-col :xs="24" :sm="12" :md="6">
          <el-button class="quick-btn" type="primary" @click="router.push('/datasets')">上传数据</el-button>
        </el-col>
        <el-col :xs="24" :sm="12" :md="6">
          <el-button class="quick-btn" @click="router.push('/models')">创建训练任务</el-button>
        </el-col>
        <el-col :xs="24" :sm="12" :md="6">
          <el-button class="quick-btn" @click="router.push('/predictions')">开始预测</el-button>
        </el-col>
        <el-col :xs="24" :sm="12" :md="6">
          <el-button class="quick-btn" @click="router.push('/tasks')">查看任务中心</el-button>
        </el-col>
      </el-row>
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import SectionCard from '@/components/SectionCard.vue'
import StatMetricCard from '@/components/StatMetricCard.vue'
import { getMetricsSummary } from '@/api/metrics'
import { listDatasets } from '@/api/datasets'
import { listModelVersions } from '@/api/models'
import { listTasks } from '@/api/tasks'
import type { MonitoringMetric, TaskItem } from '@/types/api'

const router = useRouter()

const loading = ref(false)
const tasks = ref<TaskItem[]>([])
const datasetTotal = ref(0)
const modelVersionTotal = ref(0)
const metricsSummary = ref<Record<string, number | string | undefined>>({})

const recentTasks = computed(() => tasks.value.slice(0, 8))

const metrics = computed<MonitoringMetric[]>(() => {
  const successCount = tasks.value.filter((item) => item.status === 'completed').length
  const failedCount = tasks.value.filter((item) => item.status === 'failed').length
  const runningCount = tasks.value.filter((item) => item.status === 'running').length
  const totalCount = tasks.value.length
  const successRate = totalCount > 0 ? ((successCount / totalCount) * 100).toFixed(1) : '0.0'

  return [
    {
      label: '任务总数',
      value: String(totalCount),
      trend: Number(metricsSummary.value.task_total_today ?? 0),
      description: '当前列表任务总量'
    },
    {
      label: '任务成功率',
      value: `${successRate}%`,
      trend: Number(metricsSummary.value.task_success_rate ?? 0),
      description: `完成 ${successCount} / 失败 ${failedCount}`
    },
    {
      label: '模型版本数',
      value: String(modelVersionTotal.value),
      trend: 0,
      description: '已注册模型版本总量'
    },
    {
      label: '数据集数量',
      value: String(datasetTotal.value),
      trend: runningCount,
      description: `运行中任务 ${runningCount}`
    }
  ]
})

function normalizeProgress(progress?: number) {
  if (!progress || Number.isNaN(progress)) {
    return 0
  }
  return Math.max(0, Math.min(100, Math.round(progress)))
}

function statusTagType(status: string) {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'running') return 'warning'
  if (status === 'queued') return 'info'
  return ''
}

function formatDate(value?: string) {
  if (!value) {
    return '--'
  }
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function goToTasks() {
  void router.push('/tasks')
}

async function loadDashboard() {
  loading.value = true
  try {
    const [taskResp, modelResp, datasetResp, summaryResp] = await Promise.all([
      listTasks({ page: 1, page_size: 20, sort_by: 'created_at', sort_order: 'desc' }),
      listModelVersions({ page: 1, page_size: 1 }),
      listDatasets({ page: 1, page_size: 1 }),
      getMetricsSummary().catch(() => ({}))
    ])

    tasks.value = taskResp.items
    modelVersionTotal.value = modelResp.total
    datasetTotal.value = datasetResp.total
    metricsSummary.value = summaryResp
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadDashboard()
})
</script>
