import { API_BASE_URL } from '../config.js'
import { clearAuth, getAccessToken } from '../stores/auth.js'
import i18n from '../i18n/index.js'

function t(key) {
  return i18n.global.t(key)
}

function buildUrl(path) {
  const base = API_BASE_URL.replace(/\/$/, '')
  const p = path.startsWith('/') ? path : `/${path}`
  return `${base}/api${p}`
}

/** 去掉 null/undefined，避免微信端序列化为字面量 "undefined"。 */
function omitNil(data) {
  if (data == null || typeof data !== 'object' || Array.isArray(data)) {
    return data
  }
  const cleaned = {}
  Object.keys(data).forEach((key) => {
    const value = data[key]
    if (value !== null && value !== undefined) {
      cleaned[key] = value
    }
  })
  return cleaned
}

/**
 * 统一请求：解包 { code, message, data }；非 OK 抛出完整 payload。
 */
export function request({ url, method = 'GET', data, header = {}, auth = true }) {
  const headers = {
    'Content-Type': 'application/json',
    ...header,
  }
  if (auth) {
    const token = getAccessToken()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  }

  const payloadData = omitNil(data)

  return new Promise((resolve, reject) => {
    uni.request({
      url: buildUrl(url),
      method,
      data: payloadData,
      header: headers,
      timeout: 30000,
      success(res) {
        const payload = res.data
        if (res.statusCode === 401) {
          clearAuth()
          uni.reLaunch({ url: '/pages/login/index' })
          reject(payload || { code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') })
          return
        }
        if (payload && typeof payload === 'object' && 'code' in payload) {
          if (payload.code === 'OK') {
            resolve(payload)
            return
          }
          reject(payload)
          return
        }
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve({ code: 'OK', data: payload })
          return
        }
        reject(payload || { code: 'REQUEST_FAILED', message: t('common.requestFailed') })
      },
      fail(err) {
        reject({ code: 'NETWORK_ERROR', message: err.errMsg || t('common.networkError') })
      },
    })
  })
}

/**
 * 文件上传：解包与 request 一致的 { code, message, data }。
 */
export function uploadFile({ url, filePath, name = 'file', formData = {}, auth = true }) {
  const headers = {}
  if (auth) {
    const token = getAccessToken()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  }

  return new Promise((resolve, reject) => {
    uni.uploadFile({
      url: buildUrl(url),
      filePath,
      name,
      formData,
      header: headers,
      timeout: 120000,
      success(res) {
        let payload = res.data
        if (typeof payload === 'string') {
          try {
            payload = JSON.parse(payload)
          } catch {
            payload = { code: 'REQUEST_FAILED', message: t('common.parseFailed') }
          }
        }
        if (res.statusCode === 401) {
          clearAuth()
          uni.reLaunch({ url: '/pages/login/index' })
          reject(payload || { code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') })
          return
        }
        if (payload && typeof payload === 'object' && 'code' in payload) {
          if (payload.code === 'OK') {
            resolve(payload)
            return
          }
          reject(payload)
          return
        }
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve({ code: 'OK', data: payload })
          return
        }
        reject(payload || { code: 'REQUEST_FAILED', message: t('common.uploadFailed') })
      },
      fail(err) {
        reject({ code: 'NETWORK_ERROR', message: err.errMsg || t('common.networkError') })
      },
    })
  })
}

export default { request, uploadFile }
