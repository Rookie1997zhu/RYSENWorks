const AMOUNT_FIELDS = new Set(['unit_price', 'total_price'])
const QTY_FIELDS = new Set(['order_qty', 'delivered_qty', 'delay_qty'])

export function formatArrivalAmount(value) {
  if (value === null || value === undefined || value === '') return ''
  const number = Number(value)
  if (!Number.isFinite(number)) return String(value)
  return number.toFixed(2)
}

export function formatArrivalQty(value) {
  if (value === null || value === undefined || value === '') return ''
  const number = Number(value)
  if (!Number.isFinite(number)) return String(value)
  return String(Math.round(number))
}

export function formatArrivalNumber(field, value) {
  if (QTY_FIELDS.has(field)) return formatArrivalQty(value)
  if (AMOUNT_FIELDS.has(field)) return formatArrivalAmount(value)
  return value == null || value === '' ? '' : String(value)
}

export function formatArrivalChangeValue(field, value) {
  if (value === null || value === undefined || value === '') return '—'
  if (QTY_FIELDS.has(field) || AMOUNT_FIELDS.has(field)) return formatArrivalNumber(field, value) || '—'
  return value
}
