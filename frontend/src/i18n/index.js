import { createI18n } from 'vue-i18n'
import zh from './zh-CN'
import ko from './ko-KR'

const saved = localStorage.getItem('erp_locale')
const locale = saved === 'ko-KR' || saved === 'zh-CN' ? saved : 'zh-CN'

const i18n = createI18n({
  legacy: false,
  locale,
  fallbackLocale: 'zh-CN',
  messages: {
    'zh-CN': zh,
    'ko-KR': ko,
  },
})

export function setLocale(next) {
  i18n.global.locale.value = next
  localStorage.setItem('erp_locale', next)
}

export default i18n
