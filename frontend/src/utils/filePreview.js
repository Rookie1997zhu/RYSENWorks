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
      return `<div class="sheet-block"><h4 class="sheet-title">${sheetName}</h4>${tableHtml}</div>`
    })
    .join('')
}

export async function buildDocumentPreviewHtml(arrayBuffer, filename) {
  if (isWordFile(filename)) {
    return buildWordPreviewHtml(arrayBuffer, filename)
  }
  if (isExcelFile(filename)) {
    return buildExcelPreviewHtml(arrayBuffer)
  }
  throw new Error('unsupported format')
}
