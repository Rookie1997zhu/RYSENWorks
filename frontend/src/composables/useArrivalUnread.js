import { ref } from 'vue'
import { arrivalUnreadApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const INTERVAL_MS = 60000

const unreadCount = ref(0)
let timerId = null
let listening = false

export function useArrivalUnread() {
  return { unreadCount }
}

export async function refreshArrivalUnread() {
  const auth = useAuthStore()
  if (!auth.isLoggedIn || auth.isCustomer) {
    unreadCount.value = 0
    return
  }
  try {
    const res = await arrivalUnreadApi()
    unreadCount.value = res.data?.unread || 0
  } catch {
    unreadCount.value = 0
  }
}

function onVisibilityChange() {
  if (typeof document !== 'undefined' && document.hidden) return
  refreshArrivalUnread()
}

export function startArrivalUnreadPolling() {
  refreshArrivalUnread()
  if (timerId == null) {
    timerId = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return
      refreshArrivalUnread()
    }, INTERVAL_MS)
  }
  if (!listening && typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', onVisibilityChange)
    listening = true
  }
}

export function stopArrivalUnreadPolling() {
  if (timerId != null) {
    clearInterval(timerId)
    timerId = null
  }
  if (listening && typeof document !== 'undefined') {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    listening = false
  }
  unreadCount.value = 0
}
