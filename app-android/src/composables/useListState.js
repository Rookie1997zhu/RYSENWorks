import { ref } from 'vue'

/**
 * 列表返回连续性：脏标记 + 可选滚动锚点。
 * 账号维度隔离由调用方在 key 前缀中带上 userId。
 */
export function useListState(storageKey) {
  const dirty = ref(true)
  const scrollTop = ref(0)

  function markDirty() {
    dirty.value = true
  }

  function markClean() {
    dirty.value = false
  }

  function saveScroll(top) {
    scrollTop.value = Number(top) || 0
    try {
      uni.setStorageSync(`${storageKey}:scroll`, scrollTop.value)
    } catch (_) {
      /* ignore */
    }
  }

  function restoreScroll() {
    try {
      const saved = uni.getStorageSync(`${storageKey}:scroll`)
      if (saved != null && saved !== '') {
        scrollTop.value = Number(saved) || 0
      }
    } catch (_) {
      /* ignore */
    }
    return scrollTop.value
  }

  function clearPersisted() {
    scrollTop.value = 0
    try {
      uni.removeStorageSync(`${storageKey}:scroll`)
    } catch (_) {
      /* ignore */
    }
  }

  return {
    dirty,
    scrollTop,
    markDirty,
    markClean,
    saveScroll,
    restoreScroll,
    clearPersisted,
  }
}

/** 跨页通知订单列表需要刷新（详情写操作后） */
const ORDERS_DIRTY_KEY = 'erp_orders_list_dirty'

export function markOrdersListDirty() {
  try {
    uni.setStorageSync(ORDERS_DIRTY_KEY, '1')
  } catch (_) {
    /* ignore */
  }
}

export function consumeOrdersListDirty() {
  try {
    const v = uni.getStorageSync(ORDERS_DIRTY_KEY)
    if (v === '1') {
      uni.removeStorageSync(ORDERS_DIRTY_KEY)
      return true
    }
  } catch (_) {
    /* ignore */
  }
  return false
}
