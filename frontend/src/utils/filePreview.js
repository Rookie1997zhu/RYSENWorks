import { safePreviewHtml } from './safePreviewHtml'
const IMAGE_EXTS = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg', 'heic', 'tif', 'tiff'])

export function isPdfFile(filename) {
  return (filename || '').toLowerCase().endsWith('.pdf')
}

export function isWordFile(filename) {
  const name = (filename || '').toLowerCase()
  return name.endsWith('.docx') || name.endsWith('.doc')
}

export function isExcelFile(filename) {
  const name = (filename || '').toLowerCase()
  return name.endsWith('.xlsx') || name.endsWith('.xls') || name.endsWith('.csv')
}

export function isPptFile(filename) {
  const name = (filename || '').toLowerCase()
  return name.endsWith('.pptx') || name.endsWith('.ppt')
}

export function isZipFile(filename) {
  const name = (filename || '').toLowerCase()
  return name.endsWith('.zip') || name.endsWith('.rar') || name.endsWith('.7z')
}

export function isImageFileName(filename) {
  const ext = getFileExtension(filename)
  return IMAGE_EXTS.has(ext)
}

/** 返回不含点的小写扩展名；无扩展名时为空字符串 */
export function getFileExtension(filename) {
  const name = (filename || '').trim()
  const index = name.lastIndexOf('.')
  if (index <= 0 || index === name.length - 1) return ''
  return name.slice(index + 1).toLowerCase()
}

/** 拆成主名与带点扩展名，便于截断时保留后缀 */
export function splitFileName(filename) {
  const name = (filename || '').trim()
  const index = name.lastIndexOf('.')
  if (index <= 0 || index === name.length - 1) {
    return { stem: name, ext: '' }
  }
  return { stem: name.slice(0, index), ext: name.slice(index) }
}

/**
 * 稳定种类代码，供 i18n 与类型标识使用：
 * pdf | excel | word | ppt | zip | image | other
 */
export function getFileKind(filename, isImage = false) {
  if (isImage || isImageFileName(filename)) return 'image'
  if (isPdfFile(filename)) return 'pdf'
  if (isExcelFile(filename)) return 'excel'
  if (isWordFile(filename)) return 'word'
  if (isPptFile(filename)) return 'ppt'
  if (isZipFile(filename)) return 'zip'
  return 'other'
}

/** 类型徽标上的短标签（语言无关） */
export function getFileKindBadge(kind) {
  return (
    {
      pdf: 'PDF',
      excel: 'XLS',
      word: 'DOC',
      ppt: 'PPT',
      zip: 'ZIP',
      image: 'IMG',
      other: 'FILE',
    }[kind] || 'FILE'
  )
}

export function canPreviewFile(filename, isImage) {
  if (isImage) return true
  const name = (filename || '').toLowerCase()
  if (name.endsWith('.pdf')) return true
  if (name.endsWith('.docx')) return true
  if (name.endsWith('.xlsx') || name.endsWith('.xls') || name.endsWith('.csv')) return true
  return false
}

export async function fetchFileBuffer(url) {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return await res.arrayBuffer()
}

async function loadMammoth() {
  const mod = await import('mammoth')
  return mod.default || mod
}

async function loadXlsx() {
  return import('xlsx')
}

export async function buildWordPreviewHtml(arrayBuffer, filename) {
  const name = (filename || '').toLowerCase()
  if (name.endsWith('.doc') && !name.endsWith('.docx')) {
    throw new Error('legacy doc format')
  }
  const mammoth = await loadMammoth()
  const result = await mammoth.convertToHtml({ arrayBuffer })
  return result.value || '<p></p>'
}

export async function buildExcelPreviewHtml(arrayBuffer) {
  const XLSX = await loadXlsx()
  const workbook = XLSX.read(arrayBuffer, { type: 'array' })
  if (!workbook.SheetNames.length) return '<p></p>'
  return workbook.SheetNames
    .map((sheetName) => {
      const sheet = workbook.Sheets[sheetName]
      const tableHtml = XLSX.utils.sheet_to_html(sheet, { id: `sheet-${sheetName}` })
      return `<div class="sheet-block"><h4 class="sheet-title">${sheetName.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</h4>${tableHtml}</div>`
    })
    .join('')
}

export async function buildDocumentPreviewHtml(arrayBuffer, filename) {
  if (isWordFile(filename)) {
    return safePreviewHtml(await buildWordPreviewHtml(arrayBuffer, filename))
  }
  if (isExcelFile(filename)) {
    return safePreviewHtml(await buildExcelPreviewHtml(arrayBuffer))
  }
  throw new Error('unsupported format')
}
