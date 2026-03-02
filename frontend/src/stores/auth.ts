import { defineStore } from 'pinia'
import { ref } from 'vue'
import { login as apiLogin, getMe } from '@/api/auth'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(localStorage.getItem('token'))
  const username = ref<string | null>(null)

  async function login(usernameVal: string, password: string) {
    const { data } = await apiLogin({ username: usernameVal, password })
    token.value = data.access_token
    localStorage.setItem('token', data.access_token)
    username.value = usernameVal
  }

  async function fetchUser() {
    const { data } = await getMe()
    username.value = data.username
  }

  function logout() {
    token.value = null
    username.value = null
    localStorage.removeItem('token')
  }

  const isLoggedIn = () => !!token.value

  return { token, username, login, logout, fetchUser, isLoggedIn }
})
