import { isLoggedIn } from '../stores/auth.js'

const PENDING_KEY = 'erp_pending_notification_nav'
const DEDUPE_MS = 2500

let lastOpenedKey = ''
let lastOpenedAt = 0
let consuming = false

function normalizeTarget(raw) {
  if (!raw) return null
  const orderId = Number(raw.orderId || raw.order_id)
  if (!orderId) return null
  return {
    orderId,
    notificationId: raw.notificationId || raw.notification_id || null,
    eventType: raw.eventType || raw.event_type || '',
    source: raw.source || 'push',
  }
}

function targetKey(target) {
  return `${target.orderId}:${target.notificationId || ''}:${target.eventType || ''}`
}

export function stashNotificationTarget(raw) {
  const target = normalizeTarget(raw)
  if (!target) return null
  try {
    uni.setStorageSync(PENDING_KEY, target)
  } catch (_) {
    /* ignore */
  }
  return target
}

export function peekPendingNotificationTarget() {
  try {
    const raw = uni.getStorageSync(PENDING_KEY)
    return normalizeTarget(raw)
  } catch (_) {
    return null
  }
}

export function clearPendingNotificationTarget() {
  try {
    uni.removeStorageSync(PENDING_KEY)
  } catch (_) {
    /* ignore */
  }
}

function navigateToOrder(orderId) {
  const url = `/pages/order-detail/index?id=${orderId}`
  uni.navigateTo({
    url,
    fail() {
      uni.reLaunch({ url })
    },
  })
}

/**
 * 打开订单深链；短时间内同目标去重。
 * @returns {boolean} 是否已发起导航
 */
export function openOrderTarget(raw, { force = false } = {}) {
  const target = normalizeTarget(raw)
  if (!target) return false
  const key = targetKey(target)
  const now = Date.now()
  if (!force && key === lastOpenedKey && now - lastOpenedAt < DEDUPE_MS) {
    return false
  }
  lastOpenedKey = key
  lastOpenedAt = now
  navigateToOrder(target.orderId)
  return true
}

/**
 * 推送点击入口：已登录则打开；未登录则缓存，等登录后消费。
 */
export function handleNotificationClickPayload(rawPayload) {
  const target = stashNotificationTarget(rawPayload)
  if (!target) return false
  if (!isLoggedIn()) {
    return true
  }
  clearPendingNotificationTarget()
  return openOrderTarget(target)
}

/**
 * 登录成功或 App onShow：消费一次 pending。
 */
export function consumePendingNotificationNavigation() {
  if (consuming) return false
  if (!isLoggedIn()) return false
  const target = peekPendingNotificationTarget()
  if (!target) return false
  consuming = true
  try {
    clearPendingNotificationTarget()
    return openOrderTarget(target, { force: true })
  } finally {
    consuming = false
  }
}
