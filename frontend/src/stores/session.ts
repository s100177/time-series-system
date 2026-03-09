import { defineStore } from 'pinia'
import { ref } from 'vue'

import { fetchAccessToken } from '@/api/auth'

export const useSessionStore = defineStore('session', () => {
  const token = ref<string>(localStorage.getItem('ts-token') ?? '')
  const loading = ref(false)

  async function ensureToken() {
    if (token.value) {
      return token.value
    }

    loading.value = true
    try {
      const response = await fetchAccessToken()
      token.value = response.access_token
      localStorage.setItem('ts-token', response.access_token)
      return token.value
    } finally {
      loading.value = false
    }
  }

  function clearToken() {
    token.value = ''
    localStorage.removeItem('ts-token')
  }

  return {
    token,
    loading,
    ensureToken,
    clearToken
  }
})
