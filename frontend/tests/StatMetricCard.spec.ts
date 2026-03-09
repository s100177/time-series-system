import { mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { describe, expect, it } from 'vitest'

import StatMetricCard from '@/components/StatMetricCard.vue'

describe('StatMetricCard', () => {
  it('renders metric value and trend', () => {
    const wrapper = mount(StatMetricCard, {
      props: {
        metric: {
          label: '平均延迟',
          value: '86 ms',
          trend: -12.6,
          description: 'P95 推理延迟'
        }
      },
      global: {
        plugins: [ElementPlus]
      }
    })

    expect(wrapper.text()).toContain('平均延迟')
    expect(wrapper.text()).toContain('86 ms')
    expect(wrapper.text()).toContain('-12.6%')
  })
})
