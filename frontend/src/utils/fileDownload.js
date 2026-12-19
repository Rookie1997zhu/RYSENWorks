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

async function saveBlobWithNativePicker(blob, filename) {
  const handle = await window.showSaveFilePicker(buildSavePickerOptions(filename))
  const writable = await handle.createWritable()
  await writable.write(blob)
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

/**
 * 已签名附件 / 文件夹归档专用：直接交给浏览器原生下载，避免 fetch + res.blob() 把整个响应缓冲进内存。
 */
export function triggerSignedAttachmentDownload(url, filename) {
  if (!url) return false
  triggerNativeDownload(url, filename)
  return true
}

/** 保存已经取到的内容；延后释放地址，给浏览器留出写文件的时间 */
export function saveBlob(blob, filename) {
  const objectUrl = URL.createObjectURL(blob)
  try {
    triggerNativeDownload(objectUrl, filename)
  } finally {
    setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000)
  }
}

export async function downloadFile(url, filename) {
  if (!url) return
  try {
    const sameOrigin = url.startsWith(window.location.origin) || url.startsWith('/')
    // Same-origin + download attribute keeps the original filename without re-fetch.
    if (sameOrigin && filename && !canUseNativeSavePicker()) {
      triggerNativeDownload(url, filename)
      return
    }

    const res = await fetch(url, { credentials: 'include' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const blob = await res.blob()

    if (canUseNativeSavePicker()) {
      try {
        await saveBlobWithNativePicker(blob, filename)
        return
      } catch (e) {
        if (e?.name === 'AbortError') return
        console.warn('native save picker failed, falling back to blob download', e)
      }
    }

    // Cross-origin URLs ignore <a download="...">; use a blob URL so the given name sticks.
    saveBlob(blob, filename)
  } catch (e) {
    if (e?.name === 'AbortError') return
    ElMessage.error(e?.message || i18n.global.t('common.downloadFailed'))
  }
}

export async function downloadByUrl(url, filename) {
  return downloadFile(url, filename)
}
