import { approvalSummaryApi } from '../api/index.js'
import { getUser } from '../stores/auth.js'

const APPROVAL_TAB_INDEX = 4

export function syncNotifyTabBadge(count) {
  const n = Number(count) || 0
  try {
    if (n > 0) {
      uni.setTabBarBadge({
        index: 3,
        text: n > 99 ? '99+' : String(n),
      })
    } else {
      uni.removeTabBarBadge({ index: 3 })
    }
  } catch (_) {
    /* ignore */
  }
}

function setApprovalBadge(count) {
  const n = Number(count) || 0
  try {
    if (n > 0) {
      uni.setTabBarBadge({
        index: APPROVAL_TAB_INDEX,
        text: n > 99 ? '99+' : String(n),
      })
    } else {
      uni.removeTabBarBadge({ index: APPROVAL_TAB_INDEX })
    }
  } catch (_) {
    /* ignore */
  }
}

export async function refreshApprovalTabBadge() {
  const user = getUser()
  if (!user || user.role !== 'admin') {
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
