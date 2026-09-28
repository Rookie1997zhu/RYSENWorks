<script>
import { refreshApprovalTabBadge } from './utils/tabBar.js'

export default {
  onLaunch() {},
  onShow() {
    refreshApprovalTabBadge()
  },
  onHide() {},
}
</script>

<style>
page {
  background-color: #f4f6f8;
  color: #222;
  font-family: "PingFang SC", "Helvetica Neue", sans-serif;
}
</style>
