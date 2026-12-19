import { createI18n } from 'vue-i18n'
import zhBase from './zh-CN'
import koBase from './ko-KR'
import zhConsole from './console.zh-CN'
import koConsole from './console.ko-KR'
import zhAdminChatbot from './adminChatbot.zh-CN'
import koAdminChatbot from './adminChatbot.ko-KR'
import zhAccounting from './accounting.zh-CN'
import koAccounting from './accounting.ko-KR'
import zhAnnouncement from './announcement.zh-CN'
import koAnnouncement from './announcement.ko-KR'

const zh = { ...zhBase, console: zhConsole, adminChatbot: zhAdminChatbot, accounting: zhAccounting, announcement: zhAnnouncement }
const ko = { ...koBase, console: koConsole, adminChatbot: koAdminChatbot, accounting: koAccounting, announcement: koAnnouncement }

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
