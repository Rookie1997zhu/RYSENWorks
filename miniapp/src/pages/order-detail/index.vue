<template>
  <view class="page">
    <view class="lang-bar">
      <text class="lang" @click="onToggleLang">{{ locale === 'ko-KR' ? t('common.langZh') : t('common.langKo') }}</text>
    </view>

    <view v-if="order" class="header">
      <text class="order-no">{{ order.order_no }}</text>
      <text class="name">{{ order.name || t('orders.unnamed') }}</text>
      <view class="meta">
        <text>{{ order.customer_detail?.name || '-' }}</text>
        <text>{{ stageLabel(order.current_stage) }}</text>
      </view>
      <text class="dates">
        {{ t('orderDetail.startDate') }} {{ order.start_date || '-' }}
        · {{ t('orderDetail.delivery') }} {{ order.delivery_date || '-' }}
      </text>
      <view v-if="isAdminUser" class="admin-actions">
        <button class="stage-btn ghost" size="mini" @click="onEditOrder">{{ t('common.edit') }}</button>
        <button
          class="stage-btn danger"
          size="mini"
          :loading="deleting"
          @click="onDeleteOrder"
        >
          {{ t('common.delete') }}
        </button>
      </view>
    </view>

    <view v-if="order" class="progress">
      <view
        v-for="key in stageKeys"
        :key="key"
        class="chip"
        :class="chipClass(key)"
      >
        <text class="mark">{{ stageMark(key) }}</text>
        <text>{{ stageLabel(key) }}</text>
      </view>
      <view v-if="showAdvanceBtn || showRollbackBtn" class="stage-actions">
        <button
          v-if="showAdvanceBtn"
          class="stage-btn primary"
          size="mini"
          :loading="advancing"
          :disabled="advancing || rollingBack"
          @click="onAdvance"
        >
          {{ t('orderDetail.advance') }}
        </button>
        <button
          v-if="showRollbackBtn"
          class="stage-btn ghost"
          size="mini"
          :loading="rollingBack"
          :disabled="advancing || rollingBack"
          @click="onRollback"
        >
          {{ t('orderDetail.rollback') }}
        </button>
      </view>
    </view>

    <view v-if="order && canViewAttachmentsSection" class="attachments">
      <view class="attachments-head">
        <text class="attachments-title">{{ t('attachments.title') }}</text>
        <view v-if="canUploadSelectedStage" class="upload-actions">
          <button
            class="upload-btn"
            size="mini"
            :loading="uploadingFile"
            :disabled="uploadingFile || uploadingImage"
            @click="onUploadFile"
          >
            {{ t('attachments.uploadFile') }}
          </button>
          <button
            class="upload-btn"
            size="mini"
            :loading="uploadingImage"
            :disabled="uploadingFile || uploadingImage"
            @click="onUploadImage"
          >
            {{ t('attachments.uploadImage') }}
          </button>
        </view>
      </view>

      <view class="stage-tabs">
        <view
          v-for="stage in viewableWorkStages"
          :key="stage"
          class="stage-tab"
          :class="{ active: selectedStage === stage }"
          @click="selectedStage = stage"
        >
          <text>{{ stageLabel(stage) }}</text>
          <text v-if="attachmentCount(stage) > 0" class="stage-count">{{ attachmentCount(stage) }}</text>
        </view>
      </view>

      <view v-if="loadingAttachments" class="empty">{{ t('common.loading') }}</view>
      <view v-else-if="!currentAttachments.length" class="empty">{{ t('attachments.empty') }}</view>
      <view
        v-for="item in currentAttachments"
        :key="item.id"
        class="attachment-row"
        @click="onPreviewAttachment(item)"
      >
        <view class="attachment-main">
          <text class="attachment-name">{{ item.original_name }}</text>
          <view class="attachment-meta">
            <text v-if="folderName(item.folder_id)" class="folder-tag">{{ folderName(item.folder_id) }}</text>
            <text>{{ item.uploaded_by_name || '-' }}</text>
            <text>{{ formatTime(item.created_at) }}</text>
          </view>
          <view v-if="item.review_status && item.review_status !== 'none'" class="review-row">
            <text class="review-badge" :class="item.review_status">{{ reviewLabel(item.review_status) }}</text>
            <text v-if="item.review_status === 'rejected' && item.reject_reason" class="reject-reason">
              {{ t('attachments.rejectReason') }}：{{ item.reject_reason }}
            </text>
          </view>
        </view>
      </view>
    </view>

    <view class="search-row">
      <input
        class="search-input"
        v-model="commentSearch"
        :placeholder="t('orderDetail.commentSearchPlaceholder')"
        confirm-type="search"
        @confirm="onCommentSearch"
      />
      <button class="search-btn" size="mini" @click="onCommentSearch">{{ t('common.search') }}</button>
    </view>

    <view class="comments">
      <view v-if="loadingComments" class="empty">{{ t('orderDetail.loadingComments') }}</view>
      <view v-else-if="!filteredComments.length" class="empty">
        {{ comments.length ? t('orderDetail.noSearchResults') : t('orderDetail.noComments') }}
      </view>
      <view v-for="c in filteredComments" :key="c.id" class="comment">
        <view class="comment-head">
          <view class="comment-head-left">
            <text class="author">{{ c.author_name || c.author }}</text>
            <text class="stage-tag">{{ stageLabel(c.stage) }}</text>
            <text class="time">{{ formatTime(c.created_at) }}</text>
          </view>
          <text
            class="translate-btn"
            :class="{ disabled: translationMap[c.id]?.loading }"
            @click="toggleTranslation(c)"
          >
            {{ translationMap[c.id]?.loading ? t('orderDetail.translating') : t('orderDetail.translate') }}
          </text>
        </view>
        <rich-text class="content" :nodes="normalizeRichHtml(c.content)" />
        <view v-if="translationMap[c.id]?.visible && translationMap[c.id]?.html" class="translation">
          <text class="translation-label">{{ t('orderDetail.translationLabel') }}</text>
          <rich-text class="content" :nodes="normalizeRichHtml(translationMap[c.id].html)" />
        </view>
      </view>
    </view>

    <view class="composer">
      <input
        class="input"
        v-model="draft"
        :placeholder="t('orderDetail.commentPlaceholder')"
        confirm-type="send"
        @confirm="sendComment"
      />
      <button class="send" size="mini" :loading="sending" @click="sendComment">{{ t('orderDetail.send') }}</button>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  commentTranslateApi,
  notificationReadOrderApi,
  orderCommentCreateApi,
  orderCommentsApi,
  orderDeleteApi,
  orderDetailApi,
  orderRichMediaUploadApi,
  orderStageAdvanceApi,
  orderStageRollbackApi,
  stageAttachmentListApi,
  stageAttachmentUploadApi,
  stageFolderListApi,
} from '../../api/index.js'
import { setNavTitle, toggleLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import {
  canOpenDoc,
  MAX_UPLOAD_BYTES,
  openDocumentFileType,
} from '../../utils/fileKind.js'
import {
  canRollback,
  canUploadOrAdvance,
  canViewAttachments,
  defaultAttachmentStage,
  isAdmin,
  REVIEW_REQUIRED_STAGES,
  viewableStages,
} from '../../utils/permissions.js'
import { normalizeRichHtml, STAGE_PROGRESS_KEYS, stripHtml } from '../../utils/richHtml.js'

const { t, locale } = useI18n()

const orderId = ref(null)
const order = ref(null)
const comments = ref([])
const loadingComments = ref(false)
const draft = ref('')
const sending = ref(false)
const commentSearch = ref('')
const commentSearchQuery = ref('')
const translationMap = ref({})
const stageKeys = STAGE_PROGRESS_KEYS
const currentUser = computed(() => getUser())
const viewableWorkStages = computed(() => viewableStages(currentUser.value))

const attachmentMap = ref({})
const folderNameMap = ref({})
const loadingAttachments = ref(false)
const selectedStage = ref('order')
const uploadingFile = ref(false)
const uploadingImage = ref(false)
const advancing = ref(false)
const rollingBack = ref(false)
const deleting = ref(false)

const userRole = computed(() => currentUser.value?.role || '')
const isAdminUser = computed(() => isAdmin(currentUser.value))

const canViewAttachmentsSection = computed(() => canViewAttachments(currentUser.value))

const showAdvanceBtn = computed(() => {
  const cur = order.value?.current_stage
  return cur && cur !== 'done' && canUploadOrAdvance(userRole.value, cur)
})

const showRollbackBtn = computed(() => {
  const cur = order.value?.current_stage
  return cur && canRollback(userRole.value, cur)
})

const canUploadSelectedStage = computed(() => canUploadOrAdvance(userRole.value, selectedStage.value))

const currentAttachments = computed(() => {
  const list = attachmentMap.value[selectedStage.value] || []
  return list.filter((item) => (item.display_zone || 'panel') === 'panel' && !item.is_image)
})

const filteredComments = computed(() => {
  const q = commentSearchQuery.value.trim().toLowerCase()
  if (!q) return comments.value
  return comments.value.filter((c) => {
    const text = stripHtml(c.content).toLowerCase()
    const author = (c.author_name || '').toLowerCase()
    return text.includes(q) || author.includes(q)
  })
})

function stageLabel(stage) {
  if (!stage) return '-'
  return t(`stages.${stage}`)
}

function stageIndex(s) {
  return stageKeys.indexOf(s)
}

function stageMark(s) {
  const cur = order.value?.current_stage
  if (s === 'done') {
    return cur === 'done' ? '✓' : '○'
  }
  if (cur === 'done' || stageIndex(cur) > stageIndex(s)) return '✓'
  if (cur === s) return '●'
  return '○'
}

function chipClass(s) {
  const cur = order.value?.current_stage
  return {
    current: cur === s,
    done: s === 'done' ? cur === 'done' : cur === 'done' || stageIndex(cur) > stageIndex(s),
  }
}

function attachmentCount(stage) {
  const list = attachmentMap.value[stage] || []
  return list.filter((item) => (item.display_zone || 'panel') === 'panel' && !item.is_image).length
}

function folderName(folderId) {
  if (!folderId) return ''
  return folderNameMap.value[folderId] || ''
}

function reviewLabel(status) {
  if (status === 'pending') return t('attachments.pendingReview')
  if (status === 'approved') return t('attachments.approved')
  if (status === 'rejected') return t('attachments.rejected')
  return status
}

function formatTime(iso) {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleString(locale.value === 'ko-KR' ? 'ko-KR' : 'zh-CN')
  } catch {
    return String(iso).replace('T', ' ').slice(0, 16)
  }
}

function onCommentSearch() {
  commentSearchQuery.value = commentSearch.value
}

function onToggleLang() {
  toggleLocale()
  setNavTitle('nav.orderDetail')
}

function commentStageForSend() {
  return defaultAttachmentStage(order.value?.current_stage)
}

function handleStageActionError(err) {
  if (err?.code === 'ORDER_ALREADY_DONE') {
    uni.showToast({ title: t('orderDetail.alreadyDone'), icon: 'none' })
  } else if (err?.code === 'ORDER_AT_FIRST_STAGE') {
    uni.showToast({ title: t('orderDetail.atFirstStage'), icon: 'none' })
  } else if (err?.code === 'AUTH_FORBIDDEN') {
    uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
  } else {
    uni.showToast({ title: (err && err.message) || t('common.requestFailed'), icon: 'none' })
  }
}

async function loadOrder() {
  const res = await orderDetailApi(orderId.value)
  order.value = res.data
  const preferred = defaultAttachmentStage(order.value?.current_stage)
  const allowed = viewableStages(currentUser.value)
  selectedStage.value = allowed.includes(preferred) ? preferred : (allowed[0] || preferred)
}

async function loadAttachments() {
  if (!canViewAttachmentsSection.value) return
  const stages = viewableStages(currentUser.value)
  if (!stages.length) return
  loadingAttachments.value = true
  try {
    const results = await Promise.allSettled(
      stages.map(async (stage) => {
        const [attRes, folderRes] = await Promise.all([
          stageAttachmentListApi(orderId.value, stage),
          stageFolderListApi(orderId.value, stage),
        ])
        return {
          stage,
          attachments: Array.isArray(attRes.data) ? attRes.data : [],
          folders: Array.isArray(folderRes.data) ? folderRes.data : [],
        }
      }),
    )
    const nextMap = {}
    const nextFolders = {}
    results.forEach((result) => {
      if (result.status !== 'fulfilled') return
      const { stage, attachments, folders } = result.value
      nextMap[stage] = attachments
      folders.forEach((folder) => {
        nextFolders[folder.id] = folder.name
      })
    })
    attachmentMap.value = nextMap
    folderNameMap.value = nextFolders
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loadingAttachments.value = false
  }
}

async function reloadStageAttachments(stage) {
  try {
    const res = await stageAttachmentListApi(orderId.value, stage)
    attachmentMap.value = {
      ...attachmentMap.value,
      [stage]: Array.isArray(res.data) ? res.data : [],
    }
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  }
}

async function loadComments() {
  loadingComments.value = true
  try {
    const res = await orderCommentsApi(orderId.value)
    const data = res.data
    comments.value = Array.isArray(data) ? data : data?.items || []
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('orderDetail.commentsLoadFailed'), icon: 'none' })
  } finally {
    loadingComments.value = false
  }
}

function downloadAndOpen(url, fileType) {
  return new Promise((resolve, reject) => {
    uni.downloadFile({
      url,
      success(res) {
        if (res.statusCode !== 200) {
          reject(new Error('download failed'))
          return
        }
        uni.openDocument({
          filePath: res.tempFilePath,
          fileType,
          showMenu: true,
          success: resolve,
          fail: reject,
        })
      },
      fail: reject,
    })
  })
}

async function onPreviewAttachment(item) {
  const conversionStatus = item.conversion_status
  if (conversionStatus === 'pending' || conversionStatus === 'processing') {
    uni.showToast({ title: t('attachments.converting'), icon: 'none' })
    return
  }

  try {
    if (conversionStatus === 'done' && item.preview_pdf_url) {
      await downloadAndOpen(item.preview_pdf_url, 'pdf')
      return
    }
    if (canOpenDoc(item.original_name) && item.file_url) {
      await downloadAndOpen(item.file_url, openDocumentFileType(item.original_name))
      return
    }
    uni.showToast({ title: t('attachments.previewUnsupported'), icon: 'none' })
  } catch {
    uni.showToast({ title: t('attachments.previewFailed'), icon: 'none' })
  }
}

function chooseMessageFile() {
  return new Promise((resolve, reject) => {
    uni.chooseMessageFile({
      count: 1,
      type: 'file',
      success: resolve,
      fail: reject,
    })
  })
}

function chooseImageFile() {
  return new Promise((resolve, reject) => {
    uni.chooseImage({
      count: 1,
      sizeType: ['compressed', 'original'],
      sourceType: ['album', 'camera'],
      success: resolve,
      fail: reject,
    })
  })
}

async function onUploadFile() {
  if (!canUploadSelectedStage.value) {
    uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    return
  }
  try {
    const pick = await chooseMessageFile()
    const file = pick.tempFiles?.[0]
    if (!file?.path) return
    if (file.size > MAX_UPLOAD_BYTES) {
      uni.showToast({ title: t('attachments.sizeExceeded'), icon: 'none' })
      return
    }
    uploadingFile.value = true
    uni.showLoading({ title: t('attachments.uploading'), mask: true })
    await stageAttachmentUploadApi(orderId.value, selectedStage.value, file.path, {
      displayZone: 'panel',
    })
    await reloadStageAttachments(selectedStage.value)
    uni.showToast({
      title: REVIEW_REQUIRED_STAGES.has(selectedStage.value)
        ? t('attachments.pendingReview')
        : t('attachments.uploadSuccess'),
      icon: 'none',
    })
  } catch (err) {
    if (err?.code === 'AUTH_FORBIDDEN') {
      uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    } else if (err?.errMsg || err?.code === 'NETWORK_ERROR') {
      uni.showToast({
        title: err.errMsg ? t('attachments.chooseFileFailed') : ((err && err.message) || t('attachments.uploadFailed')),
        icon: 'none',
      })
    } else {
      uni.showToast({ title: (err && err.message) || t('attachments.uploadFailed'), icon: 'none' })
    }
  } finally {
    uploadingFile.value = false
    uni.hideLoading()
  }
}

async function onUploadImage() {
  if (!canUploadSelectedStage.value) {
    uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    return
  }
  try {
    const pick = await chooseImageFile()
    const filePath = pick.tempFilePaths?.[0]
    if (!filePath) return
    uploadingImage.value = true
    uni.showLoading({ title: t('attachments.uploading'), mask: true })
    const uploadRes = await orderRichMediaUploadApi(orderId.value, filePath)
    const url = uploadRes.data?.url
    if (!url) {
      throw { message: t('attachments.uploadFailed') }
    }
    const content = `<img src="${url}" />`
    await orderCommentCreateApi(orderId.value, selectedStage.value, content)
    await loadComments()
    uni.showToast({ title: t('attachments.uploadSuccess'), icon: 'none' })
  } catch (err) {
    if (err?.code === 'AUTH_FORBIDDEN') {
      uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    } else if (err?.errMsg) {
      uni.showToast({ title: t('attachments.chooseImageFailed'), icon: 'none' })
    } else {
      uni.showToast({ title: (err && err.message) || t('attachments.uploadFailed'), icon: 'none' })
    }
  } finally {
    uploadingImage.value = false
    uni.hideLoading()
  }
}

function confirmAction(title) {
  return new Promise((resolve) => {
    uni.showModal({
      title,
      success(res) {
        resolve(Boolean(res.confirm))
      },
      fail() {
        resolve(false)
      },
    })
  })
}

async function onAdvance() {
  const okConfirm = await confirmAction(t('orderDetail.advanceConfirm'))
  if (!okConfirm) return
  advancing.value = true
  try {
    const res = await orderStageAdvanceApi(orderId.value)
    order.value = res.data
    selectedStage.value = defaultAttachmentStage(order.value?.current_stage)
    await loadAttachments()
    uni.showToast({ title: t('orderDetail.advanceSuccess'), icon: 'none' })
  } catch (err) {
    handleStageActionError(err)
  } finally {
    advancing.value = false
  }
}

async function onRollback() {
  const okConfirm = await confirmAction(t('orderDetail.rollbackConfirm'))
  if (!okConfirm) return
  rollingBack.value = true
  try {
    const res = await orderStageRollbackApi(orderId.value)
    order.value = res.data
    selectedStage.value = defaultAttachmentStage(order.value?.current_stage)
    await loadAttachments()
    uni.showToast({ title: t('orderDetail.rollbackSuccess'), icon: 'none' })
  } catch (err) {
    handleStageActionError(err)
  } finally {
    rollingBack.value = false
  }
}

function onEditOrder() {
  uni.navigateTo({ url: `/pages/order-form/index?mode=edit&id=${orderId.value}` })
}

function clearOrdersCache() {
  try {
    uni.removeStorageSync('cache:orders:page1')
  } catch {
    /* ignore */
  }
}

async function onDeleteOrder() {
  const no = order.value?.order_no || '-'
  const name = order.value?.name || t('orders.unnamed')
  const content = t('orderForm.deleteConfirmContent', { orderNo: no, name })
  const okConfirm = await new Promise((resolve) => {
    uni.showModal({
      title: t('orderForm.deleteConfirmTitle'),
      content,
      success(res) {
        resolve(Boolean(res.confirm))
      },
      fail() {
        resolve(false)
      },
    })
  })
  if (!okConfirm) return
  deleting.value = true
  try {
    await orderDeleteApi(orderId.value)
    clearOrdersCache()
    uni.showToast({ title: t('orderForm.deleteSuccess'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
  } catch (err) {
    uni.showToast({
      title: err?.code === 'AUTH_FORBIDDEN' ? t('common.noPermission') : (err?.message || t('common.requestFailed')),
      icon: 'none',
    })
  } finally {
    deleting.value = false
  }
}

async function toggleTranslation(item) {
  const id = item.id
  const existing = translationMap.value[id]

  if (existing?.visible) {
    translationMap.value = { ...translationMap.value, [id]: { ...existing, visible: false } }
    return
  }

  if (existing?.html) {
    translationMap.value = { ...translationMap.value, [id]: { ...existing, visible: true } }
    return
  }

  translationMap.value = {
    ...translationMap.value,
    [id]: { html: '', visible: true, loading: true },
  }
  try {
    const res = await commentTranslateApi(orderId.value, id, locale.value)
    translationMap.value = {
      ...translationMap.value,
      [id]: { html: res.data?.translated_html || '', visible: true, loading: false },
    }
  } catch (err) {
    const next = { ...translationMap.value }
    delete next[id]
    translationMap.value = next
    if (err?.code === 'GEMINI_NOT_CONFIGURED') {
      uni.showToast({ title: t('orderDetail.translationNotConfigured'), icon: 'none' })
    } else if (err?.code === 'GEMINI_RATE_LIMITED') {
      uni.showToast({ title: t('orderDetail.translationRateLimited'), icon: 'none' })
    } else {
      uni.showToast({ title: (err && err.message) || t('orderDetail.translationFailed'), icon: 'none' })
    }
  }
}

async function sendComment() {
  const content = draft.value.trim()
  if (!content) {
    uni.showToast({ title: t('orderDetail.needContent'), icon: 'none' })
    return
  }
  sending.value = true
  try {
    const res = await orderCommentCreateApi(orderId.value, commentStageForSend(), content)
    if (res.data) {
      comments.value = [...comments.value, res.data]
    } else {
      await loadComments()
    }
    draft.value = ''
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('orderDetail.sendFailed'), icon: 'none' })
  } finally {
    sending.value = false
  }
}

onLoad(async (query) => {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  setNavTitle('nav.orderDetail')
  translationMap.value = {}
  orderId.value = Number(query.id)
  if (!orderId.value) {
    uni.showToast({ title: t('orderDetail.missingOrderId'), icon: 'none' })
    return
  }
  try {
    await loadOrder()
    notificationReadOrderApi(orderId.value).catch(() => {})
    await Promise.all([loadComments(), loadAttachments()])
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  }
})

onShow(async () => {
  if (!orderId.value || !order.value) return
  try {
    await loadOrder()
  } catch {
    /* ignore refresh errors */
  }
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding-bottom: 140rpx;
  background: #f4f6f8;
  box-sizing: border-box;
}
.lang-bar {
  display: flex;
  justify-content: flex-end;
  padding: 12rpx 28rpx 0;
  background: #fff;
}
.lang {
  font-size: 26rpx;
  color: #1a3a4a;
}
.header {
  padding: 20rpx 32rpx 28rpx;
  background: #fff;
}
.order-no {
  font-size: 32rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.name {
  display: block;
  margin-top: 8rpx;
  font-size: 28rpx;
}
.meta {
  display: flex;
  justify-content: space-between;
  margin-top: 12rpx;
  font-size: 24rpx;
  color: #7a8a94;
}
.dates {
  display: block;
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #5a6f7a;
}
.progress {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx;
  padding: 20rpx 24rpx;
  background: #fff;
  border-top: 1px solid #eef;
  border-bottom: 1px solid #eef;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  padding: 10rpx 16rpx;
  border-radius: 999rpx;
  background: #f3f6f8;
  font-size: 22rpx;
  color: #667;
}
.chip.done {
  color: #2a6f7a;
  background: #e8f3f5;
}
.chip.current {
  color: #1a3a4a;
  background: #dce8ee;
  font-weight: 600;
}
.mark {
  font-size: 20rpx;
}
.stage-actions {
  width: 100%;
  display: flex;
  gap: 12rpx;
  margin-top: 8rpx;
}
.stage-btn.primary {
  background: #1a3a4a !important;
  color: #fff !important;
}
.stage-btn.ghost {
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.stage-btn.danger {
  background: #fceceb !important;
  color: #c45c4a !important;
}
.admin-actions {
  display: flex;
  gap: 12rpx;
  margin-top: 16rpx;
}
.attachments {
  margin: 16rpx 24rpx 0;
  padding: 24rpx;
  background: #fff;
  border-radius: 12rpx;
}
.attachments-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16rpx;
  margin-bottom: 16rpx;
}
.attachments-title {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.upload-actions {
  display: flex;
  gap: 8rpx;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.upload-btn {
  background: #1a3a4a !important;
  color: #fff !important;
}
.stage-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  margin-bottom: 16rpx;
}
.stage-tab {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  padding: 10rpx 16rpx;
  border-radius: 999rpx;
  background: #f3f6f8;
  font-size: 22rpx;
  color: #667;
}
.stage-tab.active {
  background: #dce8ee;
  color: #1a3a4a;
  font-weight: 600;
}
.stage-count {
  min-width: 28rpx;
  height: 28rpx;
  line-height: 28rpx;
  text-align: center;
  border-radius: 14rpx;
  background: #1a3a4a;
  color: #fff;
  font-size: 18rpx;
  padding: 0 8rpx;
}
.attachment-row {
  padding: 20rpx 0;
  border-top: 1px solid #eef;
}
.attachment-row:first-of-type {
  border-top: none;
}
.attachment-name {
  display: block;
  font-size: 26rpx;
  color: #1a3a4a;
  word-break: break-all;
}
.attachment-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx;
  margin-top: 8rpx;
  font-size: 22rpx;
  color: #889;
}
.folder-tag {
  color: #2a6f7a;
  background: #e8f3f5;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.review-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  align-items: center;
  margin-top: 10rpx;
}
.review-badge {
  font-size: 20rpx;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.review-badge.pending {
  color: #8a6d3b;
  background: #fff3cd;
}
.review-badge.approved {
  color: #2a6f7a;
  background: #e8f3f5;
}
.review-badge.rejected {
  color: #a94442;
  background: #f8d7da;
}
.reject-reason {
  font-size: 22rpx;
  color: #a94442;
}
.search-row {
  display: flex;
  gap: 12rpx;
  align-items: center;
  padding: 16rpx 24rpx 0;
}
.search-input {
  flex: 1;
  height: 68rpx;
  padding: 0 20rpx;
  background: #fff;
  border-radius: 12rpx;
  font-size: 26rpx;
}
.search-btn {
  background: #1a3a4a !important;
  color: #fff !important;
}
.comments {
  padding: 24rpx 28rpx;
}
.comment {
  background: #fff;
  border-radius: 12rpx;
  padding: 24rpx;
  margin-bottom: 16rpx;
}
.comment-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 12rpx;
  gap: 16rpx;
}
.comment-head-left {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  align-items: center;
}
.author {
  font-size: 26rpx;
  color: #1a3a4a;
  font-weight: 500;
}
.stage-tag {
  font-size: 20rpx;
  color: #2a6f7a;
  background: #e8f3f5;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.time {
  font-size: 22rpx;
  color: #99a;
}
.translate-btn {
  font-size: 24rpx;
  color: #1a6f8a;
  flex-shrink: 0;
}
.translate-btn.disabled {
  opacity: 0.5;
}
.content {
  font-size: 28rpx;
  color: #333;
  line-height: 1.5;
  word-break: break-word;
}
.translation {
  margin-top: 16rpx;
  padding-left: 16rpx;
  border-left: 6rpx solid #b7d7e3;
}
.translation-label {
  display: block;
  margin-bottom: 8rpx;
  font-size: 22rpx;
  color: #5a6f7a;
}
.empty {
  text-align: center;
  padding: 48rpx;
  color: #99a;
  font-size: 28rpx;
}
.composer {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  gap: 16rpx;
  padding: 16rpx 24rpx calc(16rpx + env(safe-area-inset-bottom));
  background: #fff;
  border-top: 1px solid #e8ebef;
}
.input {
  flex: 1;
  height: 72rpx;
  padding: 0 20rpx;
  background: #f3f6f8;
  border-radius: 12rpx;
  font-size: 28rpx;
}
.send {
  background: #1a3a4a !important;
  color: #fff !important;
}
</style>
