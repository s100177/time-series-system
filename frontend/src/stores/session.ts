import { defineStore } from 'pinia'
import { ref } from 'vue'

import { refresh } from '@/api/auth'

export const useSessionStore = defineStore('session', () => {
  const token = ref<string>(localStorage.getItem('ts-access-token') ?? '')
  const loading = ref(false)

  async function ensureToken() {
    if (token.value) {
      return token.value
    }

    const refreshToken = localStorage.getItem('ts-refresh-token')
    if (!refreshToken) {
      return ''
    }

    loading.value = true
    try {
      const response = await refresh({ refresh_token: refreshToken })
      token.value = response.access_token
      localStorage.setItem('ts-access-token', response.access_token)
      if (response.refresh_token) {
        localStorage.setItem('ts-refresh-token', response.refresh_token)
      }
      return token.value
    } finally {
      loading.value = false
    }
  }

  function setToken(accessToken: string, refreshToken?: string) {
    token.value = accessToken
    localStorage.setItem('ts-access-token', accessToken)
    if (refreshToken) {
      localStorage.setItem('ts-refresh-token', refreshToken)
    }
  }

  function clearToken() {
    token.value = ''
    localStorage.removeItem('ts-access-token')
    localStorage.removeItem('ts-refresh-token')
  }

  return {
    token,
    loading,
    ensureToken,
    setToken,
    clearToken
  }
})
