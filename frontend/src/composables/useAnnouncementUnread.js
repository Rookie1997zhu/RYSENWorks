import { ref } from 'vue'
import { announcementUnreadApi } from '@/api/announcements'

const unreadCount = ref(0)

async function refresh() {
  try {
    unreadCount.value = (await announcementUnreadApi()).data.unread || 0
  } catch {
    unreadCount.value = 0
  }
}

export function useAnnouncementUnread() {
  return { unreadCount, refresh }
}
