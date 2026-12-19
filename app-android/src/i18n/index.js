import { createI18n } from 'vue-i18n'
import { TAB_DESTINATIONS } from '../config/navigation.js'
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

// 小程序打包用的 vue-i18n 去掉了文案编译，{count} 会原样显示。这里在取出文案后补上替换。
const translate = i18n.global.t.bind(i18n.global)
i18n.global.t = (key, arg1, arg2) => {
  const text = translate(key, arg1, arg2)
  const params = arg1 && typeof arg1 === 'object' && !Array.isArray(arg1) ? arg1 : null
  if (typeof text !== 'string' || !params) return text
  return text.replace(/\{(\w+)\}/g, (token, name) => {
    if (!Object.prototype.hasOwnProperty.call(params, name) || params[name] == null) return token
    return String(params[name])
  })
}

export function syncTabBarLocale() {
  try {
    const t = i18n.global.t
    TAB_DESTINATIONS.forEach((item) => {
      uni.setTabBarItem({
        index: item.index,
        text: t(item.textKey),
        iconPath: item.iconPath,
        selectedIconPath: item.selectedIconPath,
      })
    })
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
