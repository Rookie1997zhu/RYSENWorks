const DEFAULT_INTERVAL_MS = 3000

const jobs = new Map()
let timerId = null
let visibilityBound = false

function onVisibilityChange() {
  if (document.hidden) return
  tick()
}

function ensureVisibilityListener() {
  if (visibilityBound || typeof document === 'undefined') return
  document.addEventListener('visibilitychange', onVisibilityChange)
  visibilityBound = true
}

function stopTimer() {
  if (timerId != null) {
    clearInterval(timerId)
    timerId = null
  }
}

function startTimer(intervalMs) {
  if (timerId != null) return
  timerId = setInterval(tick, intervalMs)
}

async function tick() {
  if (typeof document !== 'undefined' && document.hidden) return
  if (!jobs.size) {
    stopTimer()
    return
  }
  const entries = [...jobs.entries()]
  for (const [key, job] of entries) {
    job.ticks += 1
    try {
      await job.fn()
    } catch {
      /* job errors are handled by callers inside fn */
    }
    if (job.maxTicks > 0 && job.ticks >= job.maxTicks) {
      jobs.delete(key)
    }
  }
  if (!jobs.size) stopTimer()
}

/**
 * Register a polling job. Same key replaces the previous job.
 * @param {string} key
 * @param {() => void | Promise<void>} fn
 * @param {{ maxTicks?: number, intervalMs?: number }} [options]
 */
export function registerPoll(key, fn, options = {}) {
  if (!key || typeof fn !== 'function') return
  const maxTicks = Number(options.maxTicks) > 0 ? Number(options.maxTicks) : 0
  const intervalMs = Number(options.intervalMs) > 0 ? Number(options.intervalMs) : DEFAULT_INTERVAL_MS
  jobs.set(key, { fn, ticks: 0, maxTicks, intervalMs })
  ensureVisibilityListener()
  startTimer(intervalMs)
}

export function unregisterPoll(key) {
  if (!key) return
  jobs.delete(key)
  if (!jobs.size) stopTimer()
}

export function clearAllPolls() {
  jobs.clear()
  stopTimer()
}

/** Test helper */
export function _pollJobCount() {
  return jobs.size
}
