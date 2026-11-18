/**
 * 小程序行为采集：页面浏览/停留、接口异常、前端错误。
 * 与 Web 端 frontend/src/utils/tracker.js 同一事件协议；客户角色与未登录状态不采集。
 */

const FLUSH_SIZE = 20
const FLUSH_INTERVAL_MS = 10000
const MAX_BUFFER = 200
const SESSION_IDLE_MS = 30 * 60 * 1000
const SESSION_STORAGE_KEY = 'erp_analytics_session'
const PAGEVIEW_DEDUPE_MS = 500

const state = {
  installed: false,
  buffer: [],
  timer: null,
  sending: false,
  getUser: () => null,
  send: null,
  lastPageview: { route: '', at: 0 },
  shownAt: new Map(),
}

function randomKey() {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`
}

function sessionKey() {
  const now = Date.now()
  let session = null
  try {
    session = uni.getStorageSync(SESSION_STORAGE_KEY) || null
  } catch {
    session = null
  }
  if (!session || !session.key || now - Number(session.touchedAt || 0) > SESSION_IDLE_MS) {
    session = { key: randomKey(), touchedAt: now }
  } else {
    session.touchedAt = now
  }
  try {
    uni.setStorageSync(SESSION_STORAGE_KEY, session)
  } catch {
    // storage full: fall back to a per-launch key
  }
  return session.key
}

function shouldTrack() {
  const user = state.getUser()
  return Boolean(state.installed && user && user.role && user.role !== 'customer')
}

function enqueue(event) {
  if (!shouldTrack()) return
  state.buffer.push(event)
  if (state.buffer.length > MAX_BUFFER) state.buffer.splice(0, state.buffer.length - MAX_BUFFER)
  if (state.buffer.length >= FLUSH_SIZE) flush()
}

export function flush() {
  if (!state.send || state.sending || !state.buffer.length) return
  if (!shouldTrack()) {
    state.buffer = []
    return
  }
  const events = state.buffer.splice(0, FLUSH_SIZE)
  state.sending = true
  state
    .send({ session_key: sessionKey(), client: 'android', events })
    .catch((error) => {
      console.warn('[tracker] flush failed', error?.code || error)
    })
    .finally(() => {
      state.sending = false
    })
}

function currentRoute() {
  const pages = typeof getCurrentPages === 'function' ? getCurrentPages() : []
  const page = pages[pages.length - 1]
  return page?.route || ''
}

export function trackPageShow(route = currentRoute()) {
  if (!route) return
  const now = Date.now()
  state.shownAt.set(route, now)
  if (state.lastPageview.route === route && now - state.lastPageview.at < PAGEVIEW_DEDUPE_MS) return
  state.lastPageview = { route, at: now }
  enqueue({ type: 'pageview', route })
}

export function trackPageHide(route = currentRoute()) {
  const shownAt = state.shownAt.get(route)
  if (!route || !shownAt) return
  state.shownAt.delete(route)
  enqueue({ type: 'page_stay', route, duration_ms: Date.now() - shownAt })
}

function errorSummary(error) {
  const text = typeof error === 'string' ? error : error?.message || String(error)
  return text.split('\n')[0].slice(0, 200)
}

export function trackError(error, source = 'app') {
  enqueue({ type: 'error', route: currentRoute(), target: errorSummary(error), meta: { source } })
}

/** 只上报 4xx（401 除外）与网络错误；5xx 由服务端中间件记录。 */
export function trackApiResult({ url, method, statusCode, durationMs, networkError = false }) {
  if (!networkError && (statusCode < 400 || statusCode === 401 || statusCode >= 500)) return
  const path = String(url || '').split('?')[0]
  enqueue({
    type: 'api',
    route: currentRoute(),
    target: `${String(method || 'GET').toUpperCase()} ${path}`,
    status_code: networkError ? 0 : statusCode,
    duration_ms: durationMs,
    meta: networkError ? { network_error: true } : {},
  })
}

function pageRoute(vm) {
  if (vm.$mpType !== 'page') return ''
  return vm.$scope?.route || currentRoute()
}

const pageMixin = {
  onShow() {
    const route = pageRoute(this)
    if (route) trackPageShow(route)
  },
  onHide() {
    const route = pageRoute(this)
    if (route) trackPageHide(route)
  },
  onUnload() {
    const route = pageRoute(this)
    if (route) trackPageHide(route)
  },
}

export function installTracker({ app, getUser, send }) {
  if (state.installed) return
  state.installed = true
  state.getUser = getUser
  state.send = send
  app.mixin(pageMixin)
  state.timer = setInterval(flush, FLUSH_INTERVAL_MS)
  if (typeof uni.onAppHide === 'function') uni.onAppHide(flush)
  if (typeof uni.onError === 'function') uni.onError((error) => trackError(error, 'onError'))
  if (typeof uni.onUnhandledRejection === 'function') {
    uni.onUnhandledRejection((event) => {
      const reason = event?.reason
      // business rejections ({code, message}) are already handled by pages
      if (reason && typeof reason === 'object' && 'code' in reason) return
      trackError(reason ?? 'unhandledrejection', 'unhandledrejection')
    })
  }
}
