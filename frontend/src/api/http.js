import axios from 'axios'
import { useAuthStore } from '@/stores/auth'
import router from '@/router'

export const DEFAULT_TIMEOUT = 30000
/** Large file uploads (stage attachments, rich media, inventory images). */
export const UPLOAD_TIMEOUT = 600000

const http = axios.create({
  baseURL: '/api',
  timeout: DEFAULT_TIMEOUT,
})

http.interceptors.request.use((config) => {
  const auth = useAuthStore()
  if (auth.accessToken) {
    config.headers.Authorization = `Bearer ${auth.accessToken}`
  }
  return config
})

http.interceptors.response.use(
  (response) => {
    const payload = response.data
    if (payload && typeof payload === 'object' && 'code' in payload) {
      if (payload.code === 'OK') {
        return payload
      }
      return Promise.reject(payload)
    }
    return payload
  },
  async (error) => {
    if (error.response?.status === 401) {
      const auth = useAuthStore()
      auth.logout()
      if (router.currentRoute.value.path !== '/login') {
        router.push({ name: 'login' })
      }
    }
    const payload = error.response?.data
    return Promise.reject(payload || error)
  },
)

export default http
