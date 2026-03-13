<template>
  <el-container class="app-shell">
    <el-aside class="app-sidebar" width="260px">
      <div class="brand-card">
        <p class="brand-card__eyebrow">Time-Series Console</p>
        <h1>时序预测系统</h1>
        <p>数据、模型、预测与监控的一体化控制台。</p>
      </div>

      <el-menu :default-active="activePath" class="nav-menu" router>
        <el-menu-item index="/">
          <el-icon><DataBoard /></el-icon>
          <span>系统仪表盘</span>
        </el-menu-item>
        <el-menu-item index="/datasets">
          <el-icon><UploadFilled /></el-icon>
          <span>数据管理</span>
        </el-menu-item>
        <el-menu-item index="/models">
          <el-icon><Setting /></el-icon>
          <span>模型配置</span>
        </el-menu-item>
        <el-menu-item index="/model-compare">
          <el-icon><Connection /></el-icon>
          <span>模型对比</span>
        </el-menu-item>
        <el-menu-item index="/pipelines">
          <el-icon><FolderOpened /></el-icon>
          <span>管道管理</span>
        </el-menu-item>
        <el-menu-item index="/predictions">
          <el-icon><TrendCharts /></el-icon>
          <span>预测可视化</span>
        </el-menu-item>
        <el-menu-item index="/tasks">
          <el-icon><Operation /></el-icon>
          <span>任务中心</span>
        </el-menu-item>
        <el-menu-item index="/batch-predict">
          <el-icon><DataLine /></el-icon>
          <span>批量预测</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="app-header">
        <div>
          <p class="page-tag">智能分析工作台</p>
          <h2>{{ title }}</h2>
        </div>

        <div class="header-actions">
          <el-tag type="success" effect="dark">Vue 3 + Element Plus + ECharts</el-tag>
          <el-button text :loading="sessionStore.loading" @click="handleRefresh">刷新令牌</el-button>
          <el-button text type="danger" @click="handleLogout">退出登录</el-button>
        </div>
      </el-header>

      <el-main class="app-main">
        <RouterView />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { DataBoard, UploadFilled, Setting, TrendCharts, Operation, DataLine, Connection, FolderOpened } from '@element-plus/icons-vue'

import { useSessionStore } from '@/stores/session'

const route = useRoute()
const router = useRouter()
const sessionStore = useSessionStore()

const activePath = computed(() => route.path)
const title = computed(() => String(route.meta.title ?? '时序预测系统'))

function handleLogout() {
  sessionStore.clearToken()
  void router.push('/login')
}

async function handleRefresh() {
  const token = await sessionStore.ensureToken()
  if (token) {
    ElMessage.success('鉴权令牌已刷新')
  } else {
    ElMessage.info('当前未登录，未获取到刷新令牌')
  }
}

onMounted(() => {
  void sessionStore.ensureToken()
})
</script>
