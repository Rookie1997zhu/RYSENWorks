export function formatMoney(value) {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  const text = Math.abs(n).toLocaleString('en-US', { maximumFractionDigits: 2 })
  return `${n < 0 ? '-' : ''}¥${text}`
}

export function errorText(e, fallback) {
  const errors = e?.errors && typeof e.errors === 'object' ? Object.values(e.errors).flat().join(' ') : ''
  return errors || e?.message || fallback
}
