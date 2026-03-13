import { createRouter, createWebHistory } from 'vue-router'

import AppLayout from '@/layouts/AppLayout.vue'

export const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/pages/LoginPage.vue'),
    meta: { public: true }
  },
  {
    path: '/',
    component: AppLayout,
    children: [
      {
        path: '',
        name: 'dashboard',
        component: () => import('@/pages/MonitoringDashboardPage.vue'),
        meta: { title: '系统仪表盘' }
      },
      {
        path: '/datasets',
        name: 'datasets',
        component: () => import('@/pages/DataManagementPage.vue'),
        meta: { title: '数据上传与管理' }
      },
      {
        path: '/models',
        name: 'models',
        component: () => import('@/pages/ModelConfigPage.vue'),
        meta: { title: '模型配置' }
      },
      {
        path: '/predictions',
        name: 'predictions',
        component: () => import('@/pages/PredictionVisualizationPage.vue'),
        meta: { title: '预测结果可视化' }
      },
      {
        path: '/monitoring',
        redirect: '/'
      },
      {
        path: '/tasks',
        name: 'tasks',
        component: () => import('@/pages/TaskCenterPage.vue'),
        meta: { title: '任务中心' }
      },
      {
        path: '/batch-predict',
        name: 'batch-predict',
        component: () => import('@/pages/BatchPredictionPage.vue'),
        meta: { title: '批量预测' }
      },
      {
        path: '/model-compare',
        name: 'model-compare',
        component: () => import('@/pages/ModelComparePage.vue'),
        meta: { title: '模型对比分析' }
      },
      {
        path: '/pipelines',
        name: 'pipelines',
        component: () => import('@/pages/PipelineManagementPage.vue'),
        meta: { title: '管道管理' }
      }
    ]
  }
]

export const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to) => {
  const isPublic = to.meta.public === true
  const hasToken = Boolean(localStorage.getItem('ts-access-token'))
  if (!isPublic && !hasToken) {
    return { name: 'login' }
  }
  if (to.name === 'login' && hasToken) {
    return { path: '/' }
  }
})
