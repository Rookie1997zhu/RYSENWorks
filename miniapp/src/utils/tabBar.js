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
