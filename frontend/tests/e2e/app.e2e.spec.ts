import { expect, test } from '@playwright/test'

test('completes the main user workflow', async ({ page }) => {
  let datasets = [
    {
      id: 1,
      name: '示例数据集',
      description: '默认数据',
      time_column: 'timestamp',
      target_columns: ['load'],
      frequency: '1h',
      status: 'ready',
      created_at: '2026-03-10T00:00:00Z'
    }
  ]

  let models = [
    {
      id: 11,
      model_name: '现有模型',
      model_type: 'informer',
      version_no: 'v1.0.0',
      status: 'registered',
      train_config: { epochs: 5 },
      created_at: '2026-03-10T00:00:00Z'
    }
  ]

  await page.route('**/api/v1/auth/token', async (route) => {
    await route.fulfill({
      json: {
        code: 0,
        message: 'success',
        data: {
          access_token: 'playwright-token',
          token_type: 'bearer'
        },
        request_id: 'req_auth'
      }
    })
  })

  await page.route('**/api/v1/datasets**', async (route, request) => {
    if (request.method() === 'POST') {
      const payload = request.postDataJSON()
      datasets = [
        {
          id: 2,
          description: payload.description ?? null,
          status: 'uploaded',
          created_at: '2026-03-10T00:05:00Z',
          ...payload
        },
        ...datasets
      ]
      await route.fulfill({
        json: {
          code: 0,
          message: 'success',
          data: datasets[0],
          request_id: 'req_dataset_create'
        }
      })
      return
    }

    await route.fulfill({
      json: {
        code: 0,
        message: 'success',
        data: {
          items: datasets,
          page: 1,
          page_size: 20,
          total: datasets.length
        },
        request_id: 'req_dataset_list'
      }
    })
  })

  await page.route('**/api/v1/models/catalog', async (route) => {
    await route.fulfill({
      json: {
        code: 0,
        message: 'success',
        data: [
          {
            key: 'informer',
            name: 'Informer',
            description: 'Long-sequence time-series forecasting baseline.',
            default_train_config: { epochs: 20, pred_len: 24 }
          },
          {
            key: 'autoformer',
            name: 'Autoformer',
            description: 'Decomposition-based forecasting model.',
            default_train_config: { epochs: 20, pred_len: 24 }
          }
        ],
        request_id: 'req_catalog'
      }
    })
  })

  await page.route('**/api/v1/models', async (route, request) => {
    if (request.method() === 'POST') {
      const payload = request.postDataJSON()
      models = [
        {
          id: 12,
          status: 'registered',
          created_at: '2026-03-10T00:10:00Z',
          ...payload
        },
        ...models
      ]
      await route.fulfill({
        json: {
          code: 0,
          message: 'success',
          data: models[0],
          request_id: 'req_model_create'
        }
      })
      return
    }

    await route.fulfill({
      json: {
        code: 0,
        message: 'success',
        data: models,
        request_id: 'req_model_list'
      }
    })
  })

  await page.route('**/api/v1/train', async (route) => {
    await route.fulfill({
      json: {
        code: 0,
        message: 'success',
        data: {
          task_id: 'train_9001',
          status: 'queued',
          model_id: 12,
          dataset_id: 2
        },
        request_id: 'req_train'
      }
    })
  })

  await page.route('**/api/v1/predict', async (route) => {
    await route.fulfill({
      json: {
        code: 0,
        message: 'success',
        data: {
          task_id: 'predict_9002',
          status: 'queued',
          model_id: 12
        },
        request_id: 'req_predict'
      }
    })
  })

  await page.goto('/')
  await expect(page.getByText('时序预测系统')).toBeVisible()

  await page.getByPlaceholder('例如：华东电网负荷数据').fill('Playwright 数据集')
  await page.getByPlaceholder('描述业务场景和字段来源').fill('用于完整用户流程测试')
  await page.getByRole('button', { name: '创建数据集' }).click()
  await expect(page.getByText('Playwright 数据集')).toBeVisible()

  await page.getByText('模型配置').click()
  await page.getByPlaceholder('例如：华东负荷日内预测').fill('Playwright 模型')
  await page.getByPlaceholder('v1.0.0').fill('v2.0.0')
  await page.getByText('Informer').first().click()
  await page.getByPlaceholder('选择数据集').click()
  await page.getByText('Playwright 数据集').last().click()
  await page.getByRole('button', { name: '注册模型' }).click()
  await expect(page.getByText('Playwright 模型')).toBeVisible()

  await page.getByRole('button', { name: '创建训练任务' }).click()
  await expect(page.getByText(/训练任务已提交/)).toBeVisible()

  await page.getByText('预测可视化').click()
  await page.getByPlaceholder('选择模型').click()
  await page.getByText('Playwright 模型 (v2.0.0)').click()
  await page.getByRole('button', { name: '提交预测' }).click()
  await expect(page.getByText(/最近任务：predict_9002/)).toBeVisible()

  await page.getByText('实时监控').click()
  await expect(page.getByText('任务执行状态')).toBeVisible()
})
