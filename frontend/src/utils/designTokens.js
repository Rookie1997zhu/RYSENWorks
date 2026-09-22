/**
 * 读取 :root 上的设计 token。FullCalendar 等需要真实色值的场景用此工具。
 */
const FALLBACKS = {
  '--erp-stage-order': '#0f766e',
  '--erp-stage-purchase': '#2563eb',
  '--erp-stage-warehouse': '#d97706',
  '--erp-stage-production': '#7c3aed',
  '--erp-stage-shipping': '#db2777',
  '--erp-stage-done': '#6b7280',
  '--erp-level-overdue': '#dc2626',
  '--erp-level-today': '#ea580c',
  '--erp-level-soon': '#2563eb',
  '--erp-accent': '#0f766e',
}

export function readToken(name, fallback = '') {
  if (typeof document === 'undefined') {
    return FALLBACKS[name] || fallback
  }
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value || FALLBACKS[name] || fallback
}

export function stageColor(stage) {
  const key = stage ? `--erp-stage-${stage}` : '--erp-stage-order'
  return readToken(key, readToken('--erp-stage-order'))
}

export function levelColor(level) {
  if (level === 'overdue') return readToken('--erp-level-overdue')
  if (level === 'today') return readToken('--erp-level-today')
  if (level === 'soon') return readToken('--erp-level-soon')
  return ''
}

export function stageColorMap() {
  return {
    order: stageColor('order'),
    purchase: stageColor('purchase'),
    warehouse: stageColor('warehouse'),
    production: stageColor('production'),
    shipping: stageColor('shipping'),
    done: stageColor('done'),
  }
}
