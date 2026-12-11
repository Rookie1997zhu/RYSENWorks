<template>
  <section class="panel-inner file-tree-section" :class="{ 'in-dialog': inDialog }">
    <div class="section-head">
      <h3 v-if="!inDialog">{{ t('order.filesOnly') }}</h3>
      <div class="folder-toolbar" :class="{ 'toolbar-only': inDialog }">
        <el-button
          v-if="canDownloadFolder"
          size="small"
          :loading="isFolderPreparing(currentFolderId)"
          :disabled="isFolderPreparing(currentFolderId)"
          @click="downloadCurrentFolder"
        >
          {{ currentFolderDownloadLabel }}
        </el-button>
        <el-button v-if="currentFolderId != null" size="small" @click="goUp">
          {{ t('order.goUp') }}
        </el-button>
        <el-button v-if="canManageFolders" size="small" @click="openCreateFolder(currentFolderId)">
          {{ t('order.newFolder') }}
        </el-button>
      </div>
    </div>

    <nav class="breadcrumb" aria-label="breadcrumb">
      <button
        type="button"
        class="crumb"
        :class="{ current: currentFolderId == null }"
        @click="enterFolder(null)"
      >
        {{ t('order.rootFolder') }}
      </button>
      <template v-for="crumb in breadcrumb" :key="crumb.id">
        <span class="crumb-sep">/</span>
        <button
          type="button"
          class="crumb"
          :class="{ current: currentFolderId === crumb.id }"
          @click="enterFolder(crumb.id)"
        >
          {{ crumb.name }}
        </button>
      </template>
    </nav>

    <div
      v-if="canUpload"
      class="drop-zone"
      :class="{ 'is-dragover': fileZoneDragOver }"
      @dragenter.prevent.capture="onFileZoneDragEnter"
      @dragover.prevent.capture="onFileZoneDragOver"
      @dragleave.prevent.capture="onFileZoneDragLeave"
      @drop.prevent.capture="onPanelFileDrop"
    >
      <p class="drop-hint">
        {{ t('order.dropHint') }}
        <span class="upload-target">· {{ t('order.uploadTo') }}：{{ currentFolderLabel }}</span>
      </p>
      <el-upload
        multiple
        :drag="false"
        :show-file-list="false"
        :http-request="uploadPanelFile"
        accept="*/*"
        :disabled="fileUploading || folderUploading"
      >
        <el-button :loading="fileUploading" :disabled="fileUploading || folderUploading">{{ t('order.uploadFile') }}</el-button>
      </el-upload>
      <el-button :disabled="fileUploading || folderUploading" :loading="folderUploading" @click="triggerFolderInput">
        {{ t('order.uploadFolder') }}
      </el-button>
      <input
        ref="folderInputRef"
        type="file"
        class="folder-input"
        webkitdirectory
        multiple
        @change="onFolderInputChange"
      />
    </div>

    <div v-if="fileUploading || folderUploading" class="upload-progress" role="status" aria-live="polite">
      <div class="upload-progress-head">
        <span class="upload-progress-label">{{ uploadStatusText }}</span>
        <span class="upload-progress-percent">{{ uploadProgress }}%</span>
        <el-button size="small" @click="cancelUpload">{{ t('common.cancel') }}</el-button>
      </div>
      <el-progress :percentage="uploadProgress" :stroke-width="10" :show-text="false" />
    </div>

    <EmptyState
      v-if="!currentFolders.length && !currentFiles.length"
      :text="t('order.noFilesOnly')"
    />
    <div v-else class="explorer-table">
      <div class="explorer-header">
        <span class="col-name">{{ t('order.colName') }}</span>
        <span class="col-type">{{ t('order.colType') }}</span>
        <span class="col-size">{{ t('order.colSize') }}</span>
        <span class="col-time">{{ t('order.colModified') }}</span>
        <span class="col-actions">{{ t('common.actions') }}</span>
      </div>

      <div
        v-for="folder in currentFolders"
        :key="'folder-' + folder.id"
        class="explorer-row folder-row"
        @dblclick="enterFolder(folder.id)"
      >
        <button type="button" class="col-name name-btn" @click="enterFolder(folder.id)">
          <span class="folder-icon" aria-hidden="true">📁</span>
          <span class="name-text">{{ folder.name }}</span>
        </button>
        <span class="col-type muted">{{ t('order.typeFolder') }}</span>
        <span class="col-size muted">—</span>
        <span class="col-time muted">{{ formatTime(folder.updated_at || folder.created_at) }}</span>
        <div class="col-actions">
          <el-button
            v-if="canDownloadFolder"
            size="small"
            text
            :loading="isFolderPreparing(folder.id)"
            :disabled="isFolderPreparing(folder.id)"
            @click.stop="downloadFolder(folder)"
          >
            {{ folderDownloadLabel(folder.id) }}
          </el-button>
          <template v-if="canManageFolders">
            <el-button size="small" text @click.stop="openCreateFolder(folder.id)">
              {{ t('order.newSubfolder') }}
            </el-button>
            <el-button size="small" text @click.stop="openRenameFolder(folder)">
              {{ t('order.renameFolder') }}
            </el-button>
            <el-button
              size="small"
              text
              type="danger"
              :loading="deletingFolderId === folder.id"
              :disabled="deletingFolderId != null || deletingFileId != null"
              @click.stop="removeFolder(folder)"
            >
              {{ t('order.deleteFolder') }}
            </el-button>
          </template>
        </div>
      </div>

      <div v-for="f in currentFiles" :key="'file-' + f.id" class="explorer-row file-row">
        <div class="col-name file-name-cell">
          <AttachmentFileRow
            :ref="(el) => setFileRowRef(f.id, el)"
            :file-url="f.file_url"
            :preview-pdf-url="f.preview_pdf_url"
            :filename="f.original_name"
            :is-image="!!f.is_image"
            :show-thumb="!!f.is_image"
            :conversion-status="f.conversion_status"
            :review-status="f.review_status"
            :meta-text="metaOf(f)"
            :reject-reason="f.review_status === 'rejected' ? f.reject_reason : ''"
            hide-actions
          />
        </div>
        <span class="col-type">
          <FileKindBadge v-bind="fileKindProps(f)" show-label />
        </span>
        <span class="col-size muted">{{ formatFileSizeMb(f.file_size) }}</span>
        <span class="col-time muted">{{ formatTime(f.created_at) }}</span>
        <div class="col-actions">
          <el-button
            size="small"
            plain
            :disabled="['pending', 'processing'].includes(f.conversion_status)"
            @click="previewFile(f.id)"
          >
            {{ t('order.preview') }}
          </el-button>
          <el-button size="small" plain @click="downloadFileRow(f.id)">
            {{ t('order.download') }}
          </el-button>
          <template v-if="canReview && f.review_status === 'pending'">
            <el-button size="small" type="success" @click="onReview(f.id, 'approve')">
              {{ t('order.approve') }}
            </el-button>
            <el-button size="small" type="danger" @click="openReject(f)">
              {{ t('order.reject') }}
            </el-button>
          </template>
          <el-button v-if="canUpload" size="small" plain @click="openMoveFile(f)">
            {{ t('order.moveFile') }}
          </el-button>
          <el-button
            v-if="auth.canDeleteAttachment(f)"
            size="small"
            type="danger"
            plain
            :loading="deletingFileId === f.id"
            :disabled="deletingFileId != null || deletingFolderId != null"
            @click="removeFile(f)"
          >
            {{ t('order.deleteFile') }}
          </el-button>
        </div>
      </div>
    </div>

    <el-dialog v-model="folderDialogVisible" :title="folderDialogTitle" width="420px" append-to-body>
      <el-input
        v-model="folderNameInput"
        maxlength="100"
        :placeholder="t('order.folderNamePlaceholder')"
        @keyup.enter="confirmFolderDialog"
      />
      <template #footer>
        <el-button @click="folderDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="folderSaving" @click="confirmFolderDialog">
          {{ t('common.confirm') }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="moveVisible" :title="t('order.moveFile')" width="420px" append-to-body>
      <el-select
        v-model="moveTargetFolderId"
        clearable
        style="width: 100%"
        :placeholder="t('order.rootFolder')"
      >
        <el-option :label="t('order.rootFolder')" :value="null" />
        <el-option v-for="opt in folderOptions" :key="opt.id" :label="opt.label" :value="opt.id" />
      </el-select>
      <template #footer>
        <el-button @click="moveVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="moving" @click="confirmMoveFile">
          {{ t('common.confirm') }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rejectVisible" :title="t('order.rejectReason')" width="420px" append-to-body>
      <el-input v-model="rejectReason" type="textarea" :rows="3" />
      <template #footer>
        <el-button @click="rejectVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="danger" @click="confirmReject">{{ t('common.rejectConfirm') }}</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'
import {
  stageAttachmentDeleteApi,
  stageAttachmentMoveApi,
  stageAttachmentsApi,
  stageFolderArchiveIssueApi,
  stageFolderCreateApi,
  stageFolderDeleteApi,
  stageFoldersApi,
  stageFolderUpdateApi,
  stageReviewApi,
  stageUploadApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import AttachmentFileRow from '@/components/AttachmentFileRow.vue'
import EmptyState from '@/components/EmptyState.vue'
import FileKindBadge from '@/components/FileKindBadge.vue'
import { triggerSignedAttachmentDownload } from '@/utils/fileDownload'
import { getFileKind } from '@/utils/filePreview'
import { collectDropFileEntries, segmentsFromRelativePath } from '@/utils/folderUpload'
import { formatDateTime } from '@/utils/formatDateTime'
import { registerPoll, unregisterPoll } from '@/utils/pollScheduler'

const props = defineProps({
  orderId: { type: [Number, String], required: true },
  stage: { type: String, required: true },
  canReview: { type: Boolean, default: false },
  inDialog: { type: Boolean, default: false },
  /** 为 true 时允许上传/管文件夹（样品看板等非阶段角色场景） */
  forceUpload: { type: Boolean, default: false },
})

const emit = defineEmits(['changed', 'loaded'])

const { t, locale } = useI18n()
const auth = useAuthStore()

const attachments = ref([])
const folders = ref([])
const currentFolderId = ref(null)
const fileZoneDragOver = ref(false)
let fileZoneDragDepth = 0

const folderDialogVisible = ref(false)
const folderDialogMode = ref('create')
const folderParentId = ref(null)
const folderEditId = ref(null)
const folderNameInput = ref('')
const folderSaving = ref(false)

const moveVisible = ref(false)
const moveTargetFolderId = ref(null)
const moveFileTarget = ref(null)
const moving = ref(false)

const rejectVisible = ref(false)
const rejectReason = ref('')
const rejectTarget = ref(null)
const folderInputRef = ref(null)
const folderUploading = ref(false)
const fileUploading = ref(false)
const uploadProgress = ref(0)
const uploadFileName = ref('')
const folderUploadCurrent = ref(0)
const folderUploadTotal = ref(0)
const fileUploadCurrent = ref(0)
const fileUploadTotal = ref(0)
let pendingUploadFiles = []
let pendingUploadFlushTimer = null
let uploadAbortController = null
let uploadCancelRequested = false
const folderDownloadState = ref({})
const folderDownloadTimers = new Map()
const fileRowRefs = new Map()

function setFileRowRef(fileId, el) {
  if (el) fileRowRefs.set(fileId, el)
  else fileRowRefs.delete(fileId)
}

function previewFile(fileId) {
  fileRowRefs.get(fileId)?.openPreview?.()
}

function downloadFileRow(fileId) {
  fileRowRefs.get(fileId)?.onDownload?.()
}

function folderDownloadKey(folderId) {
  return folderId === null || folderId === undefined ? 'root' : String(folderId)
}

function isFolderPreparing(folderId) {
  return folderDownloadState.value[folderDownloadKey(folderId)] === 'preparing'
}

function setFolderDownloadState(folderId, state) {
  const key = folderDownloadKey(folderId)
  const existingTimer = folderDownloadTimers.get(key)
  if (existingTimer) {
    clearTimeout(existingTimer)
    folderDownloadTimers.delete(key)
  }
  if (!state) {
    const next = { ...folderDownloadState.value }
    delete next[key]
    folderDownloadState.value = next
    return
  }
  folderDownloadState.value = { ...folderDownloadState.value, [key]: state }
  if (state === 'started' || state === 'failed') {
    const timer = setTimeout(() => {
      folderDownloadTimers.delete(key)
      const next = { ...folderDownloadState.value }
      if (next[key] === state) {
        delete next[key]
        folderDownloadState.value = next
      }
    }, 3000)
    folderDownloadTimers.set(key, timer)
  }
}
const deletingFileId = ref(null)
const deletingFolderId = ref(null)

const CONVERSION_POLL_MAX_TIMES = 20

const canUpload = computed(
  () => props.forceUpload || auth.canUploadOrAdvance(props.stage),
)
const canManageFolders = computed(() => canUpload.value)
const canDownloadFolder = computed(() => auth.canViewStageFiles(props.stage))
const canReview = computed(() => props.canReview)

const currentFolderDownloadLabel = computed(() => {
  const state = folderDownloadState.value[folderDownloadKey(currentFolderId.value)]
  if (state === 'preparing') return t('order.folderDownloadPreparing')
  if (state === 'started') return t('order.folderDownloadStarted')
  return t('order.downloadCurrentFolder')
})

function folderDownloadLabel(folderId) {
  const state = folderDownloadState.value[folderDownloadKey(folderId)]
  if (state === 'preparing') return t('order.folderDownloadPreparing')
  if (state === 'started') return t('order.folderDownloadStarted')
  return t('order.downloadFolder')
}

async function issueFolderArchive(folderId) {
  const res = await stageFolderArchiveIssueApi(props.orderId, props.stage, folderId)
  return res.data?.url
}

async function startFolderDownload(folderId, filenameHint) {
  if (isFolderPreparing(folderId)) return
  setFolderDownloadState(folderId, 'preparing')
  try {
    const url = await issueFolderArchive(folderId)
    if (!url) throw new Error(t('order.folderDownloadFailed'))
    const ok = triggerSignedAttachmentDownload(url, `${filenameHint || 'folder'}.zip`)
    if (!ok) throw new Error(t('order.folderDownloadFailed'))
    setFolderDownloadState(folderId, 'started')
    ElMessage.success(t('order.folderDownloadStarted'))
  } catch (e) {
    setFolderDownloadState(folderId, 'failed')
    ElMessage.error(e?.message || t('order.folderDownloadFailed'))
  }
}

async function downloadCurrentFolder() {
  const label = currentFolderLabel.value.replace(/[\\/:*?"<>|]/g, '_')
  await startFolderDownload(currentFolderId.value, label)
}

async function downloadFolder(folder) {
  await startFolderDownload(folder.id, folder.name)
}

const panelFiles = computed(() =>
  attachments.value.filter((f) => (f.display_zone || 'panel') === 'panel'),
)

const currentFolders = computed(() =>
  folders.value
    .filter((f) => f.parent_id === currentFolderId.value)
    .slice()
    .sort((a, b) => String(a.name).localeCompare(String(b.name))),
)

const currentFiles = computed(() =>
  panelFiles.value
    .filter((f) => f.folder_id === currentFolderId.value)
    .slice()
    .sort((a, b) => String(a.original_name || '').localeCompare(String(b.original_name || ''))),
)

const breadcrumb = computed(() => {
  const chain = []
  let id = currentFolderId.value
  const guard = new Set()
  while (id != null && !guard.has(id)) {
    guard.add(id)
    const folder = folders.value.find((f) => f.id === id)
    if (!folder) break
    chain.unshift({ id: folder.id, name: folder.name })
    id = folder.parent_id
  }
  return chain
})

const currentFolderLabel = computed(() => {
  if (currentFolderId.value == null) return t('order.rootFolder')
  const folder = folders.value.find((f) => f.id === currentFolderId.value)
  return folder?.name || t('order.rootFolder')
})

const folderOptions = computed(() => {
  const options = []
  const childrenOf = (parentId) =>
    folders.value
      .filter((f) => f.parent_id === parentId)
      .slice()
      .sort((a, b) => String(a.name).localeCompare(String(b.name)))

  function walk(parentId, prefix) {
    for (const folder of childrenOf(parentId)) {
      options.push({ id: folder.id, label: `${prefix}${folder.name}` })
      walk(folder.id, `${prefix}${folder.name} / `)
    }
  }
  walk(null, '')
  return options
})

const folderDialogTitle = computed(() =>
  folderDialogMode.value === 'rename' ? t('order.renameFolder') : t('order.newFolder'),
)

const uploadStatusText = computed(() => {
  if (folderUploading.value) {
    return t('order.uploadingFolderItem', {
      current: folderUploadCurrent.value,
      total: folderUploadTotal.value,
      name: uploadFileName.value || '…',
    })
  }
  if (fileUploading.value) {
    if (fileUploadTotal.value > 1) {
      return t('order.uploadingFileItem', {
        current: fileUploadCurrent.value,
        total: fileUploadTotal.value,
        name: uploadFileName.value || '…',
      })
    }
    return t('order.uploadingFileNamed', { name: uploadFileName.value || '…' })
  }
  return ''
})

function updateUploadProgressFromEvent(completedCount, totalCount, event) {
  if (!totalCount) return
  if (!event?.total) return
  const fileRatio = event.loaded / event.total
  uploadProgress.value = Math.min(
    100,
    Math.round(((completedCount + fileRatio) / totalCount) * 100),
  )
}

function formatTime(value) {
  return formatDateTime(value, locale.value)
}

function formatFileSizeMb(bytes) {
  if (bytes == null || bytes === '' || Number(bytes) <= 0) return '—'
  const mb = Number(bytes) / (1024 * 1024)
  if (!Number.isFinite(mb)) return '—'
  const digits = mb >= 10 ? 1 : 2
  return `${mb.toFixed(digits)} MB`
}

function fileKindProps(file) {
  const kind = getFileKind(file?.original_name, !!file?.is_image)
  return { kind, label: t(`order.fileKinds.${kind}`) }
}

function metaOf(f) {
  return `${f.uploaded_by_name || ''} · ${formatTime(f.created_at)}`
}

function countSubtree(folderId) {
  const childFolderIds = []
  const queue = [folderId]
  while (queue.length) {
    const id = queue.shift()
    for (const folder of folders.value) {
      if (folder.parent_id === id) {
        childFolderIds.push(folder.id)
        queue.push(folder.id)
      }
    }
  }
  const allIds = new Set([folderId, ...childFolderIds])
  const fileCount = panelFiles.value.filter((f) => allIds.has(f.folder_id)).length
  return { folderCount: childFolderIds.length, fileCount }
}

function buildSummary() {
  return {
    folderCount: folders.value.length,
    fileCount: panelFiles.value.length,
  }
}

function emitSummary() {
  emit('loaded', buildSummary())
}

async function load({ notifyChange = false } = {}) {
  const [a, f] = await Promise.all([
    stageAttachmentsApi(props.orderId, props.stage),
    stageFoldersApi(props.orderId, props.stage),
  ])
  attachments.value = a.data || []
  folders.value = f.data || []
  const valid = new Set(folders.value.map((x) => x.id))
  if (currentFolderId.value != null && !valid.has(currentFolderId.value)) {
    currentFolderId.value = null
  }
  emitSummary()
  // 仅真实增删改后通知上层；纯加载（打开弹窗/轮询）不发 changed，避免订单列表整表刷新
  if (notifyChange) {
    emit('changed', { summary: buildSummary() })
  }
  scheduleConversionPoll()
}

function hasPendingConversion() {
  return attachments.value.some((item) =>
    ['pending', 'processing'].includes(item.conversion_status),
  )
}

function stageConvPollKey() {
  return `stage-conv:${props.orderId}:${props.stage}`
}

function stopConversionPoll() {
  unregisterPoll(stageConvPollKey())
}

function scheduleConversionPoll() {
  if (!hasPendingConversion()) {
    stopConversionPoll()
    return
  }
  registerPoll(
    stageConvPollKey(),
    async () => {
      try {
        const a = await stageAttachmentsApi(props.orderId, props.stage)
        attachments.value = a.data || []
        emitSummary()
      } catch {
        /* keep previous list; stop after max attempts */
      }
      if (!hasPendingConversion()) stopConversionPoll()
    },
    { maxTicks: CONVERSION_POLL_MAX_TIMES },
  )
}

function enterFolder(id) {
  currentFolderId.value = id
}

function goUp() {
  if (currentFolderId.value == null) return
  const folder = folders.value.find((f) => f.id === currentFolderId.value)
  currentFolderId.value = folder?.parent_id ?? null
}

function folderCacheKey(parentId, name) {
  return `${parentId == null ? 'root' : parentId}/${name}`
}

async function ensureFolderPath(segments, rootParentId, cache) {
  let parentId = rootParentId
  for (const segment of segments) {
    const key = folderCacheKey(parentId, segment)
    if (cache.has(key)) {
      parentId = cache.get(key)
      continue
    }
    const existing = folders.value.find(
      (folder) => folder.parent_id === parentId && folder.name === segment,
    )
    if (existing) {
      cache.set(key, existing.id)
      parentId = existing.id
      continue
    }
    const payload = { name: segment }
    if (parentId != null) payload.parent_id = parentId
    const res = await stageFolderCreateApi(props.orderId, props.stage, payload)
    const created = res.data
    folders.value.push(created)
    cache.set(key, created.id)
    parentId = created.id
  }
  return parentId
}

function triggerFolderInput() {
  if (!canUpload.value) {
    warnNoUploadPermission()
    return
  }
  folderInputRef.value?.click()
}

async function onFolderInputChange(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!files.length) return
  await uploadFilesWithPaths(
    files.map((file) => ({
      file,
      relativePath: file.webkitRelativePath || file.name,
    })),
  )
}

function isUploadCanceledError(error) {
  return (
    uploadCancelRequested
    || axios.isCancel(error)
    || error?.code === 'ERR_CANCELED'
    || error?.name === 'CanceledError'
    || error?.name === 'AbortError'
  )
}

function beginUploadAbort() {
  uploadCancelRequested = false
  uploadAbortController?.abort()
  uploadAbortController = new AbortController()
  return uploadAbortController.signal
}

function endUploadAbort() {
  uploadAbortController = null
  uploadCancelRequested = false
}

function cancelUpload() {
  if (!fileUploading.value && !folderUploading.value) return
  uploadCancelRequested = true
  uploadAbortController?.abort()
}

function notifyUploadCanceled(uploaded) {
  if (uploaded > 0) {
    ElMessage.info(t('order.uploadCancelledWithCount', { n: uploaded }))
  } else {
    ElMessage.info(t('order.uploadCancelled'))
  }
}

async function uploadFilesWithPaths(entries) {
  if (!entries.length) return
  if (!canUpload.value) {
    warnNoUploadPermission()
    return
  }
  if (fileUploading.value || folderUploading.value) return
  const queue = entries
  const signal = beginUploadAbort()
  folderUploading.value = true
  uploadProgress.value = 0
  folderUploadTotal.value = queue.length
  folderUploadCurrent.value = 0
  uploadFileName.value = queue[0].file.name
  let uploaded = 0
  let canceled = false
  try {
    const cache = new Map()
    for (let index = 0; index < queue.length; index += 1) {
      if (uploadCancelRequested || signal.aborted) {
        canceled = true
        break
      }
      const entry = queue[index]
      const file = entry.file
      folderUploadCurrent.value = index + 1
      uploadFileName.value = file.name
      const { segments } = segmentsFromRelativePath(entry.relativePath)
      const folderId = await ensureFolderPath(segments, currentFolderId.value, cache)
      if (uploadCancelRequested || signal.aborted) {
        canceled = true
        break
      }
      await stageUploadApi(
        props.orderId,
        props.stage,
        file,
        'panel',
        folderId,
        (event) => updateUploadProgressFromEvent(index, queue.length, event),
        signal,
      )
      uploaded += 1
      uploadProgress.value = Math.min(100, Math.round((uploaded / queue.length) * 100))
    }
    await load({ notifyChange: true })
    if (canceled || uploadCancelRequested) {
      notifyUploadCanceled(uploaded)
    } else if (uploaded > 0) {
      ElMessage.success(t('order.uploadFolderSuccess'))
    }
  } catch (e) {
    try {
      await load({ notifyChange: true })
    } catch {
      /* ignore */
    }
    if (isUploadCanceledError(e)) {
      notifyUploadCanceled(uploaded)
    } else {
      ElMessage.error(e?.message || t('common.error'))
    }
  } finally {
    folderUploading.value = false
    uploadProgress.value = 0
    uploadFileName.value = ''
    folderUploadCurrent.value = 0
    folderUploadTotal.value = 0
    endUploadAbort()
  }
}

function openCreateFolder(parentId) {
  folderDialogMode.value = 'create'
  folderParentId.value = parentId
  folderEditId.value = null
  folderNameInput.value = ''
  folderDialogVisible.value = true
}

function openRenameFolder(folder) {
  folderDialogMode.value = 'rename'
  folderEditId.value = folder.id
  folderParentId.value = folder.parent_id
  folderNameInput.value = folder.name
  folderDialogVisible.value = true
}

async function confirmFolderDialog() {
  const name = folderNameInput.value.trim()
  if (!name) {
    ElMessage.warning(t('order.folderNameRequired'))
    return
  }
  folderSaving.value = true
  try {
    if (folderDialogMode.value === 'rename') {
      await stageFolderUpdateApi(props.orderId, props.stage, folderEditId.value, { name })
    } else {
      const payload = { name }
      if (folderParentId.value != null) payload.parent_id = folderParentId.value
      await stageFolderCreateApi(props.orderId, props.stage, payload)
    }
    folderDialogVisible.value = false
    await load({ notifyChange: true })
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    folderSaving.value = false
  }
}

async function removeFolder(folder) {
  if (deletingFolderId.value != null || deletingFileId.value != null) return
  const { folderCount, fileCount } = countSubtree(folder.id)
  try {
    await ElMessageBox.confirm(
      t('order.deleteFolderConfirm', {
        name: folder.name,
        folders: folderCount,
        files: fileCount,
      }),
      t('order.deleteFolder'),
      {
        type: 'warning',
        confirmButtonText: t('common.confirm'),
        cancelButtonText: t('common.cancel'),
      },
    )
    deletingFolderId.value = folder.id
    await stageFolderDeleteApi(props.orderId, props.stage, folder.id)
    if (
      currentFolderId.value === folder.id
      || breadcrumb.value.some((c) => c.id === folder.id)
    ) {
      currentFolderId.value = folder.parent_id ?? null
    }
    await load({ notifyChange: true })
    ElMessage.success(t('order.deleteFolderSuccess'))
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(e?.message || t('common.error'))
  } finally {
    deletingFolderId.value = null
  }
}

async function uploadFilesBatch(files) {
  const queue = (files || []).filter(Boolean)
  if (!queue.length) return
  if (!canUpload.value) {
    warnNoUploadPermission()
    return
  }
  if (fileUploading.value || folderUploading.value) return
  const signal = beginUploadAbort()
  fileUploading.value = true
  uploadProgress.value = 0
  fileUploadTotal.value = queue.length
  fileUploadCurrent.value = 0
  uploadFileName.value = queue[0].name
  let uploaded = 0
  let canceled = false
  try {
    for (let index = 0; index < queue.length; index += 1) {
      if (uploadCancelRequested || signal.aborted) {
        canceled = true
        break
      }
      const file = queue[index]
      fileUploadCurrent.value = index + 1
      uploadFileName.value = file.name
      await stageUploadApi(
        props.orderId,
        props.stage,
        file,
        'panel',
        currentFolderId.value,
        (event) => updateUploadProgressFromEvent(index, queue.length, event),
        signal,
      )
      uploaded += 1
      uploadProgress.value = Math.min(100, Math.round((uploaded / queue.length) * 100))
    }
    await load({ notifyChange: true })
    if (canceled || uploadCancelRequested) {
      notifyUploadCanceled(uploaded)
    } else if (uploaded === 1) {
      ElMessage.success(t('order.uploadFileSuccess'))
    } else if (uploaded > 1) {
      ElMessage.success(t('order.uploadFilesSuccess', { n: uploaded }))
    }
  } catch (e) {
    try {
      await load({ notifyChange: true })
    } catch {
      /* ignore reload failure */
    }
    if (isUploadCanceledError(e)) {
      notifyUploadCanceled(uploaded)
    } else {
      ElMessage.error(e?.message || t('common.error'))
    }
  } finally {
    fileUploading.value = false
    uploadProgress.value = 0
    uploadFileName.value = ''
    fileUploadCurrent.value = 0
    fileUploadTotal.value = 0
    endUploadAbort()
  }
}

function uploadPanelFile(option) {
  const file = option?.file
  if (!file) return
  pendingUploadFiles.push(file)
  if (pendingUploadFlushTimer != null) return
  pendingUploadFlushTimer = setTimeout(() => {
    pendingUploadFlushTimer = null
    const batch = pendingUploadFiles
    pendingUploadFiles = []
    uploadFilesBatch(batch)
  }, 0)
}

function warnNoUploadPermission() {
  ElMessage.warning(t('order.uploadNoPermission'))
}

function onFileZoneDragEnter() {
  if (!canUpload.value) return
  fileZoneDragDepth += 1
  fileZoneDragOver.value = true
}

function onFileZoneDragOver() {
  if (!canUpload.value) return
  fileZoneDragOver.value = true
}

function onFileZoneDragLeave() {
  fileZoneDragDepth = Math.max(0, fileZoneDragDepth - 1)
  if (fileZoneDragDepth === 0) fileZoneDragOver.value = false
}

async function onPanelFileDrop(event) {
  if (!canUpload.value) {
    warnNoUploadPermission()
    return
  }
  fileZoneDragDepth = 0
  fileZoneDragOver.value = false
  if (fileUploading.value || folderUploading.value) {
    ElMessage.warning(t('order.uploadBusy'))
    return
  }
  const entries = await collectDropFileEntries(event.dataTransfer)
  if (!entries.length) return
  const hasNested = entries.some((entry) => entry.relativePath.includes('/'))
  if (hasNested) {
    await uploadFilesWithPaths(entries)
    return
  }
  await uploadFilesBatch(entries.map((entry) => entry.file))
}

async function onReview(id, action, reason = '') {
  try {
    await stageReviewApi(props.orderId, props.stage, id, {
      action,
      reject_reason: reason,
    })
    await load({ notifyChange: true })
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

function openReject(f) {
  rejectTarget.value = f
  rejectReason.value = ''
  rejectVisible.value = true
}

async function confirmReject() {
  if (!rejectReason.value.trim()) {
    ElMessage.warning(t('order.rejectReasonRequired'))
    return
  }
  await onReview(rejectTarget.value.id, 'reject', rejectReason.value.trim())
  rejectVisible.value = false
}

async function removeFile(f) {
  if (deletingFileId.value != null || deletingFolderId.value != null) return
  try {
    await ElMessageBox.confirm(f.original_name, t('order.deleteFile'))
    deletingFileId.value = f.id
    await stageAttachmentDeleteApi(props.orderId, props.stage, f.id)
    await load({ notifyChange: true })
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(e?.message || t('common.error'))
  } finally {
    deletingFileId.value = null
  }
}

function openMoveFile(f) {
  moveFileTarget.value = f
  moveTargetFolderId.value = f.folder_id ?? null
  moveVisible.value = true
}

async function confirmMoveFile() {
  if (!moveFileTarget.value) return
  moving.value = true
  try {
    await stageAttachmentMoveApi(
      props.orderId,
      props.stage,
      moveFileTarget.value.id,
      moveTargetFolderId.value,
    )
    moveVisible.value = false
    await load({ notifyChange: true })
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    moving.value = false
  }
}

watch(
  () => [props.orderId, props.stage],
  () => {
    stopConversionPoll()
    currentFolderId.value = null
    load()
  },
  { immediate: true },
)

onUnmounted(() => {
  stopConversionPoll()
})

defineExpose({ reload: load })
</script>

<style scoped>
.file-tree-section.in-dialog {
  border-top: 0;
  padding-top: 0;
}
.section-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.section-head h3 {
  margin: 0;
  font-size: 16px;
}
.folder-toolbar {
  margin-left: auto;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.folder-toolbar.toolbar-only {
  margin-left: 0;
  width: 100%;
  justify-content: flex-end;
}
.breadcrumb {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin-bottom: 12px;
  font-size: 13px;
}
.crumb {
  border: 0;
  background: transparent;
  color: var(--erp-accent, #0f766e);
  cursor: pointer;
  padding: 2px 4px;
  border-radius: 4px;
}
.crumb.current {
  color: var(--erp-ink, #1f2933);
  font-weight: 600;
  cursor: default;
}
.crumb:not(.current):hover {
  background: #f1f5f9;
}
.crumb-sep {
  color: var(--erp-muted, #6b7280);
}
.folder-input {
  display: none;
}
.drop-zone {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
  margin-bottom: 12px;
  padding: 12px 14px;
  border: 1px dashed var(--erp-border, #e5e7eb);
  border-radius: 10px;
  background: #fafafa;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.drop-zone.is-dragover {
  border-color: var(--erp-accent, #0f766e);
  background: var(--erp-accent-soft, #ccfbf1);
}
.drop-hint {
  margin: 0;
  color: var(--erp-muted, #6b7280);
  font-size: 13px;
}
.upload-target {
  color: var(--erp-ink, #1f2933);
}
.upload-progress {
  margin-bottom: 12px;
  padding: 12px 14px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 10px;
  background: #fff;
}
.upload-progress-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
  font-size: 13px;
}
.upload-progress-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--erp-ink, #1f2933);
}
.upload-progress-percent {
  flex-shrink: 0;
  font-variant-numeric: tabular-nums;
  color: var(--erp-muted, #6b7280);
}
.explorer-table {
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 10px;
  overflow-x: auto;
}
.explorer-header,
.explorer-row {
  display: grid;
  grid-template-columns: minmax(160px, 1.8fr) minmax(72px, 0.55fr) 72px 138px minmax(168px, 1.35fr);
  gap: 8px;
  align-items: center;
  padding: 8px 12px;
  min-width: 720px;
}
.col-type {
  min-width: 0;
}
.col-size {
  min-width: 0;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.col-time {
  min-width: 0;
  white-space: nowrap;
}
.file-name-cell :deep(.attachment-row) {
  border-bottom: none;
  padding: 0;
}
.file-name-cell :deep(.attachment-row-main) {
  flex: 1 1 100%;
  width: 100%;
}
.file-name-cell :deep(.file-name) {
  max-width: none;
}
.explorer-header {
  background: #f8fafc;
  font-size: 12px;
  color: var(--erp-muted, #6b7280);
  border-bottom: 1px solid var(--erp-border, #e5e7eb);
}
.explorer-row {
  border-bottom: 1px solid #f1f5f9;
}
.explorer-row:last-child {
  border-bottom: 0;
}
.explorer-row.folder-row:hover {
  background: #f8fafc;
}
.name-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: 0;
  background: transparent;
  cursor: pointer;
  padding: 0;
  text-align: left;
  color: var(--erp-ink, #1f2933);
  min-width: 0;
}
.name-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 600;
}
.folder-icon {
  flex-shrink: 0;
}
.file-name-cell {
  min-width: 0;
}
.col-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  justify-content: flex-end;
  min-width: 0;
  align-items: center;
}
.col-actions :deep(.el-button) {
  margin: 0;
  white-space: nowrap;
}
.muted {
  color: var(--erp-muted, #6b7280);
}

@media (max-width: 720px) {
  .explorer-header {
    display: none;
  }
  .explorer-row {
    grid-template-columns: 1fr;
    gap: 4px;
  }
  .col-type,
  .col-time {
    font-size: 12px;
  }
  .col-actions {
    justify-content: flex-start;
  }
}
</style>
