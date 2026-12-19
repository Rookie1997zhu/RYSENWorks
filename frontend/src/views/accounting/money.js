import i18n from '@/i18n'

export function formatMoney(value) {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  const text = Math.abs(n).toLocaleString('en-US', { maximumFractionDigits: 2 })
  return `${n < 0 ? '-' : ''}¥${text}`
}

// 会计专用错误码（ACCOUNTING_*）先取本模块的中韩文案，说清为什么不能保存；其余照旧
export function errorText(e, fallback) {
  const key = e?.code ? `accounting.errors.${e.code}` : ''
  if (key && i18n.global.te(key)) return i18n.global.t(key)
  const errors = e?.errors && typeof e.errors === 'object' ? Object.values(e.errors).flat().join(' ') : ''
  return errors || e?.message || fallback
}

// 自动流水的用途文字：类别（费用页签名 / 工资）· 明细或工资月份；没有类别的用后端标题
export function flowLabel(t, item) {
  if (item.category === 'payroll') {
    return `${t('accounting.flow.tabs.payroll')} · ${t('accounting.month', { month: item.wage_month })}`
  }
  if (item.category && item.category !== 'receipt') {
    return [t(`accounting.flow.tabs.${item.category}`), item.detail].filter(Boolean).join(' · ')
  }
  return item.title
}

// 固定两位小数的金额，会计表格里用（31,700.00）
export function formatMoney2(value) {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  const text = Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return `${n < 0 ? '-' : ''}¥${text}`
}
