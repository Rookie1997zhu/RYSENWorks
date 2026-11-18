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
      <view v-if="canEditOrder || canDeleteOrder" class="admin-actions">
        <button v-if="canEditOrder" class="stage-btn ghost" size="mini" @click="onEditOrder">{{ t('common.edit') }}</button>
        <button
          v-if="canDeleteOrder"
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

    <OrderArrivalBlock v-if="order && !isCustomerUser" :order-no="order.order_no" />

    <view
      v-if="order && showBomEntry"
      class="bom-entry"
      @click="openBomList"
    >
      <text class="bom-entry-title">{{ t('bom.listTitle') }}</text>
      <text class="bom-entry-arrow">›</text>
    </view>

    <view v-if="order" class="image-section">
      <text class="image-section-title">{{ t('orderDetail.images') }}</text>
      <view v-if="imageHtmlNormalized" class="image-body">
        <rich-text class="image-rich" :nodes="imageHtmlNormalized" />
        <scroll-view v-if="imageSrcs.length" scroll-x class="image-thumbs" enable-flex>
          <image
            v-for="(src, idx) in imageSrcs"
            :key="src + '-' + idx"
            class="image-thumb"
            :src="src"
            mode="aspectFill"
            @click="onPreviewImages(idx)"
          />
        </scroll-view>
      </view>
      <view v-else class="image-empty">{{ t('orderDetail.noImages') }}</view>
    </view>

    <view v-if="order && canViewAttachmentsSection" class="attachments">
      <view class="attachments-head">
        <text class="attachments-title">{{ t('attachments.title') }}</text>
        <view v-if="canUploadSelectedStage" class="upload-actions">
          <button
            class="upload-btn"
            size="mini"
            :disabled="uploadingFile || uploadingImage || folderBusy"
            @click="onCreateFolder"
          >
            {{ t('attachments.newFolder') }}
          </button>
          <button
            class="upload-btn"
            size="mini"
            :loading="uploadingFile"
            :disabled="uploadingFile || uploadingImage || folderBusy"
            @click="onUploadFile"
          >
            {{ t('attachments.uploadFile') }}
          </button>
          <button
            class="upload-btn"
            size="mini"
            :loading="uploadingImage"
            :disabled="uploadingFile || uploadingImage || folderBusy"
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
          @click="onSelectStage(stage)"
        >
          <text>{{ stageLabel(stage) }}</text>
          <text v-if="attachmentCount(stage) > 0" class="stage-count">{{ attachmentCount(stage) }}</text>
        </view>
      </view>

      <ProductionReportPanel
        v-if="selectedStage === 'production' && !isCustomerUser"
        :order-id="order.id"
      />
      <QualityInspectionPanel
        v-if="selectedStage === 'production' && !isCustomerUser"
        :order-id="order.id"
      />

      <scroll-view scroll-x class="breadcrumb" enable-flex>
        <text
          v-for="(crumb, idx) in folderBreadcrumbs"
          :key="crumb.id == null ? 'root' : crumb.id"
          class="crumb"
          :class="{ current: idx === folderBreadcrumbs.length - 1 }"
          @click="enterFolder(crumb.id)"
        >
          {{ crumb.name }}<text v-if="idx < folderBreadcrumbs.length - 1" class="crumb-sep"> / </text>
        </text>
      </scroll-view>

      <view v-if="loadingAttachments" class="empty">{{ t('common.loading') }}</view>
      <view v-else-if="!currentFolders.length && !currentDirAttachments.length" class="empty">
        {{ t('attachments.empty') }}
      </view>
      <template v-else>
        <view
          v-for="folder in currentFolders"
          :key="'f-' + folder.id"
          class="folder-row"
        >
          <view class="folder-main" @click="enterFolder(folder.id)">
            <text class="folder-icon">📁</text>
            <text class="folder-name">{{ folder.name }}</text>
          </view>
          <text
            v-if="canUploadSelectedStage"
            class="row-more"
            @click.stop="onFolderMore(folder)"
          >
            {{ t('attachments.moreActions') }}
          </text>
        </view>
        <view
          v-for="item in currentDirAttachments"
          :key="'a-' + item.id"
          class="attachment-row"
        >
          <view class="attachment-main" @click="onPreviewAttachment(item)">
            <text class="attachment-name">{{ item.original_name }}</text>
            <view class="attachment-meta">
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
          <view class="attachment-actions">
            <button
              v-if="canReviewAttachment(item)"
              class="act-btn ok"
              size="mini"
              :disabled="reviewBusyId === item.id"
              @click.stop="onApprove(item)"
            >
              {{ t('attachments.approve') }}
            </button>
            <button
              v-if="canReviewAttachment(item)"
              class="act-btn danger"
              size="mini"
              :disabled="reviewBusyId === item.id"
              @click.stop="onReject(item)"
            >
              {{ t('attachments.reject') }}
            </button>
            <text
              v-if="canUploadSelectedStage || canDeleteAttachmentItem(item)"
              class="row-more"
              @click.stop="onAttachmentMore(item)"
            >
              {{ t('attachments.moreActions') }}
            </text>
          </view>
        </view>
      </template>
    </view>

    <view v-if="movePanelVisible" class="sheet-mask" @click="closeMovePanel">
      <view class="sheet" @click.stop>
        <text class="sheet-title">{{ t('attachments.moveTo') }}</text>
        <scroll-view scroll-y class="sheet-list">
          <view
            v-for="opt in moveFolderOptions"
            :key="opt.id == null ? 'root' : opt.id"
            class="sheet-item"
            @click="confirmMove(opt.id)"
          >
            {{ opt.label }}
          </view>
        </scroll-view>
        <button class="sheet-cancel" size="mini" @click="closeMovePanel">{{ t('common.cancel') }}</button>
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
        <view class="comment-row">
          <view class="comment-avatar" :style="avatarStyle(c)">
            <image v-if="c.author_avatar_url" class="comment-avatar-img" :src="c.author_avatar_url" mode="aspectFill" />
            <text v-else class="comment-avatar-letter">{{ avatarLetter(c.author_name || c.author) }}</text>
          </view>
          <view class="comment-main">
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
  stageAttachmentDeleteApi,
  stageAttachmentListApi,
  stageAttachmentMoveApi,
  stageAttachmentReviewApi,
  stageAttachmentUploadApi,
  stageFolderCreateApi,
  stageFolderDeleteApi,
  stageFolderListApi,
  stageFolderUpdateApi,
} from '../../api/index.js'
import { setNavTitle, toggleLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import {
  canOpenDoc,
  MAX_UPLOAD_BYTES,
  openDocumentFileType,
} from '../../utils/fileKind.js'
import {
  can,
  canDeleteAttachment,
  canRollback,
  canUploadOrAdvance,
  canViewAttachments,
  defaultAttachmentStage,
  isCustomer,
  REVIEW_REQUIRED_STAGES,
  viewableStages,
} from '../../utils/permissions.js'
import OrderArrivalBlock from '../../components/OrderArrivalBlock.vue'
import ProductionReportPanel from '../../components/ProductionReportPanel.vue'
import QualityInspectionPanel from '../../components/QualityInspectionPanel.vue'
import { normalizeRichHtml, extractImageSrcs, STAGE_PROGRESS_KEYS, stripHtml } from '../../utils/richHtml.js'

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
const folderMap = ref({})
const loadingAttachments = ref(false)
const selectedStage = ref('order')
const currentFolderId = ref(null)
const uploadingFile = ref(false)
const uploadingImage = ref(false)
const advancing = ref(false)
const rollingBack = ref(false)
const deleting = ref(false)
const folderBusy = ref(false)
const reviewBusyId = ref(null)
const movePanelVisible = ref(false)
const moveTargetAttachment = ref(null)

const userRole = computed(() => currentUser.value?.role || '')
const isCustomerUser = computed(() => isCustomer(currentUser.value))
const canEditOrder = computed(() => can(currentUser.value, 'order.edit'))
const canDeleteOrder = computed(() => can(currentUser.value, 'order.delete'))

const canViewAttachmentsSection = computed(() => canViewAttachments(currentUser.value))
const showBomEntry = computed(() => can(currentUser.value, 'bom.view'))

const showAdvanceBtn = computed(() => {
  const cur = order.value?.current_stage
  return cur && cur !== 'done' && canUploadOrAdvance(userRole.value, cur)
})

const showRollbackBtn = computed(() => {
  const cur = order.value?.current_stage
  return cur && canRollback(userRole.value, cur)
})

const canUploadSelectedStage = computed(() => canUploadOrAdvance(userRole.value, selectedStage.value))

const imageHtmlNormalized = computed(() => normalizeRichHtml(order.value?.image_html || ''))
const imageSrcs = computed(() => extractImageSrcs(order.value?.image_html || ''))

const stageFolders = computed(() => folderMap.value[selectedStage.value] || [])

const stagePanelAttachments = computed(() => {
  const list = attachmentMap.value[selectedStage.value] || []
  return list.filter((item) => (item.display_zone || 'panel') === 'panel' && !item.is_image)
})

const currentFolders = computed(() =>
  stageFolders.value
    .filter((folder) => (folder.parent_id ?? null) === (currentFolderId.value ?? null))
    .slice()
    .sort((a, b) => String(a.name).localeCompare(String(b.name))),
)

const currentDirAttachments = computed(() =>
  stagePanelAttachments.value.filter((item) => (item.folder_id ?? null) === (currentFolderId.value ?? null)),
)

const folderBreadcrumbs = computed(() => {
  const crumbs = [{ id: null, name: t('attachments.rootFolder') }]
  let id = currentFolderId.value
  const chain = []
  const folders = stageFolders.value
  while (id != null) {
    const folder = folders.find((f) => f.id === id)
    if (!folder) break
    chain.unshift({ id: folder.id, name: folder.name })
    id = folder.parent_id ?? null
  }
  return crumbs.concat(chain)
})

const moveFolderOptions = computed(() => {
  const options = [{ id: null, label: t('attachments.rootFolder') }]
  const folders = stageFolders.value
  function walk(parentId, prefix) {
    folders
      .filter((f) => (f.parent_id ?? null) === parentId)
      .slice()
      .sort((a, b) => String(a.name).localeCompare(String(b.name)))
      .forEach((folder) => {
        options.push({ id: folder.id, label: `${prefix}${folder.name}` })
        walk(folder.id, `${prefix}${folder.name} / `)
      })
  }
  walk(null, '')
  return options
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

function reviewLabel(status) {
  if (status === 'pending') return t('attachments.pendingReview')
  if (status === 'approved') return t('attachments.approved')
  if (status === 'rejected') return t('attachments.rejected')
  return status
}

function onPreviewImages(index) {
  const urls = imageSrcs.value
  if (!urls.length) return
  uni.previewImage({
    urls,
    current: urls[index] || urls[0],
  })
}

function canReviewAttachment(item) {
  return (
    can(currentUser.value, 'attachment.review')
    && item?.review_status === 'pending'
    && REVIEW_REQUIRED_STAGES.has(selectedStage.value)
  )
}

function canDeleteAttachmentItem(item) {
  return canDeleteAttachment(currentUser.value, item)
}

function onSelectStage(stage) {
  selectedStage.value = stage
  currentFolderId.value = null
}

function enterFolder(folderId) {
  currentFolderId.value = folderId == null ? null : folderId
}

function countSubtree(folderId) {
  const folders = stageFolders.value
  const ids = new Set([folderId])
  let growing = true
  while (growing) {
    growing = false
    folders.forEach((folder) => {
      if (folder.parent_id != null && ids.has(folder.parent_id) && !ids.has(folder.id)) {
        ids.add(folder.id)
        growing = true
      }
    })
  }
  const childFolders = ids.size - 1
  const files = stagePanelAttachments.value.filter(
    (item) => item.folder_id != null && ids.has(item.folder_id),
  ).length
  return { folders: childFolders, files }
}

const AVATAR_COLORS = ['#0f766e', '#1d4ed8', '#b45309', '#7c3aed', '#be123c', '#0369a1']

function avatarLetter(name) {
  const text = String(name || '').trim()
  return (text.slice(0, 1) || '?').toUpperCase()
}

function avatarStyle(comment) {
  if (comment?.author_avatar_url) return {}
  const index = Number(comment?.author) || 0
  return { background: AVATAR_COLORS[Math.abs(index) % AVATAR_COLORS.length] }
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

function handleAttachmentError(err) {
  if (err?.code === 'AUTH_FORBIDDEN') {
    uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
  } else if (err?.code === 'ATTACHMENT_NOT_PENDING') {
    uni.showToast({ title: t('attachments.notPending'), icon: 'none' })
  } else {
    uni.showToast({ title: (err && err.message) || t('common.requestFailed'), icon: 'none' })
  }
}

function promptText(title, placeholder, initial = '') {
  return new Promise((resolve) => {
    uni.showModal({
      title,
      editable: true,
      placeholderText: placeholder,
      content: initial,
      success(res) {
        if (res.confirm) resolve(String(res.content || '').trim())
        else resolve(null)
      },
      fail() {
        resolve(null)
      },
    })
  })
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
  currentFolderId.value = null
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
      nextFolders[stage] = folders
    })
    attachmentMap.value = nextMap
    folderMap.value = nextFolders
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loadingAttachments.value = false
  }
}

async function reloadStageFiles(stage) {
  try {
    const [attRes, folderRes] = await Promise.all([
      stageAttachmentListApi(orderId.value, stage),
      stageFolderListApi(orderId.value, stage),
    ])
    attachmentMap.value = {
      ...attachmentMap.value,
      [stage]: Array.isArray(attRes.data) ? attRes.data : [],
    }
    folderMap.value = {
      ...folderMap.value,
      [stage]: Array.isArray(folderRes.data) ? folderRes.data : [],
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
      folderId: currentFolderId.value,
    })
    await reloadStageFiles(selectedStage.value)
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

function confirmAction(title, content) {
  return new Promise((resolve) => {
    uni.showModal({
      title,
      content: content || '',
      success(res) {
        resolve(Boolean(res.confirm))
      },
      fail() {
        resolve(false)
      },
    })
  })
}

async function onCreateFolder() {
  if (!canUploadSelectedStage.value) {
    uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    return
  }
  const name = await promptText(t('attachments.newFolder'), t('attachments.folderNamePlaceholder'))
  if (name == null) return
  if (!name) {
    uni.showToast({ title: t('attachments.folderNameRequired'), icon: 'none' })
    return
  }
  folderBusy.value = true
  try {
    const payload = { name }
    if (currentFolderId.value != null) payload.parent_id = currentFolderId.value
    await stageFolderCreateApi(orderId.value, selectedStage.value, payload)
    await reloadStageFiles(selectedStage.value)
    uni.showToast({ title: t('attachments.folderCreated'), icon: 'none' })
  } catch (err) {
    handleAttachmentError(err)
  } finally {
    folderBusy.value = false
  }
}

async function onRenameFolder(folder) {
  const name = await promptText(
    t('attachments.renameFolder'),
    t('attachments.folderNamePlaceholder'),
    folder.name || '',
  )
  if (name == null) return
  if (!name) {
    uni.showToast({ title: t('attachments.folderNameRequired'), icon: 'none' })
    return
  }
  folderBusy.value = true
  try {
    await stageFolderUpdateApi(orderId.value, selectedStage.value, folder.id, { name })
    await reloadStageFiles(selectedStage.value)
    uni.showToast({ title: t('attachments.folderRenamed'), icon: 'none' })
  } catch (err) {
    handleAttachmentError(err)
  } finally {
    folderBusy.value = false
  }
}

async function onDeleteFolder(folder) {
  const stats = countSubtree(folder.id)
  const content = t('attachments.deleteFolderConfirm', {
    name: folder.name,
    folders: stats.folders,
    files: stats.files,
  })
  const okConfirm = await confirmAction(t('common.delete'), content)
  if (!okConfirm) return
  folderBusy.value = true
  try {
    await stageFolderDeleteApi(orderId.value, selectedStage.value, folder.id)
    if (currentFolderId.value === folder.id) currentFolderId.value = folder.parent_id ?? null
    await reloadStageFiles(selectedStage.value)
    uni.showToast({ title: t('attachments.folderDeleted'), icon: 'none' })
  } catch (err) {
    handleAttachmentError(err)
  } finally {
    folderBusy.value = false
  }
}

function onFolderMore(folder) {
  uni.showActionSheet({
    itemList: [t('attachments.renameFolder'), t('common.delete')],
    success(res) {
      if (res.tapIndex === 0) onRenameFolder(folder)
      else if (res.tapIndex === 1) onDeleteFolder(folder)
    },
  })
}

async function onApprove(item) {
  reviewBusyId.value = item.id
  try {
    await stageAttachmentReviewApi(orderId.value, selectedStage.value, item.id, {
      action: 'approve',
    })
    await reloadStageFiles(selectedStage.value)
    uni.showToast({ title: t('attachments.reviewSuccess'), icon: 'none' })
  } catch (err) {
    handleAttachmentError(err)
  } finally {
    reviewBusyId.value = null
  }
}

async function onReject(item) {
  const reason = await promptText(t('attachments.rejectReason'), t('attachments.rejectReason'))
  if (reason == null) return
  if (!reason) {
    uni.showToast({ title: t('attachments.rejectReasonRequired'), icon: 'none' })
    return
  }
  reviewBusyId.value = item.id
  try {
    await stageAttachmentReviewApi(orderId.value, selectedStage.value, item.id, {
      action: 'reject',
      reject_reason: reason,
    })
    await reloadStageFiles(selectedStage.value)
    uni.showToast({ title: t('attachments.reviewSuccess'), icon: 'none' })
  } catch (err) {
    handleAttachmentError(err)
  } finally {
    reviewBusyId.value = null
  }
}

function openMovePanel(item) {
  moveTargetAttachment.value = item
  movePanelVisible.value = true
}

function closeMovePanel() {
  movePanelVisible.value = false
  moveTargetAttachment.value = null
}

async function confirmMove(folderId) {
  const item = moveTargetAttachment.value
  if (!item) return
  closeMovePanel()
  try {
    await stageAttachmentMoveApi(orderId.value, selectedStage.value, item.id, folderId)
    await reloadStageFiles(selectedStage.value)
    uni.showToast({ title: t('attachments.moved'), icon: 'none' })
  } catch (err) {
    handleAttachmentError(err)
  }
}

async function onDeleteAttachment(item) {
  const content = t('attachments.deleteFileConfirm', { name: item.original_name || '-' })
  const okConfirm = await confirmAction(t('common.delete'), content)
  if (!okConfirm) return
  try {
    await stageAttachmentDeleteApi(orderId.value, selectedStage.value, item.id)
    await reloadStageFiles(selectedStage.value)
    uni.showToast({ title: t('attachments.fileDeleted'), icon: 'none' })
  } catch (err) {
    handleAttachmentError(err)
  }
}

function onAttachmentMore(item) {
  const actions = []
  const handlers = []
  if (canUploadSelectedStage.value) {
    actions.push(t('attachments.move'))
    handlers.push(() => openMovePanel(item))
  }
  if (canDeleteAttachmentItem(item)) {
    actions.push(t('attachments.deleteFile'))
    handlers.push(() => onDeleteAttachment(item))
  }
  if (!actions.length) return
  uni.showActionSheet({
    itemList: actions,
    success(res) {
      const fn = handlers[res.tapIndex]
      if (fn) fn()
    },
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
    currentFolderId.value = null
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
    currentFolderId.value = null
    await loadAttachments()
    uni.showToast({ title: t('orderDetail.rollbackSuccess'), icon: 'none' })
  } catch (err) {
    handleStageActionError(err)
  } finally {
    rollingBack.value = false
  }
}

function openBomList() {
  if (!order.value?.id) return
  const orderNo = encodeURIComponent(order.value.order_no || '')
  uni.navigateTo({
    url: `/pages/bom-list/index?orderId=${order.value.id}&orderNo=${orderNo}`,
  })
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
.bom-entry {
  margin: 16rpx 24rpx 0;
  padding: 28rpx 24rpx;
  background: #fff;
  border-radius: 12rpx;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.bom-entry-title {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.bom-entry-arrow {
  font-size: 36rpx;
  color: #7a8a94;
  line-height: 1;
}
.image-section {
  margin: 16rpx 24rpx 0;
  padding: 24rpx;
  background: #fff;
  border-radius: 12rpx;
}
.image-section-title {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 16rpx;
}
.image-body {
  display: flex;
  flex-direction: column;
  gap: 16rpx;
}
.image-rich {
  width: 100%;
  font-size: 26rpx;
  color: #333;
  word-break: break-word;
}
.image-thumbs {
  white-space: nowrap;
}
.image-thumb {
  width: 140rpx;
  height: 140rpx;
  border-radius: 10rpx;
  margin-right: 12rpx;
  background: #eef3f6;
  display: inline-block;
  vertical-align: top;
}
.image-empty {
  font-size: 26rpx;
  color: #889;
  padding: 12rpx 0;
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
.breadcrumb {
  white-space: nowrap;
  margin-bottom: 12rpx;
  padding-bottom: 4rpx;
}
.crumb {
  display: inline;
  font-size: 24rpx;
  color: #1a3a4a;
}
.crumb.current {
  font-weight: 600;
}
.crumb-sep {
  color: #889;
}
.folder-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  padding: 20rpx 0;
  border-top: 1px solid #eef;
}
.folder-row:first-of-type {
  border-top: none;
}
.folder-main {
  display: flex;
  align-items: center;
  gap: 12rpx;
  flex: 1;
  min-width: 0;
}
.folder-icon {
  font-size: 28rpx;
}
.folder-name {
  font-size: 26rpx;
  color: #1a3a4a;
  word-break: break-all;
}
.row-more {
  flex-shrink: 0;
  font-size: 22rpx;
  color: #2a6f7a;
  padding: 8rpx 4rpx;
}
.attachment-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12rpx;
  padding: 20rpx 0;
  border-top: 1px solid #eef;
}
.attachment-main {
  flex: 1;
  min-width: 0;
}
.attachment-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8rpx;
  flex-shrink: 0;
}
.act-btn {
  margin: 0 !important;
  font-size: 22rpx !important;
  line-height: 1.2 !important;
}
.act-btn.ok {
  background: #e8f5e9 !important;
  color: #2e7d32 !important;
}
.act-btn.danger {
  background: #fceceb !important;
  color: #c45c4a !important;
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
.review-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  align-items: center;
  margin-top: 10rpx;
}
.review-badge {
  font-size: 20rpx;
  padding: 4rpx 10rpx;
  border-radius: 8rpx;
}
.review-badge.pending {
  background: #fff7e6;
  color: #8a6d3b;
}
.review-badge.approved {
  background: #e8f5e9;
  color: #2e7d32;
}
.review-badge.rejected {
  background: #fceceb;
  color: #c45c4a;
}
.reject-reason {
  font-size: 22rpx;
  color: #889;
}
.sheet-mask {
  position: fixed;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 1000;
  display: flex;
  align-items: flex-end;
}
.sheet {
  width: 100%;
  max-height: 70vh;
  background: #fff;
  border-radius: 24rpx 24rpx 0 0;
  padding: 28rpx 28rpx calc(28rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.sheet-title {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 16rpx;
}
.sheet-list {
  max-height: 50vh;
}
.sheet-item {
  padding: 24rpx 8rpx;
  border-top: 1px solid #eef;
  font-size: 28rpx;
  color: #1a3a4a;
}
.sheet-cancel {
  margin-top: 16rpx;
  width: 100%;
  background: #eef3f6 !important;
  color: #1a3a4a !important;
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
.comment-row {
  display: flex;
  align-items: flex-start;
  gap: 16rpx;
}
.comment-avatar {
  width: 72rpx;
  height: 72rpx;
  border-radius: 50%;
  overflow: hidden;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #0f766e;
}
.comment-avatar-img {
  width: 72rpx;
  height: 72rpx;
}
.comment-avatar-letter {
  color: #fff;
  font-size: 28rpx;
  font-weight: 600;
}
.comment-main {
  flex: 1;
  min-width: 0;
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
