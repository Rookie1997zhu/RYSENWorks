import { createI18n } from 'vue-i18n'
import zh from './zh-CN'
import ko from './ko-KR'

const LOCALE_KEY = 'erp_locale'

function readStoredLocale() {
  try {
    const saved = uni.getStorageSync(LOCALE_KEY)
    if (saved === 'ko-KR' || saved === 'zh-CN') return saved
  } catch (_) {
    /* ignore */
  }
  return 'zh-CN'
}

const i18n = createI18n({
  legacy: false,
  locale: readStoredLocale(),
  fallbackLocale: 'zh-CN',
  messages: {
    'zh-CN': zh,
    'ko-KR': ko,
  },
})

export function syncTabBarLocale() {
  try {
    const t = i18n.global.t
    uni.setTabBarItem({ index: 0, text: t('tabBar.orders') })
    uni.setTabBarItem({ index: 1, text: t('tabBar.schedule') })
    uni.setTabBarItem({ index: 2, text: t('tabBar.inventory') })
    uni.setTabBarItem({ index: 3, text: t('tabBar.notifications') })
    uni.setTabBarItem({ index: 4, text: t('tabBar.profile') })
  } catch (_) {
    /* ignore */
  }
}

export function setLocale(next) {
  if (next !== 'zh-CN' && next !== 'ko-KR') return
  i18n.global.locale.value = next
  try {
    uni.setStorageSync(LOCALE_KEY, next)
  } catch (_) {
    /* ignore */
  }
  syncTabBarLocale()
}

export function toggleLocale() {
  const next = i18n.global.locale.value === 'ko-KR' ? 'zh-CN' : 'ko-KR'
  setLocale(next)
  return next
}

export function setNavTitle(key) {
  uni.setNavigationBarTitle({
    title: i18n.global.t(key),
  })
}

export default i18n
