<template>
  <div class="attachment-row">
    <div class="attachment-row-main">
      <el-image
        v-if="showThumb"
        :src="fileUrl"
        :preview-src-list="[fileUrl]"
        fit="cover"
        class="thumb-sm"
      />
      <FileKindBadge v-else :kind="fileKind" />
      <span class="file-name" :title="filename">
        <span class="file-stem">{{ fileParts.stem }}</span>
        <span v-if="fileParts.ext" class="file-ext">{{ fileParts.ext }}</span>
      </span>
      <el-tag v-if="conversionTag" size="small" :type="conversionTag.type">{{ conversionTag.label }}</el-tag>
      <el-tag v-if="reviewStatus" size="small" :type="statusType(reviewStatus)">{{ statusLabel }}</el-tag>
      <span v-if="metaText" class="muted meta-inline">{{ metaText }}</span>
    </div>
    <div v-if="!hideActions" class="attachment-row-actions">
      <el-button size="small" plain :disabled="conversionInProgress" @click="openPreview">
        {{ t('order.preview') }}
      </el-button>
      <el-button size="small" plain :loading="downloading" @click="onDownload">{{ t('order.download') }}</el-button>
      <slot name="actions" />
    </div>
    <p v-if="rejectReason" class="reject">{{ t('order.rejectReason') }}：{{ rejectReason }}</p>

    <el-dialog
      v-model="previewVisible"
      :title="filename"
      class="responsive-dialog preview-dialog"
      width="80%"
      destroy-on-close
      append-to-body
      @closed="resetPreview"
    >
      <div v-loading="previewLoading" class="preview-body">
        <img v-if="previewType === 'image'" :src="fileUrl" class="preview-image" alt="" />
        <template v-else-if="previewType === 'pdf'">
          <PdfViewer
            v-if="!previewFailed && !useIframeFallback"
            :url="pdfPreviewUrl"
            @ready="onPdfReady"
            @error="onPdfError"
          />
          <iframe
            v-else-if="useIframeFallback && !previewFailed"
            :src="pdfPreviewUrl"
            class="preview-iframe"
            title="preview"
            @load="onPdfIframeLoad"
          />
          <div v-if="previewFailed || previewSlow" class="preview-fallback">
            <p class="muted">{{ previewFailed ? t('order.previewFailed') : t('order.previewSlow') }}</p>
            <div class="preview-fallback-actions">
              <el-button size="small" @click="openPdfInNewTab">{{ t('order.openInNewTab') }}</el-button>
              <el-button size="small" type="primary" :loading="downloading" @click="onDownload">
                {{ t('order.download') }}
              </el-button>
            </div>
          </div>
        </template>
        <div v-else-if="previewType === 'document'" class="preview-document" v-html="previewHtml" />
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  buildDocumentPreviewHtml,
  canPreviewFile,
  fetchFileBuffer,
  getFileKind,
  isPdfFile,
  splitFileName,
} from '@/utils/filePreview'
import { triggerSignedAttachmentDownload } from '@/utils/fileDownload'
import FileKindBadge from '@/components/FileKindBadge.vue'

const PdfViewer = defineAsyncComponent(() => import('@/components/PdfViewer.vue'))

const props = defineProps({
  fileUrl: { type: String, required: true },
  previewPdfUrl: { type: String, default: '' },
  filename: { type: String, default: '' },
  isImage: { type: Boolean, default: false },
  showThumb: { type: Boolean, default: false },
  conversionStatus: { type: String, default: '' },
  reviewStatus: { type: String, default: '' },
  metaText: { type: String, default: '' },
  rejectReason: { type: String, default: '' },
  hideActions: { type: Boolean, default: false },
})

const { t } = useI18n()
const previewVisible = ref(false)
const previewLoading = ref(false)
const downloading = ref(false)
const previewType = ref(null)
const previewHtml = ref('')
const previewFailed = ref(false)
const previewSlow = ref(false)
const useIframeFallback = ref(false)
let previewSlowTimer = null

const fileKind = computed(() => getFileKind(props.filename, props.isImage))
const fileParts = computed(() => splitFileName(props.filename))
const isPdf = computed(() => isPdfFile(props.filename))
const pdfPreviewUrl = computed(() => {
  if (props.previewPdfUrl) return props.previewPdfUrl
  if (isPdf.value) return props.fileUrl
  return ''
})
const statusLabel = computed(() => (props.reviewStatus ? t(`order.${props.reviewStatus}`) : ''))
const conversionInProgress = computed(() =>
  ['pending', 'processing'].includes(props.conversionStatus),
)
const conversionTag = computed(() => {
  if (conversionInProgress.value) {
    return { type: 'warning', label: t('order.converting') }
  }
  if (props.conversionStatus === 'failed') {
    return { type: 'danger', label: t('order.convertFailed') }
  }
  return null
})

function statusType(s) {
  return { pending: 'warning', approved: 'success', rejected: 'danger', none: 'info' }[s] || 'info'
}

function clearPreviewSlowTimer() {
  if (previewSlowTimer) {
    clearTimeout(previewSlowTimer)
    previewSlowTimer = null
  }
}

function resetPreview() {
  previewType.value = null
  previewHtml.value = ''
  previewLoading.value = false
  previewFailed.value = false
  previewSlow.value = false
  useIframeFallback.value = false
  clearPreviewSlowTimer()
}

function onPdfReady() {
  clearPreviewSlowTimer()
  previewSlow.value = false
}

function onPdfError() {
  clearPreviewSlowTimer()
  useIframeFallback.value = true
  startPdfSlowWatch()
}

function onPdfIframeLoad() {
  clearPreviewSlowTimer()
  previewSlow.value = false
}

function startPdfSlowWatch() {
  clearPreviewSlowTimer()
  previewSlowTimer = setTimeout(() => {
    previewSlow.value = true
  }, 8000)
}

function openPdfInNewTab() {
  const url = pdfPreviewUrl.value || props.fileUrl
  if (url) window.open(url, '_blank', 'noopener')
}

async function openPreview() {
  if (conversionInProgress.value) {
    ElMessage.info(t('order.convertingWait'))
    return
  }
  if (!canPreviewFile(props.filename, props.isImage)) {
    ElMessage.warning(t('order.previewUnsupported'))
    return
  }

  resetPreview()
  previewVisible.value = true

  if (props.isImage) {
    previewType.value = 'image'
    return
  }
  if (pdfPreviewUrl.value) {
    previewType.value = 'pdf'
    startPdfSlowWatch()
    return
  }

  previewLoading.value = true
  try {
    const buffer = await fetchFileBuffer(props.fileUrl)
    previewHtml.value = await buildDocumentPreviewHtml(buffer, props.filename)
    previewType.value = 'document'
  } catch {
    previewVisible.value = false
    ElMessage.warning(t('order.previewUnsupported'))
  } finally {
    previewLoading.value = false
  }
}

async function onDownload() {
  if (downloading.value || !props.fileUrl) return
  downloading.value = true
  try {
    triggerSignedAttachmentDownload(props.fileUrl, props.filename)
  } finally {
    setTimeout(() => {
      downloading.value = false
    }, 300)
  }
}

defineExpose({
  openPreview,
  onDownload,
})
</script>

<style scoped>
.attachment-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  padding: 8px 0;
  border-bottom: 1px solid var(--erp-border);
}
.attachment-row:last-child {
  border-bottom: none;
}
.attachment-row-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
}
.attachment-row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-left: auto;
}
.file-name {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-word;
  line-height: 1.4;
  min-width: 0;
  max-width: 100%;
  flex: 1 1 160px;
  font-size: 14px;
  font-weight: 600;
  color: var(--erp-ink);
}
.file-stem {
  min-width: 0;
}
.file-ext {
  color: var(--erp-muted, #6b7280);
  font-weight: 600;
}
.thumb-sm {
  width: 40px;
  height: 40px;
  border-radius: 6px;
  flex-shrink: 0;
}
.meta-inline {
  font-size: 12px;
}
.reject {
  width: 100%;
  margin: 0;
  color: #b91c1c;
  font-size: 12px;
}
.preview-body {
  min-height: 200px;
}
.preview-image {
  display: block;
  max-width: 100%;
  max-height: calc(92vh - 140px);
  margin: 0 auto;
}
.preview-iframe {
  width: 100%;
  height: calc(92vh - 140px);
  border: none;
  border-radius: 8px;
  background: #f8fafc;
}
.preview-fallback {
  margin-top: 12px;
  padding: 12px;
  border: 1px dashed var(--erp-border);
  border-radius: 8px;
  background: #fafafa;
}
.preview-fallback-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.preview-document {
  max-height: calc(92vh - 140px);
  overflow: auto;
  padding: 4px;
  line-height: 1.6;
  color: var(--erp-ink);
}
.preview-document :deep(.sheet-block + .sheet-block) {
  margin-top: 20px;
}
.preview-document :deep(.sheet-title) {
  margin: 0 0 8px;
  font-size: 14px;
  font-weight: 600;
}
.preview-document :deep(table) {
  border-collapse: collapse;
  width: 100%;
  font-size: 13px;
}
.preview-document :deep(td),
.preview-document :deep(th) {
  border: 1px solid var(--erp-border);
  padding: 4px 8px;
  vertical-align: top;
}
.preview-document :deep(p) {
  margin: 0 0 8px;
}

@media (max-width: 768px) {
  .attachment-row-actions {
    margin-left: 0;
    width: 100%;
  }
  .file-name {
    max-width: 100%;
  }
}
</style>
