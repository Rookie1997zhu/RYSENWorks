import { ref } from 'vue'
import { arrivalUnreadApi } from '../api/index.js'
import { tabIndexById } from '../config/navigation.js'
import { getUser, isLoggedIn } from '../stores/auth.js'
import { isCustomer } from './permissions.js'

const INTERVAL_MS = 60000

export const arrivalUnreadCount = ref(0)
let timerId = null

function syncArrivalTabBadge(count) {
  const n = Number(count) || 0
  const index = tabIndexById('arrivals')
  if (index < 0) return
  try {
    if (n > 0) {
      uni.setTabBarBadge({
        index,
        text: n > 99 ? '99+' : String(n),
      })
    } else {
      uni.removeTabBarBadge({ index })
    }
  } catch (_) {
    /* ignore */
  }
}

function shouldPoll() {
  return isLoggedIn() && !isCustomer(getUser())
}

export async function refreshArrivalUnread() {
  if (!shouldPoll()) {
    arrivalUnreadCount.value = 0
    syncArrivalTabBadge(0)
    return 0
  }
  try {
    const res = await arrivalUnreadApi()
    const count = res.data?.unread || 0
    arrivalUnreadCount.value = count
    syncArrivalTabBadge(count)
    return count
  } catch {
    arrivalUnreadCount.value = 0
    syncArrivalTabBadge(0)
    return 0
  }
}

export function startArrivalUnreadPolling() {
  if (!shouldPoll()) {
    stopArrivalUnreadPolling()
    arrivalUnreadCount.value = 0
    syncArrivalTabBadge(0)
    return
  }
  refreshArrivalUnread()
  if (timerId == null) {
    timerId = setInterval(() => {
      refreshArrivalUnread()
    }, INTERVAL_MS)
  }
}

export function stopArrivalUnreadPolling() {
  if (timerId != null) {
    clearInterval(timerId)
    timerId = null
  }
}
