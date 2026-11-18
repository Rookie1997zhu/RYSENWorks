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

function apiBase() {
  return API_BASE_URL.replace(/\/$/, '')
}

/** 将相对路径补成绝对 URL。 */
export function absolutizeUrl(url) {
  if (!url) return ''
  const src = String(url).trim()
  if (!src) return ''
  if (/^(https?:|data:|\/\/)/i.test(src)) return src
  const base = apiBase()
  if (src.startsWith('/')) return `${base}${src}`
  return src
}

/**
 * 将相对 /media、/static 路径补成绝对 URL，供 rich-text 使用。
 */
export function normalizeRichHtml(html) {
  if (!html) return ''
  const base = apiBase()
  return String(html)
    .replace(/(src|href)=(["'])\/(media|static)\//gi, `$1=$2${base}/$3/`)
    .replace(/(src|href)=(["'])(?!https?:|data:|\/\/)([^"']+)/gi, (match, attr, quote, path) => {
      if (path.startsWith('/')) {
        return `${attr}=${quote}${base}${path}${quote}`
      }
      return match
    })
}

/**
 * 从 HTML 中抽出 img src，并补全相对路径（先 normalize 再提取更稳妥）。
 */
export function extractImageSrcs(html) {
  if (!html) return []
  const normalized = normalizeRichHtml(html)
  const srcs = []
  const re = /<img[^>]+src=["']([^"']+)["']/gi
  let m
  while ((m = re.exec(normalized)) !== null) {
    const src = absolutizeUrl(m[1])
    if (src) srcs.push(src)
  }
  return srcs
}
