/** 列表跳详情时暂存客户对象，避免本波依赖 retrieve 接口。 */

let cached = null

export function setCustomerCache(customer) {
  cached = customer && customer.id != null ? customer : null
}

export function getCustomerCache(id) {
  if (!cached) return null
  if (id != null && Number(cached.id) !== Number(id)) return null
  return cached
}

export function clearCustomerCache() {
  cached = null
}
