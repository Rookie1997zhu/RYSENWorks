const AMOUNT_FIELDS = new Set(['unit_price', 'total_price'])
const QTY_FIELDS = new Set(['order_qty', 'delivered_qty', 'delay_qty'])
const NUMBER_FIELDS = new Set([...AMOUNT_FIELDS, ...QTY_FIELDS])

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
  return String(value)
}

export function arrivalCellText(row, field) {
  const value = row?.[field]
  if (value === null || value === undefined || value === '') return '—'
  if (!NUMBER_FIELDS.has(field)) return String(value)
  return formatArrivalNumber(field, value) || '—'
}

export function arrivalOldText(row, field) {
  if (!row?.is_changed || row.change_kind !== 'updated') return ''
  const previous = row.previous_values || {}
  if (!Object.prototype.hasOwnProperty.call(previous, field)) return ''
  return arrivalCellText({ [field]: previous[field] }, field)
}
