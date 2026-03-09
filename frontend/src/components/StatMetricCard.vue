<template>
  <article class="metric-card">
    <p class="metric-card__label">{{ metric.label }}</p>
    <strong class="metric-card__value">{{ metric.value }}</strong>
    <div class="metric-card__meta">
      <el-tag :type="metric.trend <= 0 ? 'success' : 'warning'" size="small">
        {{ metric.trend > 0 ? '+' : '' }}{{ metric.trend }}%
      </el-tag>
      <span>{{ metric.description }}</span>
    </div>
  </article>
</template>

<script setup lang="ts">
import type { MonitoringMetric } from '@/types/api'

defineProps<{
  metric: MonitoringMetric
}>()
</script>
