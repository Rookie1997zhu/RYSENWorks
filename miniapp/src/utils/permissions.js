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

export function isCustomer(user) {
  return user?.role === 'customer'
}

export function canViewAttachments(role) {
  return role !== 'customer'
}

export function canUploadOrAdvance(role, stage) {
  if (!role || !stage) return false
  if (role === 'customer') return false
  if (role === 'admin') return ALL_WORK_STAGES.has(stage)
  const allowed = ROLE_STAGE_MAP[role]
  return allowed != null && allowed.has(stage)
}

export function canRollback(role, currentStage) {
  if (!role || !currentStage || role === 'customer') return false
  const flow = [
    STAGE_ORDER,
    STAGE_PURCHASE,
    STAGE_WAREHOUSE,
    STAGE_PRODUCTION,
    STAGE_SHIPPING,
    'done',
  ]
  if (!flow.includes(currentStage) || currentStage === STAGE_ORDER) return false
  const prev = flow[flow.indexOf(currentStage) - 1]
  return canUploadOrAdvance(role, prev)
}

export function canOperateInventory(user) {
  const role = user?.role
  if (role === 'customer') return false
  return role === 'warehouse' || role === 'admin'
}

export function defaultAttachmentStage(currentStage) {
  if (!currentStage || currentStage === 'done') return STAGE_PRODUCTION
  return currentStage
}
