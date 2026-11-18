import { clearAuth, isLoggedIn } from '../stores/auth.js'
import { stopArrivalUnreadPolling } from '../utils/arrivalUnread.js'
import { syncNotifyTabBadge } from '../utils/tabBar.js'
import { clearPendingNotificationTarget } from './notificationNavigation.js'

/** 动态引入，避免 http ↔ push ↔ api 循环依赖 */
async function pushApi() {
  return import('../utils/push.js')
}

const CACHE_PREFIXES = [
  'cache:orders:',
  'cache:schedule:',
  'cache:inventory:',
  'arrival:',
  'orders:list',
]

let registerPromise = null
let logoutPromise = null

export function clearBusinessCaches() {
  try {
    const info = uni.getStorageInfoSync?.()
    const keys = info?.keys || []
    keys.forEach((key) => {
      if (CACHE_PREFIXES.some((p) => String(key).startsWith(p))) {
        try {
          uni.removeStorageSync(key)
        } catch (_) {
          /* ignore */
        }
      }
    })
  } catch (_) {
    // 兜底：已知键
    ;['cache:orders:page1', 'erp_orders_list_dirty', 'arrival:view'].forEach((key) => {
      try {
        uni.removeStorageSync(key)
      } catch (_) {
        /* ignore */
      }
    })
  }
}

/** 注册推送 single-flight，避免并发重复登记。 */
export function registerPushSingleFlight() {
  if (!isLoggedIn()) {
    return Promise.resolve(null)
  }
  if (registerPromise) return registerPromise
  registerPromise = pushApi()
    .then(({ registerPushDevice }) => registerPushDevice())
    .finally(() => {
      registerPromise = null
    })
  return registerPromise
}

/**
 * 统一退出：解绑设备 → 清会话/缓存 → 可选跳登录。
 * 保留 pending 通知目标（换账号前由调用方决定是否 clear）。
 */
export async function logoutAndReset({ goLogin = true, keepPendingNotification = false } = {}) {
  if (logoutPromise) return logoutPromise
  logoutPromise = (async () => {
    stopArrivalUnreadPolling()
    syncNotifyTabBadge(0)
    try {
      const { unregisterPushDevice } = await pushApi()
      await unregisterPushDevice()
    } catch (_) {
      /* 解绑失败仍继续清本地会话 */
    }
    clearAuth()
    clearBusinessCaches()
    if (!keepPendingNotification) {
      // 主动退出：丢弃待跳转，避免串到下一账号
      clearPendingNotificationTarget()
    }
    if (goLogin) {
      uni.reLaunch({ url: '/pages/login/index' })
    }
  })().finally(() => {
    logoutPromise = null
  })
  return logoutPromise
}

/** 401 失败后的会话失效（保留 pending 深链，登录后可回订单）。 */
export async function sessionExpiredToLogin() {
  return logoutAndReset({ goLogin: true, keepPendingNotification: true })
}

export async function getPushRegistrationSnapshot() {
  const { isPushRegistered } = await pushApi()
  return {
    registered: isPushRegistered(),
  }
}
