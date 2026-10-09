const NUMBER_FIELDS = new Set(['unit_price', 'total_price', 'order_qty', 'delivered_qty', 'delay_qty'])

export function formatArrivalAmount(value) {
  if (value === null || value === undefined || value === '') return ''
  const number = Number(value)
  if (!Number.isFinite(number)) return String(value)
  return number.toFixed(2)
}

export function formatArrivalChangeValue(field, value) {
  if (value === null || value === undefined || value === '') return '—'
  if (NUMBER_FIELDS.has(field)) return formatArrivalAmount(value) || '—'
  return value
}
