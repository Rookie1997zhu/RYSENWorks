const INCH_TO_CM = 2.54
const VOLUME_DIVISOR = 6000
const CBM_DIVISOR = 1_000_000

function toNumber(raw) {
  if (raw === '' || raw === null || raw === undefined) return null
  const text = typeof raw === 'number' ? String(raw) : String(raw).trim()
  if (!text) return null
  return Number(text)
}

function toCentimeters(raw, unit) {
  const value = toNumber(raw)
  if (value === null || !Number.isFinite(value)) return null
  return unit === 'inch' ? value * INCH_TO_CM : value
}

function isPositive(value) {
  return Number.isFinite(value) && value > 0
}

function resolveCentimeters({ length, width, height, unit, shape }) {
  const lengthCm = toCentimeters(length, unit)
  const widthCm = toCentimeters(width, unit)
  const heightCm = shape === 'cylinder' ? widthCm : toCentimeters(height, unit)
  return { lengthCm, widthCm, heightCm, cylinder: shape === 'cylinder' }
}

export function calcVolumeWeight({ length, width, height, unit = 'cm', shape = 'box', actualWeight } = {}) {
  const dims = resolveCentimeters({ length, width, height, unit, shape })
  if (![dims.lengthCm, dims.widthCm, dims.heightCm].every(isPositive)) {
    return { ok: false, code: 'INVALID_SIZE' }
  }
  const actualEmpty = actualWeight === '' || actualWeight === null || actualWeight === undefined
  let actual = null
  if (!actualEmpty) {
    actual = toNumber(actualWeight)
    if (actual === null || !Number.isFinite(actual) || actual < 0) {
      return { ok: false, code: 'INVALID_ACTUAL' }
    }
  }
  const volumeWeight = (dims.lengthCm * dims.widthCm * dims.heightCm) / VOLUME_DIVISOR
  const chargeable = actual === null ? null : Math.max(volumeWeight, actual)
  return {
    ok: true,
    volumeWeight,
    volumeWeightText: `${volumeWeight.toFixed(4)} kg`,
    chargeable,
    chargeableText: chargeable === null ? '' : `${chargeable.toFixed(4)} kg`,
    cylinder: dims.cylinder,
  }
}

export function calcCbm({ length, width, height, unit = 'cm', shape = 'box', quantity } = {}) {
  const dims = resolveCentimeters({ length, width, height, unit, shape })
  if (![dims.lengthCm, dims.widthCm, dims.heightCm].every(isPositive)) {
    return { ok: false, code: 'INVALID_SIZE' }
  }
  const qty = toNumber(quantity)
  if (qty === null || !Number.isInteger(qty) || qty < 1) {
    return { ok: false, code: 'INVALID_QTY' }
  }
  const single = (dims.lengthCm * dims.widthCm * dims.heightCm) / CBM_DIVISOR
  const total = single * qty
  return {
    ok: true,
    single,
    total,
    singleText: `${single.toFixed(6)} CBM`,
    totalText: `${total.toFixed(6)} CBM`,
    cylinder: dims.cylinder,
  }
}
