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

/** 请求文件时，错误内容也会以 Blob 返回 */
async function readErrorPayload(data) {
  if (!(data instanceof Blob) || !data.type.includes('json')) return data
  try {
    return JSON.parse(await data.text())
  } catch {
    return data
  }
}

function filenameOf(headers) {
  const value = headers['content-disposition'] || ''
  const encoded = value.match(/filename\*=utf-8''([^;]+)/i)
  if (encoded) return decodeURIComponent(encoded[1])
  return value.match(/filename="([^"]+)"/i)?.[1] || ''
}

function responseCode(error) {
  const data = error.response?.data
  return isApiPayload(data) ? data.code : ''
}

function authFailureText(error) {
  const data = error.response?.data
  if (!isApiPayload(data)) return ''
  const detail = data.errors?.detail
  const parts = [data.message, detail]
  if (Array.isArray(detail)) parts.push(...detail)
  return parts.filter(Boolean).join(' ')
}

/** JWT / 会话令牌无效（常被 DRF 打成 403 AUTH_FORBIDDEN），与业务无权限区分。 */
function isInvalidSessionToken(error) {
  const code = responseCode(error)
  if (code !== 'AUTH_FORBIDDEN' && error.response?.status !== 403) return false
  const text = authFailureText(error)
  if (!text) return false
  return /令牌|token_not_valid|token is invalid|not valid for any token|token type/i.test(text)
}

/** Access 过期 / 未认证 / 坏令牌：可尝试 refresh。普通业务 AUTH_FORBIDDEN 不在此列。 */
function isAuthFailure(error) {
  const status = error.response?.status
  const code = responseCode(error)
  if (status === 401) return true
  if (code === 'AUTH_UNAUTHORIZED') return true
  if (isInvalidSessionToken(error)) return true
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

function authHandledPayload() {
  return {
    code: 'AUTH_UNAUTHORIZED',
    message: i18n.global.t('errors.AUTH_UNAUTHORIZED'),
    _authHandled: true,
  }
}

/** 会话已由拦截器处理（续期失败并下线），页面 catch 勿再弹业务错误。 */
export function isAuthHandledError(err) {
  return Boolean(err && typeof err === 'object' && err._authHandled)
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
    if (response.config.withFilename) {
      return { blob: payload, filename: filenameOf(response.headers) }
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
        return Promise.reject(authHandledPayload())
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
        return Promise.reject(authHandledPayload())
      }
    }

    if (isAuthFailure(error) && !isAuthEndpoint(config) && config?._retryAfterRefresh) {
      await forceLogoutToLogin()
      return Promise.reject(authHandledPayload())
    }

    // refresh 接口本身失败：清会话，勿把 JWT 原文抛给页面
    if (isAuthFailure(error) && isAuthEndpoint(config) && (config?.url || '').includes('/auth/refresh/')) {
      await forceLogoutToLogin()
      return Promise.reject(authHandledPayload())
    }

    const payload = await readErrorPayload(error.response?.data)
    if (isApiPayload(payload)) return Promise.reject(withLocalizedMessage(payload))
    if (!error.response) return Promise.reject(networkErrorPayload())
    return Promise.reject(payload || error)
  },
)

export default http
