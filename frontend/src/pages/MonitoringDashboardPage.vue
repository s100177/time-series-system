<template>
  <div class="page-grid">
    <div class="metric-grid">
      <StatMetricCard v-for="metric in monitoringStore.metrics" :key="metric.label" :metric="metric" />
    </div>

    <SectionCard eyebrow="Telemetry" title="实时推理监控">
      <template #extra>
        <el-button text @click="monitoringStore.refreshDashboard">刷新指标</el-button>
      </template>
      <MonitoringChart :source="monitoringStore.series" />
    </SectionCard>

    <SectionCard eyebrow="Tasks" title="任务执行状态">
      <el-table :data="monitoringStore.tasks" stripe>
        <el-table-column prop="name" label="任务名称" min-width="220" />
        <el-table-column prop="task_id" label="Task ID" min-width="160" />
        <el-table-column prop="status" label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="statusTypeMap[row.status]">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="progress" label="进度" min-width="180">
          <template #default="{ row }">
            <el-progress :percentage="row.progress" :status="row.status === 'failed' ? 'exception' : undefined" />
          </template>
        </el-table-column>
        <el-table-column prop="updated_at" label="更新时间" min-width="180">
          <template #default="{ row }">{{ formatDate(row.updated_at) }}</template>
        </el-table-column>
      </el-table>
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import SectionCard from '@/components/SectionCard.vue'
import MonitoringChart from '@/components/MonitoringChart.vue'
import StatMetricCard from '@/components/StatMetricCard.vue'
import { useMonitoringStore } from '@/stores/monitoring'

const monitoringStore = useMonitoringStore()

const statusTypeMap = {
  queued: 'info',
  running: 'warning',
  success: 'success',
  failed: 'danger'
} as const

function formatDate(value: string) {
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}
</script>
