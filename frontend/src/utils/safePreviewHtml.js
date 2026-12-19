// 文档预览（Word / Excel 转出的 HTML）在插进页面前按白名单过一遍：文件内容是上传者可控的。
const TAGS = new Set(
  'P DIV SPAN H1 H2 H3 H4 H5 H6 STRONG B EM I U S SUP SUB BR HR A IMG UL OL LI TABLE THEAD TBODY TFOOT TR TD TH COLGROUP COL CAPTION BLOCKQUOTE PRE CODE'.split(' '),
)
const DROP_WITH_CONTENT = new Set('SCRIPT STYLE IFRAME OBJECT EMBED NOSCRIPT TEMPLATE SVG MATH TEXTAREA SELECT TITLE'.split(' '))
const ATTRS = new Set(['href', 'src', 'alt', 'title', 'colspan', 'rowspan', 'class', 'id'])

function safeUrl(value, image) {
  const compact = value.replace(/[\u0000- ]/g, '')
  const scheme = compact.match(/^([a-z][a-z0-9+.-]*):/i)?.[1]?.toLowerCase()
  if (!scheme) return true
  if (image) return /^data:image\/(png|jpe?g|gif|webp|bmp);base64,/i.test(compact) || ['http', 'https'].includes(scheme)
  return ['http', 'https', 'mailto', 'tel'].includes(scheme)
}

function clean(node) {
  for (const child of [...node.children]) {
    const tag = child.tagName.toUpperCase()
    if (DROP_WITH_CONTENT.has(tag)) {
      child.remove()
      continue
    }
    clean(child)
    if (!TAGS.has(tag)) {
      child.replaceWith(...child.childNodes)
      continue
    }
    for (const { name, value } of [...child.attributes]) {
      const unsafeUrl = (name === 'href' || name === 'src') && !safeUrl(value, name === 'src')
      if (!ATTRS.has(name) || unsafeUrl) child.removeAttribute(name)
    }
    // 文档内的锚点（脚注）留在当前页
    if (tag === 'A' && !child.getAttribute('href')?.startsWith('#')) {
      child.setAttribute('target', '_blank')
      child.setAttribute('rel', 'noopener noreferrer')
    }
  }
}

export function safePreviewHtml(html) {
  // DOMParser 出来的文档不加载资源、不执行脚本
  const doc = new DOMParser().parseFromString(String(html || ''), 'text/html')
  clean(doc.body)
  return doc.body.innerHTML
}
