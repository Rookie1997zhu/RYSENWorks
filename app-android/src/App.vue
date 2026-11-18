<script>
import { startArrivalUnreadPolling, stopArrivalUnreadPolling } from './utils/arrivalUnread.js'
import { installPushClickHandler } from './utils/push.js'
import { isLoggedIn } from './stores/auth.js'
import { refreshApprovalTabBadge } from './utils/tabBar.js'
import { consumePendingNotificationNavigation } from './services/notificationNavigation.js'
import { registerPushSingleFlight } from './services/sessionLifecycle.js'

export default {
  onLaunch() {
    installPushClickHandler()
  },
  onShow() {
    refreshApprovalTabBadge()
    startArrivalUnreadPolling()
    if (isLoggedIn()) {
      registerPushSingleFlight().catch(() => {})
      consumePendingNotificationNavigation()
    }
  },
  onHide() {
    stopArrivalUnreadPolling()
  },
}
</script>

<style>
page {
  background-color: #f4f6f8;
  color: #222;
  font-family: "PingFang SC", "Helvetica Neue", sans-serif;
}
</style>
