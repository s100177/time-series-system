import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import SectionCard from '@/components/SectionCard.vue'

describe('SectionCard', () => {
  it('renders title, eyebrow and slot content', () => {
    const wrapper = mount(SectionCard, {
      props: {
        title: '预测结果时序图',
        eyebrow: 'Visualization'
      },
      slots: {
        default: '<p>chart content</p>'
      }
    })

    expect(wrapper.text()).toContain('预测结果时序图')
    expect(wrapper.text()).toContain('Visualization')
    expect(wrapper.text()).toContain('chart content')
  })
})
