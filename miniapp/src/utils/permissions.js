const STAGE_ORDER = 'order'
const STAGE_PURCHASE = 'purchase'
const STAGE_WAREHOUSE = 'warehouse'
const STAGE_PRODUCTION = 'production'
const STAGE_SHIPPING = 'shipping'

const ROLE_STAGE_MAP = {
  purchase: new Set([STAGE_PURCHASE]),
  warehouse: new Set([STAGE_WAREHOUSE, STAGE_SHIPPING]),
  production: new Set([STAGE_PRODUCTION]),
}

const ALL_WORK_STAGES = new Set([
  STAGE_ORDER,
  STAGE_PURCHASE,
  STAGE_WAREHOUSE,
  STAGE_PRODUCTION,
  STAGE_SHIPPING,
])

export const WORK_STAGES = [
  STAGE_ORDER,
  STAGE_PURCHASE,
  STAGE_WAREHOUSE,
  STAGE_PRODUCTION,
  STAGE_SHIPPING,
]

export const REVIEW_REQUIRED_STAGES = new Set([
  STAGE_PURCHASE,
  STAGE_WAREHOUSE,
  STAGE_PRODUCTION,
  STAGE_SHIPPING,
])

const STAGE_FLOW = [
  STAGE_ORDER,
  STAGE_PURCHASE,
  STAGE_WAREHOUSE,
  STAGE_PRODUCTION,
  STAGE_SHIPPING,
  'done',
]

export function canUploadOrAdvance(role, stage) {
  if (!role || !stage) return false
  if (role === 'admin') return ALL_WORK_STAGES.has(stage)
  const allowed = ROLE_STAGE_MAP[role]
  return allowed != null && allowed.has(stage)
}

export function canRollback(role, currentStage) {
  if (!role || !currentStage) return false
  if (!STAGE_FLOW.includes(currentStage) || currentStage === STAGE_ORDER) return false
  const prev = STAGE_FLOW[STAGE_FLOW.indexOf(currentStage) - 1]
  return canUploadOrAdvance(role, prev)
}

export function defaultAttachmentStage(currentStage) {
  if (!currentStage || currentStage === 'done') return STAGE_SHIPPING
  return currentStage
}
