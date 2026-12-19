import { setNavTitle } from '../i18n/index.js'
import { TITLE_BAR_BG, TITLE_BAR_COLOR } from '../config/navigation.js'

export function useNativeTitleBar() {
  function setTitle(keyOrText, { raw = false } = {}) {
    if (raw) {
      uni.setNavigationBarTitle({ title: keyOrText })
      return
    }
    setNavTitle(keyOrText)
  }

  function setBarStyle({ frontColor = TITLE_BAR_COLOR, backgroundColor = TITLE_BAR_BG } = {}) {
    try {
      uni.setNavigationBarColor({
        frontColor: frontColor === '#FFFFFF' || frontColor === '#fff' ? '#ffffff' : '#000000',
        backgroundColor,
      })
    } catch (_) {
      /* ignore */
    }
  }

  return { setTitle, setBarStyle }
}
