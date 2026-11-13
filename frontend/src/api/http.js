import axios from 'axios'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import router from '@/router'
import i18n from '@/i18n'
import { trackApiResult } from '@/utils/tracker'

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
  config.headers['X-Client'] = 'web'
  config.trackStartedAt = Date.now()
  return config
})

function isApiPayload(payload) {
  return Boolean(payload) && typeof payload === 'object' && !Array.isArray(payload) && typeof payload.code === 'string'
}

/** 韩文界面用错误码译文；中文界面保留后端原文。无响应体时两种语言都用网络错误文案。 */
function localizedMessage(payload) {
  const locale = i18n.global.locale.value
  if (locale === 'zh-CN') return payload.message
  const key = `errors.${payload.code}`
  if (!i18n.global.te(key, locale)) return i18n.global.t('common.error')
  const remaining = payload.errors?.remaining
  const params = remaining == null || remaining === '' ? {} : { remaining }
  return i18n.global.t(key, params)
}

function withLocalizedMessage(payload) {
  if (!isApiPayload(payload) || payload.code === 'OK') return payload
  return { ...payload, message: localizedMessage(payload) }
}

function networkErrorPayload() {
  return {
    code: 'NETWORK_ERROR',
    message: i18n.global.t('common.networkError'),
  }
}

function responseCode(error) {
  const data = error.response?.data
  return isApiPayload(data) ? data.code : ''
}

/** Access 过期 / 未认证：可尝试 refresh。业务权限不足的 AUTH_FORBIDDEN 不在此列。 */
function isAuthFailure(error) {
  const status = error.response?.status
  const code = responseCode(error)
  if (status === 401) return true
  if (code === 'AUTH_UNAUTHORIZED') return true
  return false
}

function isAuthEndpoint(config) {
  const url = config?.url || ''
  return (
    url.includes('/auth/login/')
    || url.includes('/auth/refresh/')
    || url.includes('/auth/wechat/login/')
  )
}

function shouldAttemptRefresh(config) {
  if (!config || config._skipAuthRefresh || config._retryAfterRefresh) return false
  if (isAuthEndpoint(config)) return false
  return true
}

let refreshingPromise = null
let forceLogoutInProgress = false

async function forceLogoutToLogin() {
  if (forceLogoutInProgress) return
  forceLogoutInProgress = true
  try {
    const auth = useAuthStore()
    const hadSession = Boolean(auth.accessToken || auth.refreshToken)
    auth.logout()
    if (router.currentRoute.value.name !== 'login') {
      if (hadSession) {
        ElMessage.warning(i18n.global.t('errors.AUTH_UNAUTHORIZED'))
      }
      router.push({
        name: 'login',
        query: { redirect: router.currentRoute.value.fullPath },
      })
    }
  } finally {
    window.setTimeout(() => {
      forceLogoutInProgress = false
    }, 800)
  }
}

http.interceptors.response.use(
  (response) => {
    trackApiResult(response.config, response.status)
    const payload = response.data
    if (isApiPayload(payload)) {
      if (payload.code === 'OK') return payload
      return Promise.reject(withLocalizedMessage(payload))
    }
    return payload
  },
  async (error) => {
    if (!axios.isCancel(error)) {
      trackApiResult(error.config, error.response?.status || 0)
    }
    if (axios.isCancel(error)) return Promise.reject(error)

    const config = error.config
    if (isAuthFailure(error) && shouldAttemptRefresh(config)) {
      const auth = useAuthStore()
      if (!auth.refreshToken) {
        await forceLogoutToLogin()
        const payload = error.response?.data
        if (isApiPayload(payload)) return Promise.reject(withLocalizedMessage(payload))
        return Promise.reject(payload || error)
      }
      try {
        if (!refreshingPromise) {
          refreshingPromise = auth.refreshSession().finally(() => {
            refreshingPromise = null
          })
        }
        await refreshingPromise
        config._retryAfterRefresh = true
        config.headers = config.headers || {}
        config.headers.Authorization = `Bearer ${auth.accessToken}`
        return http.request(config)
      } catch {
        await forceLogoutToLogin()
        const payload = error.response?.data
        if (isApiPayload(payload)) return Promise.reject(withLocalizedMessage(payload))
        return Promise.reject(payload || error)
      }
    }

    if (isAuthFailure(error) && !isAuthEndpoint(config) && config?._retryAfterRefresh) {
      await forceLogoutToLogin()
    }

    const payload = error.response?.data
    if (isApiPayload(payload)) return Promise.reject(withLocalizedMessage(payload))
    if (!error.response) return Promise.reject(networkErrorPayload())
    return Promise.reject(payload || error)
  },
)

export default http
