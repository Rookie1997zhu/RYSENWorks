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

export function can(user, code) {
  if (!user || !code) return false
  if (user.role === 'admin') return true
  if (user.role === 'customer') return false
  return Array.isArray(user.permissions) && user.permissions.includes(code)
}

export function canViewStageFiles(user, stage) {
  if (!user || !stage) return false
  if (user.role === 'admin') return true
  const map = user.file_view_stages || {}
  return Boolean(map[stage])
}

export function viewableStages(user) {
  if (!user) return []
  if (user.role === 'admin') return [...WORK_STAGES]
  const map = user.file_view_stages || {}
  return WORK_STAGES.filter((stage) => map[stage])
}

export function canViewAttachments(user) {
  if (!user) return false
  if (user.role === 'admin') return true
  return viewableStages(user).length > 0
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
  return can(user, 'inventory.edit')
}

export function isAdmin(user) {
  return user?.role === 'admin'
}

export function canDeleteAttachment(user, attachment) {
  if (!user) return false
  if (user.role === 'admin') return true
  return attachment?.uploaded_by === user.id
}

export function canManageOrders(user) {
  return can(user, 'order.create')
}

export function canEditOrders(user) {
  return can(user, 'order.edit')
}

export function defaultAttachmentStage(currentStage) {
  if (!currentStage || currentStage === 'done') return STAGE_PRODUCTION
  return currentStage
}
