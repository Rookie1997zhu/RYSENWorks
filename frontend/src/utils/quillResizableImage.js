const DEFAULT_WIDTH = '100%'
const MIN_PCT = 10
const MAX_PCT = 100

function normalizeWidth(width) {
  if (!width) return ''
  const raw = String(width).trim()
  if (!raw) return ''
  if (raw.endsWith('%')) return raw
  const num = Number.parseFloat(raw)
  if (Number.isFinite(num) && num > 0) {
    return raw.endsWith('px') ? raw : `${num}%`
  }
  return raw
}

function applyWidthStyle(node, width) {
  const w = normalizeWidth(width) || DEFAULT_WIDTH
  node.style.width = w
  node.style.height = 'auto'
  // 不写行内 max-width，交给页面 CSS（如留言区可限制为 50%）
  node.style.removeProperty('max-width')
}

/**
 * 必须用与 QuillEditor 相同的 Quill 构造器注册，
 * 否则构建产物里存在双副本时 blot 会挂到错误的全局 Registry。
 */
export function registerResizableImage(QuillCtor) {
  if (!QuillCtor) return
  if (QuillCtor.__erpResizableImageRegistered) return

  const BaseImage = QuillCtor.import('formats/image')

  class ResizableImage extends BaseImage {
    static blotName = 'image'

    static create(value) {
      const src = typeof value === 'string' ? value : value?.src
      const node = super.create(src || '')
      const width = typeof value === 'object' && value ? value.width : ''
      applyWidthStyle(node, width || DEFAULT_WIDTH)
      return node
    }

    static value(domNode) {
      const src = domNode.getAttribute('src')
      const width = normalizeWidth(domNode.style?.width || '') || DEFAULT_WIDTH
      return { src, width }
    }

    static formats(domNode) {
      const width = normalizeWidth(domNode.style?.width || '')
      return width ? { width } : {}
    }

    format(name, value) {
      if (name === 'width') {
        applyWidthStyle(this.domNode, value || DEFAULT_WIDTH)
        return
      }
      super.format(name, value)
    }
  }

  QuillCtor.register(ResizableImage, true)
  QuillCtor.__erpResizableImageRegistered = true
}

export function setImageWidthPercent(img, percent) {
  if (!img) return
  const pct = Math.min(MAX_PCT, Math.max(MIN_PCT, Math.round(percent)))
  applyWidthStyle(img, `${pct}%`)
}

export function getImageWidthPercent(img, editorWidth) {
  if (!img) return 100
  const styleW = img.style?.width || ''
  if (styleW.endsWith('%')) {
    const n = Number.parseFloat(styleW)
    if (Number.isFinite(n)) return n
  }
  const rect = img.getBoundingClientRect()
  if (editorWidth > 0 && rect.width > 0) {
    return Math.min(MAX_PCT, Math.max(MIN_PCT, (rect.width / editorWidth) * 100))
  }
  return 100
}

export const IMAGE_WIDTH_PRESETS = [25, 50, 75, 100]
export { MIN_PCT, MAX_PCT, DEFAULT_WIDTH }
