import { API_BASE_URL } from '../config.js'
import { getAccessToken, getRefreshToken, setAuth } from '../stores/auth.js'
import i18n from '../i18n/index.js'
import { sessionExpiredToLogin } from '../services/sessionLifecycle.js'
import { trackApiResult } from '../utils/tracker.js'

const CLIENT_HEADER = { 'X-Client': 'android' }

let refreshPromise = null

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

function rawRequest({ url, method = 'GET', data, header = {}, auth = true }) {
  const headers = {
    'Content-Type': 'application/json',
    ...CLIENT_HEADER,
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
        resolve(res)
      },
      fail(err) {
        reject({ code: 'NETWORK_ERROR', message: err.errMsg || t('common.networkError') })
      },
    })
  })
}

async function refreshAccessTokenOnce() {
  if (refreshPromise) return refreshPromise
  const refresh = getRefreshToken()
  if (!refresh) {
    return Promise.reject({ code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') })
  }
  refreshPromise = (async () => {
    const res = await rawRequest({
      url: '/auth/refresh/',
      method: 'POST',
      data: { refresh },
      auth: false,
    })
    const payload = res.data
    if (res.statusCode === 401 || !(payload && payload.code === 'OK')) {
      throw payload || { code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') }
    }
    const access = payload.data?.access
    const nextRefresh = payload.data?.refresh
    if (!access) {
      throw { code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') }
    }
    setAuth({ access, refresh: nextRefresh || refresh })
    return access
  })().finally(() => {
    refreshPromise = null
  })
  return refreshPromise
}

function interpretSuccess(res, tFailKey) {
  const payload = res.data
  if (payload && typeof payload === 'object' && 'code' in payload) {
    if (payload.code === 'OK') {
      return payload
    }
    throw payload
  }
  if (res.statusCode >= 200 && res.statusCode < 300) {
    return { code: 'OK', data: payload }
  }
  throw payload || { code: 'REQUEST_FAILED', message: t(tFailKey) }
}

/**
 * 统一请求：解包 { code, message, data }；非 OK 抛出完整 payload。
 * 401 时单次 refresh 重放；仍失败则会话失效并跳登录（保留 pending 深链）。
 */
export function request({
  url,
  method = 'GET',
  data,
  header = {},
  auth = true,
  skipTracking = false,
  skipAuthRefresh = false,
}) {
  const startedAt = Date.now()
  const track = (result) => {
    if (!skipTracking) trackApiResult({ url, method, durationMs: Date.now() - startedAt, ...result })
  }

  const run = async (retried) => {
    const res = await rawRequest({ url, method, data, header, auth })
    track({ statusCode: res.statusCode })
    if (res.statusCode === 401) {
      if (!auth || skipAuthRefresh || retried) {
        await sessionExpiredToLogin()
        throw res.data || { code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') }
      }
      try {
        await refreshAccessTokenOnce()
      } catch (err) {
        await sessionExpiredToLogin()
        throw err
      }
      return run(true)
    }
    return interpretSuccess(res, 'common.requestFailed')
  }

  return run(false).catch((err) => {
    if (err?.code === 'NETWORK_ERROR') track({ networkError: true })
    return Promise.reject(err)
  })
}

/**
 * 文件上传：解包与 request 一致的 { code, message, data }。
 */
export function uploadFile({ url, filePath, name = 'file', formData = {}, auth = true }) {
  const headers = { ...CLIENT_HEADER }
  const startedAt = Date.now()
  const track = (result) => trackApiResult({ url, method: 'POST', durationMs: Date.now() - startedAt, ...result })
  if (auth) {
    const token = getAccessToken()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  }

  const runUpload = () =>
    new Promise((resolve, reject) => {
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
          track({ statusCode: res.statusCode })
          resolve({ statusCode: res.statusCode, data: payload })
        },
        fail(err) {
          track({ networkError: true })
          reject({ code: 'NETWORK_ERROR', message: err.errMsg || t('common.networkError') })
        },
      })
    })

  return (async () => {
    let res = await runUpload()
    if (res.statusCode === 401 && auth) {
      try {
        await refreshAccessTokenOnce()
        if (getAccessToken()) {
          headers.Authorization = `Bearer ${getAccessToken()}`
        }
        res = await runUpload()
      } catch (err) {
        await sessionExpiredToLogin()
        throw err
      }
    }
    if (res.statusCode === 401) {
      await sessionExpiredToLogin()
      throw res.data || { code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') }
    }
    return interpretSuccess(res, 'common.uploadFailed')
  })()
}

/**
 * 带登录头下载文件，返回临时路径。用于固定模板，不接收用户路径。
 */
export function downloadAuthFile(url) {
  const headers = { ...CLIENT_HEADER }
  const token = getAccessToken()
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }
  return new Promise((resolve, reject) => {
    uni.downloadFile({
      url: buildUrl(url),
      header: headers,
      timeout: 60000,
      success(res) {
        if (res.statusCode === 401) {
          sessionExpiredToLogin().finally(() => {
            reject({ code: 'AUTH_UNAUTHORIZED', message: t('common.unauthorized') })
          })
          return
        }
        if (res.statusCode >= 200 && res.statusCode < 300 && res.tempFilePath) {
          resolve(res.tempFilePath)
          return
        }
        reject({
          code: res.statusCode === 403 ? 'AUTH_FORBIDDEN' : 'REQUEST_FAILED',
          message: t('common.downloadFailed'),
        })
      },
      fail(err) {
        reject({ code: 'NETWORK_ERROR', message: err.errMsg || t('common.networkError') })
      },
    })
  })
}

export default { request, uploadFile, downloadAuthFile }
