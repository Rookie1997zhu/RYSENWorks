/**
 * 内部员工行为采集：页面浏览/停留、关键动作、搜索、接口异常、前端错误、Rage Click。
 * 客户角色与未登录状态一律不采集；点击目标只取 data-track / aria-label / 按钮文案，避免带出业务数据。
 * 本模块不 import 业务模块，依赖由 installTracker 注入，避免与 http 层循环引用。
 */

const INGEST_URL = '/api/analytics/events/'
const SESSION_KEY = 'erp_track_session'
const SESSION_IDLE_MS = 30 * 60 * 1000
const FLUSH_INTERVAL_MS = 10000
const FLUSH_THRESHOLD = 20
const MAX_BATCH = 50
const MAX_BUFFER = 200
const RAGE_WINDOW_MS = 1000
const RAGE_CLICK_COUNT = 3

/** 成功的写操作按 URL 映射为业务动作；只收录关心的关键动作 */
export const ACTION_PATTERNS = [
  ['post', /^\/orders\/?$/, 'order_create'],
  ['post', /^\/orders\/\d+\/advance\/?$/, 'order_advance'],
  ['post', /^\/orders\/\d+\/rollback\/?$/, 'order_rollback'],
  ['post', /^\/orders\/\d+\/stages\/[^/]+\/attachments\/?$/, 'attachment_upload'],
  ['post', /^\/orders\/\d+\/comments\/?$/, 'order_comment'],
  ['post', /^\/orders\/\d+\/shipments\/?$/, 'shipment_create'],
  ['post', /^\/logistics\/shipments\/\d+\/generate-documents\/?$/, 'shipment_generate'],
  ['post', /^\/orders\/\d+\/boms\/?$/, 'bom_create'],
  ['post', /^\/boms\/\d+\/generate-document\/?$/, 'bom_generate'],
  ['post', /^\/orders\/\d+\/proforma-invoices\/?$/, 'pi_create'],
  ['post', /^\/proforma-invoices\/\d+\/generate-document\/?$/, 'pi_generate'],
  ['post', /^\/inventory\/items\/adjust\/?$/, 'inventory_adjust'],
  ['post', /^\/approvals\/?$/, 'approval_create'],
  ['post', /^\/approvals\/\d+\/decision\/?$/, 'approval_decide'],
  ['post', /^\/approvals\/\d+\/withdrawal\/?$/, 'approval_withdraw'],
  ['post', /^\/approvals\/\d+\/attachments\/?$/, 'approval_attachment_upload'],
]

const state = {
  installed: false,
  router: null,
  getUser: () => null,
  getToken: () => '',
  send: null,
  buffer: [],
  timer: null,
  currentRoute: '',
  activeSince: 0,
  activeMs: 0,
  recentClicks: new Map(),
}

function normalizeApiUrl(url) {
  return String(url || '')
    .split('?')[0]
    .replace(/^\/api(?=\/)/, '')
    .replace(/\/\d+(?=\/|$)/g, '/:id')
}

function canTrack() {
  const user = state.getUser()
  return Boolean(state.installed && user && user.role && user.role !== 'customer')
}

function sessionKey() {
  const now = Date.now()
  let session = null
  try {
    session = JSON.parse(sessionStorage.getItem(SESSION_KEY) || 'null')
  } catch {
    session = null
  }
  if (!session || now - session.lastAt > SESSION_IDLE_MS) {
    const random = Math.random().toString(36).slice(2, 10)
    session = { id: `${now.toString(36)}-${random}`, lastAt: now }
  }
  session.lastAt = now
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session))
  return session.id
}

function routeKey(route) {
  const matched = route?.matched || []
  return matched.length ? matched[matched.length - 1].path : route?.path || ''
}

function currentRouteKey() {
  return state.currentRoute || routeKey(state.router?.currentRoute?.value)
}

function enqueue(event) {
  if (!canTrack()) return
  if (state.buffer.length >= MAX_BUFFER) state.buffer.shift()
  state.buffer.push({ route: currentRouteKey(), ...event })
  if (state.buffer.length >= FLUSH_THRESHOLD) flush()
}

function buildPayload(events) {
  return { session_key: sessionKey(), client: 'web', events }
}

export function flush({ unloading = false } = {}) {
  if (!state.buffer.length || !canTrack()) {
    state.buffer = []
    return
  }
  const events = state.buffer.splice(0, MAX_BATCH)
  const payload = buildPayload(events)
  if (unloading) {
    // sendBeacon 无法携带 Authorization 头，页面隐藏/关闭时改用 fetch keepalive
    fetch(INGEST_URL, {
      method: 'POST',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${state.getToken()}`,
        'X-Client': 'web',
      },
      body: JSON.stringify(payload),
    }).catch((error) => console.warn('[tracker] keepalive flush failed', error))
  } else {
    state.send(payload).catch((error) => console.warn('[tracker] flush failed', error?.code || error))
  }
  if (state.buffer.length) flush({ unloading })
}

function emitPageStay() {
  if (!state.currentRoute) return
  const total = state.activeMs + (state.activeSince ? Date.now() - state.activeSince : 0)
  state.activeMs = 0
  state.activeSince = document.visibilityState === 'visible' ? Date.now() : 0
  if (total >= 1000) {
    enqueue({ type: 'page_stay', route: state.currentRoute, duration_ms: total })
  }
}

function onRouteChange(to) {
  emitPageStay()
  state.currentRoute = routeKey(to)
  state.activeMs = 0
  state.activeSince = Date.now()
  enqueue({ type: 'pageview', route: state.currentRoute })
}

function onVisibilityChange() {
  if (document.visibilityState === 'hidden') {
    emitPageStay()
    state.activeSince = 0
    flush({ unloading: true })
  } else {
    state.activeSince = Date.now()
  }
}

function describeClickTarget(element) {
  const target = element?.closest?.('[data-track],button,a,[role="button"],.el-button')
  if (!target) return ''
  const tracked = target.getAttribute('data-track') || target.getAttribute('aria-label')
  if (tracked) return tracked.slice(0, 80)
  const text = (target.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 40)
  const tag = target.tagName.toLowerCase()
  return text ? `${tag}:${text}` : `${tag}.${(target.classList[0] || '').slice(0, 40)}`
}

function onDocumentClick(event) {
  if (!canTrack()) return
  const label = describeClickTarget(event.target)
  if (!label) return
  const now = Date.now()
  const recent = (state.recentClicks.get(label) || []).filter((at) => now - at < RAGE_WINDOW_MS)
  recent.push(now)
  if (recent.length >= RAGE_CLICK_COUNT) {
    state.recentClicks.delete(label)
    enqueue({ type: 'rage_click', target: label, meta: { clicks: recent.length } })
    return
  }
  state.recentClicks.set(label, recent)
  if (state.recentClicks.size > 50) state.recentClicks.clear()
}

function errorSummary(error) {
  if (!error) return 'unknown'
  if (typeof error === 'string') return error.slice(0, 200)
  return `${error.name || 'Error'}: ${error.message || String(error)}`.slice(0, 200)
}

export function trackError(error, source) {
  enqueue({ type: 'error', target: errorSummary(error), meta: { source } })
}

export function trackAction(name, meta) {
  if (!name) return
  enqueue({ type: 'action', target: String(name).slice(0, 80), meta: meta || {} })
}

export function trackSearch(keyword) {
  const value = String(keyword || '').trim()
  if (!value) return
  enqueue({ type: 'search', target: value.slice(0, 100) })
}

/** 由 http 拦截器调用；只上报 4xx 与网络错误（慢请求与 5xx 由服务端中间件记录） */
export function trackApiResult(config, status) {
  if (!config || config.skipTracking || !state.installed) return
  const method = String(config.method || 'get').toLowerCase()
  const path = String(config.url || '').split('?')[0]
  if (status >= 200 && status < 300) {
    const hit = ACTION_PATTERNS.find(([m, pattern]) => m === method && pattern.test(path))
    if (hit) trackAction(hit[2])
    return
  }
  if (status === 401 || status >= 500) return
  const startedAt = config.trackStartedAt
  enqueue({
    type: 'api',
    target: `${method.toUpperCase()} /api${normalizeApiUrl(path)}`,
    status_code: status || 0,
    duration_ms: startedAt ? Date.now() - startedAt : null,
  })
}

export function installTracker({ app, router, getUser, getToken, send }) {
  if (state.installed) return
  Object.assign(state, { router, getUser, getToken, send, installed: true })

  router.afterEach((to, from, failure) => {
    if (!failure) onRouteChange(to)
  })

  const previousHandler = app.config.errorHandler
  app.config.errorHandler = (error, instance, info) => {
    trackError(error, `vue:${info}`)
    if (previousHandler) previousHandler(error, instance, info)
    else console.error(error)
  }
  window.addEventListener('error', (event) => trackError(event.error || event.message, 'window'))
  window.addEventListener('unhandledrejection', (event) => {
    const reason = event.reason
    // 接口业务错误已由 api 事件覆盖，这里只记真正的前端异常
    if (reason && typeof reason === 'object' && 'code' in reason && !(reason instanceof Error)) return
    trackError(reason, 'promise')
  })
  document.addEventListener('click', onDocumentClick, true)
  document.addEventListener('visibilitychange', onVisibilityChange)
  window.addEventListener('pagehide', () => {
    emitPageStay()
    flush({ unloading: true })
  })
  state.timer = window.setInterval(() => flush(), FLUSH_INTERVAL_MS)
}
