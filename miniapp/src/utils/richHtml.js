import { API_BASE_URL } from '../config.js'

/** 阶段进度键（含完成态） */
export const STAGE_PROGRESS_KEYS = ['order', 'purchase', 'warehouse', 'production', 'shipping', 'done']

/**
 * 去掉 HTML 标签，供搜索匹配可见文字。
 * 小程序环境不能使用 document.createElement。
 */
export function stripHtml(html) {
  if (!html) return ''
  return String(html)
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&amp;/gi, '&')
    .replace(/\s+/g, ' ')
    .trim()
}

/**
 * 将相对 /media、/static 路径补成绝对 URL，供 rich-text 使用。
 */
export function normalizeRichHtml(html) {
  if (!html) return ''
  const base = API_BASE_URL.replace(/\/$/, '')
  return String(html)
    .replace(/(src|href)=(["'])\/(media|static)\//gi, `$1=$2${base}/$3/`)
    .replace(/(src|href)=(["'])(?!https?:|data:|\/\/)([^"']+)/gi, (match, attr, quote, path) => {
      if (path.startsWith('/')) {
        return `${attr}=${quote}${base}${path}${quote}`
      }
      return match
    })
}
