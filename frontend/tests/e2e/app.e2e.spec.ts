import { expect, test } from '@playwright/test'

function ok(data: unknown, requestId: string) {
  return {
    code: 0,
    message: 'success',
    data,
    request_id: requestId
  }
}

test('completes current console workflow with canonical v1 APIs', async ({ page }) => {
  await page.route('**/api/v1/auth/login', async (route) => {
    await route.fulfill({
      json: ok(
        {
          access_token: 'playwright-token',
          token_type: 'bearer'
        },
        'req_login'
      )
    })
  })

  await page.route('**/api/v1/metrics/summary', async (route) => {
    await route.fulfill({
      json: ok(
        {
          task_total_today: 12,
          task_success_rate: 0.75,
          task_failed_rate: 0.1,
          queued_tasks: 1,
          running_tasks: 2,
          failed_tasks: 1,
          total_tasks: 20,
          prediction_jobs: 5,
          ready_models: 3,
          ready_datasets: 2,
          active_workers: 1,
          window: '1h'
        },
        'req_metrics'
      )
    })
  })

  await page.route('**/api/v1/datasets**', async (route) => {
    await route.fulfill({
      json: ok(
        {
          items: [
            {
              id: 1,
              dataset_id: 1,
              name: '华东负荷数据',
              description: 'E2E dataset',
              time_column: 'timestamp',
              target_columns: ['load'],
              frequency: '1h',
              status: 'ready',
              current_version_id: 2,
              created_at: '2026-03-10T00:00:00Z',
              updated_at: '2026-03-10T00:00:00Z'
            }
          ],
          page: 1,
          page_size: 20,
          total: 1
        },
        'req_datasets'
      )
    })
  })

  await page.route('**/api/v1/models', async (route) => {
    await route.fulfill({
      json: ok(
        [
          {
            model_type: 'informer',
            name: 'Informer',
            description: 'Long sequence forecaster',
            default_train_config: { epochs: 20, pred_len: 24 }
          }
        ],
        'req_models'
      )
    })
  })

  await page.route('**/api/v1/training-jobs**', async (route, request) => {
    if (request.method() === 'POST') {
      await route.fulfill({
        json: ok(
          {
            training_job_id: 9,
            task_id: 301,
            status: 'queued'
          },
          'req_create_training'
        )
      })
      return
    }

    await route.fulfill({
      json: ok(
        {
          items: [
            {
              id: 9,
              dataset_version_id: 2,
              task_id: 301,
              model_type: 'informer',
              status: 'queued',
              train_config: { epochs: 20 },
              runtime_config: { device: 'cpu' },
              created_at: '2026-03-10T00:00:00Z'
            }
          ],
          page: 1,
          page_size: 20,
          total: 1
        },
        'req_training_jobs'
      )
    })
  })

  await page.route('**/api/v1/model-versions**', async (route) => {
    await route.fulfill({
      json: ok(
        {
          items: [
            {
              id: 8,
              model_type: 'informer',
              version_no: 'v1',
              status: 'ready',
              created_at: '2026-03-10T00:00:00Z'
            }
          ],
          page: 1,
          page_size: 20,
          total: 1
        },
        'req_model_versions'
      )
    })
  })

  await page.route('**/api/v1/predictions/realtime', async (route) => {
    await route.fulfill({
      json: ok(
        {
          model_version_id: 8,
          prediction_points: [
            { timestamp: '2026-03-10T02:00:00Z', value: 229.1 },
            { timestamp: '2026-03-10T03:00:00Z', value: 230.2 }
          ],
          summary_metrics: { count: 2 },
          warnings: []
        },
        'req_realtime'
      )
    })
  })

  await page.route('**/api/v1/tasks**', async (route, request) => {
    if (request.url().includes('/api/v1/tasks/')) {
      await route.fulfill({
        json: ok(
          {
            task_id: 301,
            task_type: 'training',
            business_id: 9,
            status: 'running',
            progress: 25,
            queue_name: 'training',
            retry_count: 0,
            created_at: '2026-03-10T00:00:00Z'
          },
          'req_task_detail'
        )
      })
      return
    }

    await route.fulfill({
      json: ok(
        {
          items: [
            {
              task_id: 301,
              task_type: 'training',
              business_id: 9,
              status: 'running',
              progress: 25,
              created_at: '2026-03-10T00:00:00Z'
            }
          ],
          page: 1,
          page_size: 20,
          total: 1
        },
        'req_tasks'
      )
    })
  })

  await page.goto('/login')
  await expect(page.getByText('时序预测系统')).toBeVisible()

  await page.getByPlaceholder('请输入邮箱').fill('qa@example.com')
  await page.getByPlaceholder('请输入密码').fill('secret')
  await page.getByRole('button', { name: '登录' }).click()

  await expect(page.getByRole('heading', { name: '系统仪表盘' })).toBeVisible()
  await expect(page.getByText('最近任务列表')).toBeVisible()

  await page.getByRole('menuitem', { name: '数据管理' }).click()
  await expect(page.getByText('数据集管理')).toBeVisible()
  await expect(page.getByText('华东负荷数据')).toBeVisible()

  await page.getByRole('menuitem', { name: '模型配置' }).click()
  await expect(page.getByText('训练配置与任务列表')).toBeVisible()
  await page.getByRole('button', { name: '创建训练任务' }).click()
  await expect(page.getByText('训练任务已创建：301')).toBeVisible()

  await page.getByRole('menuitem', { name: '预测可视化' }).click()
  await expect(page.getByText('实时预测')).toBeVisible()
  await page.getByRole('button', { name: '开始预测' }).click()
  await expect(page.getByText('预测完成，共返回 2 个点位')).toBeVisible()

  await page.getByRole('menuitem', { name: '任务中心' }).click()
  await expect(page.getByText('任务中心')).toBeVisible()
  await expect(page.getByText('301')).toBeVisible()
})
