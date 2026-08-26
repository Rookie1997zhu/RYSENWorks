import { ElMessage } from 'element-plus'

const MIME_BY_EXT = {
  pdf: 'application/pdf',
  doc: 'application/msword',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  xls: 'application/vnd.ms-excel',
  xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  csv: 'text/csv',
  txt: 'text/plain',
  zip: 'application/zip',
  rar: 'application/vnd.rar',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  png: 'image/png',
  gif: 'image/gif',
  webp: 'image/webp',
  svg: 'image/svg+xml',
}

function extensionOf(filename) {
  const name = (filename || '').trim()
  const dot = name.lastIndexOf('.')
  if (dot <= 0 || dot === name.length - 1) return ''
  return name.slice(dot + 1).toLowerCase()
}

function buildSavePickerOptions(filename) {
  const suggestedName = filename || 'download'
  const ext = extensionOf(suggestedName)
  const mime = MIME_BY_EXT[ext]
  if (!mime) {
    return { suggestedName }
  }
  return {
    suggestedName,
    types: [
      {
        description: ext.toUpperCase(),
        accept: { [mime]: [`.${ext}`] },
      },
    ],
  }
}

function canUseNativeSavePicker() {
  return typeof window !== 'undefined' && typeof window.showSaveFilePicker === 'function'
}

async function saveBlobWithNativePicker(blob, filename) {
  const handle = await window.showSaveFilePicker(buildSavePickerOptions(filename))
  const writable = await handle.createWritable()
  await writable.write(blob)
  await writable.close()
}

function saveBlobWithLegacyDownload(blob, filename) {
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename || 'download'
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(objectUrl)
}

export async function downloadFile(url, filename) {
  if (!url) return
  try {
    const res = await fetch(url)
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const blob = await res.blob()

    if (canUseNativeSavePicker()) {
      try {
        await saveBlobWithNativePicker(blob, filename)
        return
      } catch (e) {
        if (e?.name === 'AbortError') return
        console.warn('native save picker failed, falling back to download link', e)
      }
    }

    saveBlobWithLegacyDownload(blob, filename)
  } catch (e) {
    if (e?.name === 'AbortError') return
    ElMessage.error(e?.message || 'download failed')
  }
}
