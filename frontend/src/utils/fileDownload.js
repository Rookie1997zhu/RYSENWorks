import { ElMessage } from 'element-plus'
import i18n from '@/i18n'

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

async function saveStreamWithNativePicker(response, filename) {
  const handle = await window.showSaveFilePicker(buildSavePickerOptions(filename))
  const writable = await handle.createWritable()
  if (response.body) {
    const reader = response.body.getReader()
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      await writable.write(value)
    }
  } else {
    await writable.write(await response.blob())
  }
  await writable.close()
}

function triggerNativeDownload(url, filename) {
  const link = document.createElement('a')
  link.href = url
  if (filename) link.download = filename
  link.rel = 'noopener'
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}

export async function downloadFile(url, filename) {
  if (!url) return
  try {
    const sameOrigin = url.startsWith(window.location.origin) || url.startsWith('/')
    if (sameOrigin && !canUseNativeSavePicker()) {
      triggerNativeDownload(url, filename)
      return
    }

    const res = await fetch(url, { credentials: 'include' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)

    if (canUseNativeSavePicker()) {
      try {
        await saveStreamWithNativePicker(res, filename)
        return
      } catch (e) {
        if (e?.name === 'AbortError') return
        console.warn('native save picker failed, falling back to direct download', e)
      }
    }

    triggerNativeDownload(url, filename)
  } catch (e) {
    if (e?.name === 'AbortError') return
    ElMessage.error(e?.message || i18n.global.t('common.downloadFailed'))
  }
}

export async function downloadByUrl(url, filename) {
  return downloadFile(url, filename)
}
