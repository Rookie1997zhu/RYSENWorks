const OPEN_DOC_EXTS = new Set(['doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'pdf'])

export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024

export function extOf(name) {
  if (!name) return ''
  const idx = String(name).lastIndexOf('.')
  if (idx < 0) return ''
  return String(name).slice(idx + 1).toLowerCase()
}

export function canOpenDoc(name) {
  return OPEN_DOC_EXTS.has(extOf(name))
}

export function openDocumentFileType(name) {
  const ext = extOf(name)
  return ext || undefined
}

export function isImageName(name) {
  const ext = extOf(name)
  return ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp'].includes(ext)
}
