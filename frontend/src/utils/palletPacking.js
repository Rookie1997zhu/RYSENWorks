const EPS = 1e-7
const MAX_UNITS = 150
const MAX_ATTEMPTS = 8
const MAX_CANDIDATES = 450
const STRATEGY_CODES = [
  'volume',
  'footprint',
  'weight',
  'height',
  'nonStackVolume',
  'nonStackFootprint',
  'perturbA',
  'perturbB',
]

const overlap = (origin, size, otherOrigin, otherSize) => (
  Math.min(origin + size, otherOrigin + otherSize) - Math.max(origin, otherOrigin) > EPS
)

export function collides(box, other) {
  return overlap(box.x, box.l, other.x, other.l)
    && overlap(box.y, box.w, other.y, other.w)
    && overlap(box.z, box.h, other.z, other.h)
}

export function inBounds(box, config) {
  return box.x >= -EPS
    && box.y >= -EPS
    && box.z >= config.h - EPS
    && box.x + box.l <= config.l + EPS
    && box.y + box.w <= config.w + EPS
    && box.z + box.h <= config.maxHeight + EPS
}

function areaUnion(rects) {
  if (!rects.length) return 0
  const xs = [...new Set(rects.flatMap((rect) => [rect.x1, rect.x2]))].sort((left, right) => left - right)
  let area = 0
  for (let index = 0; index < xs.length - 1; index += 1) {
    const low = xs[index]
    const high = xs[index + 1]
    if (high - low < EPS) continue
    const spans = rects
      .filter((rect) => rect.x1 < high - EPS && rect.x2 > low + EPS)
      .map((rect) => [rect.y1, rect.y2])
      .sort((left, right) => left[0] - right[0])
    let begin = 0
    let end = 0
    let covered = 0
    for (const [start, finish] of spans) {
      if (finish <= end) continue
      if (start > end) {
        covered += Math.max(0, end - begin)
        begin = start
      }
      end = finish
    }
    covered += Math.max(0, end - begin)
    area += (high - low) * covered
  }
  return area
}

export function supported(box, placed, floor) {
  if (Math.abs(box.z - floor) < EPS) return true
  const contacts = placed.filter((item) => (
    Math.abs(item.z + item.h - box.z) < EPS
    && overlap(item.x, item.l, box.x, box.l)
    && overlap(item.y, item.w, box.y, box.w)
  ))
  if (!contacts.length || contacts.some((item) => item.unitId.endsWith('!'))) return false
  const rects = contacts.map((item) => ({
    x1: Math.max(item.x, box.x),
    x2: Math.min(item.x + item.l, box.x + box.l),
    y1: Math.max(item.y, box.y),
    y2: Math.min(item.y + item.w, box.y + box.w),
  }))
  return areaUnion(rects) >= box.l * box.w - EPS
}

function orientations(unit) {
  return unit.l === unit.w ? [[unit.l, unit.w]] : [[unit.l, unit.w], [unit.w, unit.l]]
}

function pointKey(point) {
  return `${point.x}|${point.y}|${point.z}`
}

function candidates(placed, config) {
  const xs = [0, ...placed.map((box) => box.x + box.l)]
  const ys = [0, ...placed.map((box) => box.y + box.w)]
  const zs = [config.h, ...placed.map((box) => box.z + box.h)]
  const points = []
  const seen = new Set()
  const push = (point) => {
    if (point.x < 0 || point.y < 0 || point.z < config.h || point.x >= config.l || point.y >= config.w || point.z >= config.maxHeight) return
    const key = pointKey(point)
    if (seen.has(key)) return
    seen.add(key)
    points.push(point)
  }
  for (const x of xs) {
    for (const y of ys) push({ x, y, z: config.h })
  }
  for (const z of zs) {
    if (z === config.h) continue
    for (const box of placed) {
      if (Math.abs(box.z + box.h - z) > EPS) continue
      push({ x: box.x, y: box.y, z })
      for (const x of xs) push({ x, y: box.y, z })
      for (const y of ys) push({ x: box.x, y, z })
    }
  }
  return points.sort((left, right) => left.z - right.z || left.y - right.y || left.x - right.x).slice(0, MAX_CANDIDATES)
}

function score(box, config, placed, variant) {
  const height = (box.z + box.h - config.h) / (config.maxHeight - config.h)
  const center = Math.abs(box.x + box.l / 2 - config.l / 2) / config.l
    + Math.abs(box.y + box.w / 2 - config.w / 2) / config.w
  const edge = box.x / config.l + box.y / config.w
  const neighbors = placed.reduce((count, item) => (
    count
    + (Math.abs(item.x + item.l - box.x) < EPS ? 1 : 0)
    + (Math.abs(item.y + item.w - box.y) < EPS ? 1 : 0)
  ), 0)
  return variant % 2 === 0
    ? height * 100 + center * 8 + edge * 2 - neighbors * 0.3
    : height * 100 + edge * 6 + center * 2 - neighbors * 0.5
}

function pick(unit, pallet, config, variant) {
  if (pallet.weight + unit.kg > config.maxWeight + EPS) return null
  let best = null
  let bestScore = Infinity
  for (const point of candidates(pallet.boxes, config)) {
    for (const [length, width] of orientations(unit)) {
      const box = {
        id: unit.id,
        name: unit.name,
        x: point.x,
        y: point.y,
        z: point.z,
        l: length,
        w: width,
        h: unit.h,
        kg: unit.kg,
        color: unit.color,
        unitId: unit.unitId + (unit.stackable ? '' : '!'),
      }
      if (!inBounds(box, config) || pallet.boxes.some((item) => collides(box, item)) || !supported(box, pallet.boxes, config.h)) continue
      const placementScore = score(box, config, pallet.boxes, variant)
      if (placementScore < bestScore - EPS) {
        bestScore = placementScore
        best = box
      }
    }
  }
  return best
}

function seed(id) {
  let hash = 2166136261
  for (let index = 0; index < id.length; index += 1) {
    hash = Math.imul(hash ^ id.charCodeAt(index), 16777619)
  }
  return (hash >>> 0) / 4294967295
}

function ordering(units, variant) {
  const volumeOf = (unit) => unit.l * unit.w * unit.h
  const footprintOf = (unit) => unit.l * unit.w
  return [...units].sort((left, right) => {
    let diff = 0
    switch (variant) {
      case 0:
        diff = volumeOf(right) - volumeOf(left)
        break
      case 1:
        diff = footprintOf(right) - footprintOf(left)
        break
      case 2:
        diff = right.kg - left.kg
        break
      case 3:
        diff = right.h - left.h
        break
      case 4:
        diff = (right.stackable ? 1 : 0) - (left.stackable ? 1 : 0) || volumeOf(right) - volumeOf(left)
        break
      case 5:
        diff = (right.stackable ? 1 : 0) - (left.stackable ? 1 : 0) || footprintOf(right) - footprintOf(left)
        break
      default:
        diff = (volumeOf(right) * (0.75 + seed(right.unitId + variant) * 0.5))
          - (volumeOf(left) * (0.75 + seed(left.unitId + variant) * 0.5))
    }
    return diff || left.unitId.localeCompare(right.unitId)
  })
}

function attempt(units, config, variant) {
  const pallets = []
  const missing = []
  for (const unit of ordering(units, variant)) {
    let chosen = null
    let target = null
    for (const pallet of pallets) {
      const box = pick(unit, pallet, config, variant)
      if (box) {
        chosen = box
        target = pallet
        break
      }
    }
    if (!chosen) {
      const pallet = { boxes: [], weight: config.palletKg, usedHeight: config.h }
      const box = pick(unit, pallet, config, variant)
      if (box) {
        pallets.push(pallet)
        chosen = box
        target = pallet
      }
    }
    if (chosen && target) {
      target.boxes.push(chosen)
      target.weight += unit.kg
      target.usedHeight = Math.max(target.usedHeight, chosen.z + chosen.h)
    } else {
      missing.push(unit)
    }
  }
  return { pallets, missing }
}

export function validate(pallets, config) {
  const errors = []
  pallets.forEach((pallet, palletIndex) => {
    const weight = config.palletKg + pallet.boxes.reduce((sum, box) => sum + box.kg, 0)
    if (weight > config.maxWeight + EPS) errors.push(`overweight:${palletIndex}`)
    pallet.boxes.forEach((box, boxIndex) => {
      if (!inBounds(box, config)) errors.push(`outOfBounds:${palletIndex}:${boxIndex}`)
      if (!supported(box, pallet.boxes.filter((_, index) => index !== boxIndex), config.h)) {
        errors.push(`unsupported:${palletIndex}:${boxIndex}`)
      }
      for (let earlier = 0; earlier < boxIndex; earlier += 1) {
        if (collides(box, pallet.boxes[earlier])) errors.push(`overlap:${palletIndex}:${boxIndex}:${earlier}`)
      }
    })
  })
  return errors
}

function emptyResult(totalBoxes, volume, unplaced, warnings) {
  return {
    pallets: [],
    unplaced,
    warnings,
    totalBoxes,
    packedBoxes: 0,
    volume,
    strategy: '',
    attempts: 0,
  }
}

export function pack(config, cartons) {
  const totalBoxes = cartons.reduce((sum, carton) => (
    sum + (Number.isFinite(carton.qty) ? Math.max(0, Math.floor(carton.qty)) : 0)
  ), 0)
  const volume = cartons.reduce((sum, carton) => (
    sum + (Number.isFinite(carton.qty) ? Math.max(0, Math.floor(carton.qty)) * carton.l * carton.w * carton.h / 1e9 : 0)
  ), 0)
  const invalid = Object.values(config).some((value) => !Number.isFinite(value) || value < 0)
    || config.l <= 0
    || config.w <= 0
    || config.maxHeight <= config.h
    || config.maxWeight <= config.palletKg
  if (invalid) {
    return emptyResult(
      totalBoxes,
      volume,
      cartons.map((carton) => ({ name: carton.name, qty: carton.qty })),
      ['invalidConfig'],
    )
  }

  const warnings = []
  const units = []
  const unplaced = new Map()
  const miss = (name, count = 1) => unplaced.set(name, (unplaced.get(name) || 0) + count)
  for (const carton of cartons) {
    const qty = Number.isFinite(carton.qty) ? Math.max(0, Math.floor(carton.qty)) : 0
    if (![carton.l, carton.w, carton.h, carton.kg].every((value) => Number.isFinite(value) && value > 0)) {
      miss(carton.name, qty)
      continue
    }
    const allowed = Math.max(0, Math.min(qty, MAX_UNITS - units.length))
    for (let index = 0; index < allowed; index += 1) {
      units.push({ ...carton, unitId: `${carton.id}-${index}` })
    }
    if (qty > allowed) miss(carton.name, qty - allowed)
  }
  if (totalBoxes > MAX_UNITS) warnings.push('qtyCapped')

  let best = null
  let bestVariant = 0
  const attempts = units.length > 100 ? 4 : MAX_ATTEMPTS
  for (let variant = 0; variant < attempts; variant += 1) {
    const trial = attempt(units, config, variant)
    const better = !best
      || trial.missing.length < best.missing.length
      || (
        trial.missing.length === best.missing.length
        && (
          trial.pallets.length < best.pallets.length
          || (
            trial.pallets.length === best.pallets.length
            && trial.pallets.reduce((sum, pallet) => sum + pallet.usedHeight, 0)
              < best.pallets.reduce((sum, pallet) => sum + pallet.usedHeight, 0)
          )
        )
      )
    if (better) {
      best = trial
      bestVariant = variant
    }
  }
  for (const unit of best?.missing || []) miss(unit.name)
  const pallets = best?.pallets || []
  if (validate(pallets, config).length) warnings.push('geometryFailed')
  if (unplaced.size) warnings.push('someUnplaced')
  warnings.push('reviewRequired')
  return {
    pallets,
    unplaced: [...unplaced].map(([name, qty]) => ({ name, qty })),
    warnings,
    totalBoxes,
    packedBoxes: pallets.reduce((sum, pallet) => sum + pallet.boxes.length, 0),
    volume,
    strategy: STRATEGY_CODES[bestVariant] || '',
    attempts,
  }
}

export function utilization(config, pallets) {
  if (!pallets.length) return 0
  const packed = pallets.reduce(
    (sum, pallet) => sum + pallet.boxes.reduce((boxVolume, box) => boxVolume + (box.l * box.w * box.h) / 1e9, 0),
    0,
  )
  const capacity = pallets.reduce(
    (sum) => sum + (config.l * config.w * (config.maxHeight - config.h)) / 1e9,
    0,
  )
  return capacity > 0 ? (packed / capacity) * 100 : 0
}

export function layerHeights(pallet) {
  if (!pallet) return []
  return [...new Set(pallet.boxes.map((box) => box.z))].sort((left, right) => left - right)
}
