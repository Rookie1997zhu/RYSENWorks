import { ref } from 'vue'
import { arrivalUnreadApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const unreadCount = ref(0)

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
