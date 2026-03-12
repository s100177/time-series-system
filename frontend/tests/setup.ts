import * as matchers from '@testing-library/jest-dom/matchers'
import { config } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { beforeEach, expect, vi } from 'vitest'

Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => undefined,
    removeListener: () => undefined,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    dispatchEvent: () => false
  })
})

config.global.plugins = [ElementPlus]
expect.extend(matchers)

beforeEach(() => {
  localStorage.clear()
})

vi.mock('element-plus', async () => {
  const actual = await vi.importActual<typeof import('element-plus')>('element-plus')
  return {
    ...actual,
    ElMessage: {
      success: vi.fn(),
      warning: vi.fn(),
      error: vi.fn()
    }
  }
})
