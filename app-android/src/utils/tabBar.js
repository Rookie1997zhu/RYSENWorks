import { ref } from 'vue'
import { approvalSummaryApi } from '../api/index.js'
import { tabIndexById } from '../config/navigation.js'
import { getUser } from '../stores/auth.js'

export const notifyUnreadCount = ref(0)

export function syncNotifyTabBadge(count) {
  notifyUnreadCount.value = Number(count) || 0
}

function setApprovalBadge(count) {
  const n = Number(count) || 0
  const index = tabIndexById('profile')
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

export async function refreshApprovalTabBadge() {
  const user = getUser()
  if (!user || (user.role !== 'admin' && user.role !== 'purchase')) {
    setApprovalBadge(0)
    return
  }
  try {
    const res = await approvalSummaryApi()
    setApprovalBadge(res.data?.todo_count)
  } catch (_) {
    /* ignore */
  }
}
