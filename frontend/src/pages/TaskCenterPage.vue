<template>
  <div class="page-grid">
    <SectionCard eyebrow="Task Center" title="任务中心">
      <el-form inline class="task-filter" @submit.prevent>
        <el-form-item label="任务类型">
          <el-input v-model="filters.taskType" placeholder="如 preprocess/train/predict" clearable />
        </el-form-item>
        <el-form-item label="任务状态">
          <el-select v-model="filters.status" clearable placeholder="全部状态" style="width: 180px">
            <el-option label="created" value="created" />
            <el-option label="queued" value="queued" />
            <el-option label="running" value="running" />
            <el-option label="completed" value="completed" />
            <el-option label="failed" value="failed" />
            <el-option label="cancelled" value="cancelled" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-space>
            <el-button type="primary" @click="loadTasks">查询</el-button>
            <el-button @click="resetFilters">重置</el-button>
          </el-space>
        </el-form-item>
      </el-form>

      <el-table v-loading="loading" :data="tasks" stripe @expand-change="handleExpandChange">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="task-detail-block">
              <el-descriptions :column="2" border>
                <el-descriptions-item label="Task ID">{{ row.task_id }}</el-descriptions-item>
                <el-descriptions-item label="业务 ID">{{ row.business_id ?? '--' }}</el-descriptions-item>
                <el-descriptions-item label="队列">{{ row.queue_name ?? '--' }}</el-descriptions-item>
                <el-descriptions-item label="重试次数">{{ row.retry_count ?? 0 }}</el-descriptions-item>
                <el-descriptions-item label="开始时间">{{ formatDate(row.started_at) }}</el-descriptions-item>
                <el-descriptions-item label="结束时间">{{ formatDate(row.finished_at) }}</el-descriptions-item>
                <el-descriptions-item label="错误码">{{ row.error_code ?? '--' }}</el-descriptions-item>
                <el-descriptions-item label="错误信息">{{ row.error_message ?? '--' }}</el-descriptions-item>
              </el-descriptions>
            </div>
          </template>
        </el-table-column>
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
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-space>
              <el-button
                text
                type="danger"
                :disabled="!canCancel(row.status)"
                @click="handleCancel(row.task_id)"
              >
                取消
              </el-button>
              <el-button text :disabled="!canRetry(row.status)" @click="handleRetry(row.task_id)">重试</el-button>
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
          @change="loadTasks"
        />
      </div>
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import SectionCard from '@/components/SectionCard.vue'
import { cancelTask, getTask, listTasks, retryTask } from '@/api/tasks'
import type { TaskDetail, TaskItem } from '@/types/api'

const loading = ref(false)
const tasks = ref<TaskDetail[]>([])

const page = reactive({
  page: 1,
  pageSize: 20,
  total: 0
})

const filters = reactive({
  taskType: '',
  status: ''
})

function statusTagType(status: string) {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'running') return 'warning'
  if (status === 'queued') return 'info'
  return ''
}

function canCancel(status: string) {
  return ['created', 'queued', 'running'].includes(status)
}

function canRetry(status: string) {
  return ['failed', 'cancelled'].includes(status)
}

function normalizeProgress(progress?: number) {
  if (typeof progress !== 'number' || Number.isNaN(progress)) {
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

function resetFilters() {
  filters.taskType = ''
  filters.status = ''
  page.page = 1
  void loadTasks()
}

async function loadTasks() {
  loading.value = true
  try {
    const response = await listTasks({
      page: page.page,
      page_size: page.pageSize,
      sort_by: 'created_at',
      sort_order: 'desc',
      status: filters.status || undefined,
      keyword: filters.taskType || undefined
    })

    tasks.value = response.items.map((item) => ({ ...item }))
    page.total = response.total
  } finally {
    loading.value = false
  }
}

async function handleExpandChange(row: TaskItem, expandedRows: TaskItem[]) {
  const expanded = expandedRows.some((item) => item.task_id === row.task_id)
  if (!expanded) {
    return
  }

  const index = tasks.value.findIndex((item) => item.task_id === row.task_id)
  if (index < 0) {
    return
  }

  const detail = await getTask(row.task_id)
  tasks.value[index] = detail
}

async function handleCancel(taskId: string) {
  await cancelTask(taskId)
  ElMessage.success('任务取消请求已提交')
  await loadTasks()
}

async function handleRetry(taskId: string) {
  await retryTask(taskId)
  ElMessage.success('任务重试请求已提交')
  await loadTasks()
}

onMounted(() => {
  void loadTasks()
})
</script>
