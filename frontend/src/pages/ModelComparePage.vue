<template>
  <div class="page-grid">
    <SectionCard eyebrow="Model Comparison" title="模型对比分析">
      <template #extra>
        <el-button text @click="resetForm">重置</el-button>
      </template>

      <el-form :model="compareForm" label-width="140px" class="compare-form">
        <el-form-item label="选择模型版本">
          <el-select
            v-model="compareForm.model_version_ids"
            multiple
            filterable
            placeholder="请选择要对比的模型版本 (至少 2 个)"
            style="width: 100%"
            :min-collapsed-tags="2"
          >
            <el-option
              v-for="item in modelVersions"
              :key="item.id"
              :label="`${item.model_name} (v${item.version_no}) - ${item.model_type}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="评估指标">
          <el-select
            v-model="compareForm.metric_names"
            multiple
            filterable
            clearable
            placeholder="选择指标 (留空使用全部)"
            style="width: 100%"
          >
            <el-option label="MSE" value="mse" />
            <el-option label="MAE" value="mae" />
            <el-option label="MAPE" value="mape" />
            <el-option label="RMSE" value="rmse" />
          </el-select>
        </el-form-item>

        <el-form-item label="数据划分">
          <el-radio-group v-model="compareForm.split_type">
            <el-radio value="test">测试集</el-radio>
            <el-radio value="val">验证集</el-radio>
            <el-radio value="train">训练集</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="comparing" @click="runComparison">开始对比</el-button>
        </el-form-item>
      </el-form>
    </SectionCard>

    <SectionCard v-if="comparisonResult" eyebrow="Results" title="对比结果">
      <template #extra>
        <el-tag type="success">最佳模型：{{ comparisonResult.best_model.model_name }}</el-tag>
      </template>

      <el-descriptions :column="3" border class="comparison-summary">
        <el-descriptions-item label="参与模型数">{{ comparisonResult.comparison_summary.model_count }}</el-descriptions-item>
        <el-descriptions-item label="指标数量">{{ comparisonResult.comparison_summary.metric_count }}</el-descriptions-item>
        <el-descriptions-item label="数据划分">{{ comparisonResult.comparison_summary.split_type }}</el-descriptions-item>
        <el-descriptions-item label="主要指标">{{ comparisonResult.comparison_summary.primary_metric }}</el-descriptions-item>
        <el-descriptions-item label="最佳模型">
          {{ comparisonResult.best_model.model_name }}
          <el-tag size="small" type="success">{{ comparisonResult.best_model.primary_value.toFixed(4) }}</el-tag>
        </el-descriptions-item>
      </el-descriptions>

      <el-divider />

      <el-table :data="comparisonResult.models" stripe style="width: 100%">
        <el-table-column prop="rank" label="排名" width="80" sortable>
          <template #default="{ row }">
            <el-tag v-if="row.rank === 1" type="success" size="large">🏆 {{ row.rank }}</el-tag>
            <el-tag v-else type="info">{{ row.rank }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="model_name" label="模型名称" min-width="180" />
        <el-table-column prop="model_type" label="类型" width="140" />
        <el-table-column prop="version_no" label="版本" width="100" />
        <el-table-column label="MSE" width="120" sortable>
          <template #default="{ row }">
            <span :class="{ 'highlight-best': row.rank === 1 }">
              {{ formatMetric(row.metrics.mse) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="MAE" width="120" sortable>
          <template #default="{ row }">
            <span :class="{ 'highlight-best': row.rank === 1 }">
              {{ formatMetric(row.metrics.mae) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="MAPE" width="120" sortable>
          <template #default="{ row }">
            <span :class="{ 'highlight-best': row.rank === 1 }">
              {{ formatMetric(row.metrics.mape) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="RMSE" width="120" sortable>
          <template #default="{ row }">
            <span :class="{ 'highlight-best': row.rank === 1 }">
              {{ formatMetric(row.metrics.rmse) }}
            </span>
          </template>
        </el-table-column>
      </el-table>
    </SectionCard>

    <SectionCard v-if="comparisonResult" eyebrow="Visualization" title="指标对比图">
      <ComparisonChart :models="comparisonResult.models" :primary-metric="comparisonResult.comparison_summary.primary_metric" />
    </SectionCard>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { compareModelVersions, listModelVersions } from '@/api/models'
import type { ModelVersionCompareResponse, ModelVersionItem } from '@/types/api'

import ComparisonChart from '@/components/ComparisonChart.vue'

interface CompareForm {
  model_version_ids: number[]
  metric_names: string[]
  split_type: 'train' | 'val' | 'test'
}

const modelVersions = ref<ModelVersionItem[]>([])
const comparing = ref(false)
const comparisonResult = ref<ModelVersionCompareResponse | null>(null)

const compareForm = reactive<CompareForm>({
  model_version_ids: [],
  metric_names: [],
  split_type: 'test'
})

onMounted(async () => {
  await loadModelVersions()
})

async function loadModelVersions() {
  try {
    const data = await listModelVersions({ page_size: 100 })
    modelVersions.value = data.items
  } catch (error) {
    ElMessage.error('加载模型版本失败')
    console.error(error)
  }
}

async function runComparison() {
  if (compareForm.model_version_ids.length < 2) {
    ElMessage.warning('请至少选择 2 个模型版本进行对比')
    return
  }

  comparing.value = true
  try {
    const payload = {
      model_version_ids: compareForm.model_version_ids,
      metric_names: compareForm.metric_names.length > 0 ? compareForm.metric_names : undefined,
      split_type: compareForm.split_type
    }
    comparisonResult.value = await compareModelVersions(payload)
    ElMessage.success('对比完成')
  } catch (error) {
    ElMessage.error('对比失败，请重试')
    console.error(error)
  } finally {
    comparing.value = false
  }
}

function resetForm() {
  compareForm.model_version_ids = []
  compareForm.metric_names = []
  compareForm.split_type = 'test'
  comparisonResult.value = null
}

function formatMetric(value: number | null | undefined): string {
  if (value === null || value === undefined) return '--'
  return value.toFixed(6)
}
</script>

<style scoped lang="scss">
.compare-form {
  max-width: 800px;
}

.comparison-summary {
  margin-bottom: 16px;
}

.highlight-best {
  font-weight: bold;
  color: var(--el-color-success);
}

.pager-wrap {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}
</style>
