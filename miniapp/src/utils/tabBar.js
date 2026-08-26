export function syncNotifyTabBadge(count) {
  const n = Number(count) || 0
  try {
    if (n > 0) {
      uni.setTabBarBadge({
        index: 1,
        text: n > 99 ? '99+' : String(n),
      })
    } else {
      uni.removeTabBarBadge({ index: 1 })
    }
  } catch (_) {
    /* ignore */
  }
}
