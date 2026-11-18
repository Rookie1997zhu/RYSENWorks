<script>
import { startArrivalUnreadPolling, stopArrivalUnreadPolling } from './utils/arrivalUnread.js'
import { installPushClickHandler, registerPushDevice } from './utils/push.js'
import { isLoggedIn } from './stores/auth.js'
import { refreshApprovalTabBadge } from './utils/tabBar.js'

export default {
  onLaunch() {
    installPushClickHandler()
  },
  onShow() {
    refreshApprovalTabBadge()
    startArrivalUnreadPolling()
    if (isLoggedIn()) {
      registerPushDevice().catch(() => {})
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
