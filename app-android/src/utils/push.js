import { pushDeviceRegisterApi, pushDeviceUnregisterApi } from '../api/index.js'
import { handleNotificationClickPayload } from '../services/notificationNavigation.js'

const CLIENT_ID_KEY = 'erp_push_client_id'
const PUSH_READY_KEY = 'erp_push_ready'

export function getStoredPushClientId() {
  return uni.getStorageSync(CLIENT_ID_KEY) || ''
}

export function isPushRegistered() {
  return uni.getStorageSync(PUSH_READY_KEY) === '1' && Boolean(getStoredPushClientId())
}

function storeClientId(clientId) {
  if (clientId) {
    uni.setStorageSync(CLIENT_ID_KEY, clientId)
  }
}

function markPushReady(ready) {
  uni.setStorageSync(PUSH_READY_KEY, ready ? '1' : '0')
}

function readAppVersion() {
  try {
    const info = uni.getSystemInfoSync() || {}
    return String(info.appWgtVersion || info.appVersion || '1.0.0')
  } catch {
    return '1.0.0'
  }
}

function fetchPushClientId() {
  return new Promise((resolve, reject) => {
    if (typeof uni.getPushClientId !== 'function') {
      reject(new Error('PUSH_API_UNAVAILABLE'))
      return
    }
    uni.getPushClientId({
      success(res) {
        const clientId = res?.cid || res?.clientid || res?.clientId || ''
        if (!clientId) {
          reject(new Error('PUSH_CLIENT_ID_EMPTY'))
          return
        }
        resolve(clientId)
      },
      fail(err) {
        reject(err || new Error('PUSH_CLIENT_ID_FAIL'))
      },
    })
  })
}

function extractClickPayload(res) {
  const data = res?.data || res?.payload || res
  if (!data) return null
  if (typeof data === 'string') {
    try {
      return JSON.parse(data)
    } catch {
      return null
    }
  }
  const nested = data.payload || data.data
  if (typeof nested === 'string') {
    try {
      return { ...data, ...JSON.parse(nested) }
    } catch {
      return data
    }
  }
  if (nested && typeof nested === 'object') {
    return { ...data, ...nested }
  }
  return data
}

/** 登录后注册设备；失败不阻断登录流。 */
export async function registerPushDevice() {
  const clientId = await fetchPushClientId()
  storeClientId(clientId)
  await pushDeviceRegisterApi({
    client_id: clientId,
    platform: 'android',
    app_version: readAppVersion(),
  })
  markPushReady(true)
  return clientId
}

/** 登出前注销；无 clientId 则跳过。 */
export async function unregisterPushDevice() {
  const clientId = getStoredPushClientId()
  if (!clientId) {
    markPushReady(false)
    return
  }
  try {
    await pushDeviceUnregisterApi(clientId)
  } finally {
    uni.removeStorageSync(CLIENT_ID_KEY)
    markPushReady(false)
  }
}

/**
 * 冷启动：尝试读取启动参数中的推送 payload。
 */
export function consumeColdStartPushPayload() {
  try {
    // #ifdef APP-PLUS
    if (typeof plus !== 'undefined' && plus.push && typeof plus.push.getClientInfoAsync === 'function') {
      /* 部分基座用启动 args；优先 launch 缓存 */
    }
    const launch = typeof plus !== 'undefined' && plus.runtime ? plus.runtime.arguments : ''
    if (launch) {
      handleNotificationClickPayload(launch)
    }
    // #endif
  } catch (_) {
    /* ignore */
  }
}

/** App 启动时监听推送点击（不直接 navigate，交给 navigation 服务）。 */
export function installPushClickHandler() {
  if (typeof uni.onPushMessage !== 'function') return
  uni.onPushMessage((res) => {
    const type = res?.type || res?.messageType
    if (type && type !== 'click' && type !== 'receive') return
    if (type === 'receive') return
    handleNotificationClickPayload(extractClickPayload(res))
  })
  consumeColdStartPushPayload()
}
