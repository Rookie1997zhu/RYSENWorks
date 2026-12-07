<template>
  <AppPage composer>
    <PageState
      v-if="loadError && !order"
      :title="t('orderDetail.loadFailedTitle')"
      :message="loadError || t('orderDetail.loadFailedHint')"
      :retry-label="t('common.retry')"
      @retry="retryLoad"
    />

    <template v-else-if="order">
      <view class="detail-tabs">
        <view
          class="detail-tab"
          :class="{ active: activeTab === 'overview' }"
          @click="switchDetailTab('overview')"
        >{{ t('orderDetail.tabOverview') }}</view>
        <view
          class="detail-tab"
          :class="{ active: activeTab === 'collaboration' }"
          @click="switchDetailTab('collaboration')"
        >{{ t('orderDetail.tabCollaboration') }}</view>
        <view
          v-if="canViewAttachmentsSection"
          class="detail-tab"
          :class="{ active: activeTab === 'files' }"
          @click="switchDetailTab('files')"
        >{{ t('orderDetail.tabFiles') }}</view>
      </view>

      <OrderOverview
        v-if="activeTab === 'overview'"
        :order="order"
        :stage-keys="stageKeys"
        :stage-label-fn="stageLabel"
        :stage-mark-fn="stageMark"
        :chip-class-fn="chipClass"
        :image-srcs="imageSrcs"
        :can-edit="canEditOrder"
        :can-delete="canDeleteOrder"
        :deleting="deleting"
        :show-advance="showAdvanceBtn"
        :show-rollback="showRollbackBtn"
        :advancing="advancing"
        :rolling-back="rollingBack"
        :show-arrival="showArrivalEntry"
        :show-bom="showBomEntry"
        :show-report="showReportEntry"
        :show-quality="showQualityEntry"
        :unnamed-label="t('orders.unnamed')"
        :start-date-label="t('orderDetail.startDate')"
        :delivery-label="t('orderDetail.delivery')"
        :edit-label="t('common.edit')"
        :delete-label="t('common.delete')"
        :advance-label="t('orderDetail.advance')"
        :rollback-label="t('orderDetail.rollback')"
        :images-label="t('orderDetail.images')"
        :no-images-label="t('orderDetail.noImages')"
        :current-stage-label="t('orderDetail.currentStage')"
        :next-stage-label="t('orderDetail.nextStage')"
        :view-full-progress-label="t('orderDetail.viewFullProgress')"
        :hide-full-progress-label="t('orderDetail.hideFullProgress')"
        :entry-arrival-title="t('orderDetail.entryArrival')"
        :entry-arrival-desc="t('orderDetail.entryArrivalDesc')"
        :entry-bom-title="t('orderDetail.entryBom')"
        :entry-bom-desc="t('orderDetail.entryBomDesc')"
        :entry-report-title="t('orderDetail.entryReport')"
        :entry-report-desc="t('orderDetail.entryReportDesc')"
        :entry-quality-title="t('orderDetail.entryQuality')"
        :entry-quality-desc="t('orderDetail.entryQualityDesc')"
        @edit="onEditOrder"
        @delete="onDeleteOrder"
        @advance="onAdvance"
        @rollback="onRollback"
        @open-arrival="onOpenArrival"
        @open-bom="openBomList"
        @open-report="overviewTool = 'report'"
        @open-quality="overviewTool = 'quality'"
        @preview-images="onPreviewImages"
      >
        <template #arrival>
          <OrderArrivalBlock v-if="showArrivalEntry" ref="arrivalBlockRef" :order-no="order.order_no" />
        </template>
        <template #tool>
          <view v-if="overviewTool === 'report' || overviewTool === 'quality'" class="overview-tool">
            <view class="overview-tool-bar">
              <AppButton variant="text" size="mini" @click="overviewTool = null">
                {{ t('orderDetail.closePanel') }}
              </AppButton>
            </view>
            <ProductionReportPanel v-if="overviewTool === 'report'" :order-id="order.id" />
            <QualityInspectionPanel v-else :order-id="order.id" />
          </view>
        </template>
      </OrderOverview>

      <OrderCollaboration
        v-else-if="activeTab === 'collaboration'"
        v-model:search="commentSearch"
        :comments="filteredComments"
        :loading="loadingComments"
        :translation-map="translationMap"
        :search-placeholder="t('orderDetail.commentSearchPlaceholder')"
        :search-label="t('common.search')"
        :loading-label="t('orderDetail.loadingComments')"
        :empty-label="comments.length ? t('orderDetail.noSearchResults') : t('orderDetail.noComments')"
        :translate-label="t('orderDetail.translate')"
        :translating-label="t('orderDetail.translating')"
        :translation-label="t('orderDetail.translationLabel')"
        :stage-label-fn="stageLabel"
        :format-time-fn="formatTime"
        :avatar-letter-fn="avatarLetter"
        :avatar-style-fn="avatarStyle"
        :normalize-html-fn="normalizeRichHtml"
        @search="onCommentSearch"
        @translate="toggleTranslation"
      />

      <OrderFiles
        v-else-if="activeTab === 'files' && canViewAttachmentsSection"
        :title="t('attachments.title')"
        :stages="viewableWorkStages"
        :selected-stage="selectedStage"
        :breadcrumbs="folderBreadcrumbs"
        :folders="currentFolders"
        :attachments="currentDirAttachments"
        :loading="loadingAttachments"
        :can-upload="canUploadSelectedStage"
        :uploading-file="uploadingFile"
        :uploading-image="uploadingImage"
        :busy="uploadingFile || uploadingImage || folderBusy"
        :review-busy-id="reviewBusyId"
        :stage-label-fn="stageLabel"
        :count-fn="attachmentCount"
        :format-time-fn="formatTime"
        :review-label-fn="reviewLabel"
        :can-review-fn="canReviewAttachment"
        :can-delete-fn="canDeleteAttachmentItem"
        :new-folder-label="t('attachments.newFolder')"
        :upload-file-label="t('attachments.uploadFile')"
        :upload-image-label="t('attachments.uploadImage')"
        :loading-label="t('common.loading')"
        :empty-label="t('attachments.empty')"
        :more-label="t('attachments.moreActions')"
        :approve-label="t('attachments.approve')"
        :reject-label="t('attachments.reject')"
        :reject-reason-label="t('attachments.rejectReason')"
        @create-folder="onCreateFolder"
        @upload-file="onUploadFile"
        @upload-image="onUploadImage"
        @select-stage="onSelectStage"
        @enter-folder="enterFolder"
        @folder-more="onFolderMore"
        @preview="onPreviewAttachment"
        @approve="onApprove"
        @reject="onReject"
        @attachment-more="onAttachmentMore"
      />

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
          <AppButton variant="secondary" block @click="closeMovePanel">{{ t('common.cancel') }}</AppButton>
        </view>
      </view>

      <MessageComposer
        v-if="activeTab === 'collaboration'"
        v-model="draft"
        :placeholder="t('orderDetail.commentPlaceholder')"
        :send-label="t('orderDetail.send')"
        :sending="sending"
        @send="sendComment"
      />
    </template>

    <view v-else class="boot-loading">{{ t('common.loading') }}</view>
  </AppPage>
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
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import PageState from '../../components/app/PageState.vue'
import MessageComposer from '../../components/orders/MessageComposer.vue'
import OrderCollaboration from '../../components/orders/OrderCollaboration.vue'
import OrderFiles from '../../components/orders/OrderFiles.vue'
import OrderOverview from '../../components/orders/OrderOverview.vue'
import OrderArrivalBlock from '../../components/OrderArrivalBlock.vue'
import ProductionReportPanel from '../../components/ProductionReportPanel.vue'
import QualityInspectionPanel from '../../components/QualityInspectionPanel.vue'
import { markOrdersListDirty } from '../../composables/useListState.js'
import { setNavTitle } from '../../i18n/index.js'
import { pickSingleAndroidFile } from '../../services/androidFiles.js'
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
import { normalizeRichHtml, extractImageSrcs, STAGE_PROGRESS_KEYS, stripHtml } from '../../utils/richHtml.js'

const { t, locale } = useI18n()

const orderId = ref(null)
const order = ref(null)
const loadError = ref('')
const loadingOrder = ref(false)
const activeTab = ref('overview')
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
const showArrivalEntry = computed(() => !isCustomerUser.value)
const showReportEntry = computed(() => !isCustomerUser.value)
const showQualityEntry = computed(() => !isCustomerUser.value)
const overviewTool = ref(null)
const arrivalBlockRef = ref(null)

const showAdvanceBtn = computed(() => {
  const cur = order.value?.current_stage
  return cur && cur !== 'done' && canUploadOrAdvance(userRole.value, cur)
})

const showRollbackBtn = computed(() => {
  const cur = order.value?.current_stage
  return cur && canRollback(userRole.value, cur)
})

const canUploadSelectedStage = computed(() => canUploadOrAdvance(userRole.value, selectedStage.value))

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

function switchDetailTab(tab) {
  if (activeTab.value === tab) return
  activeTab.value = tab
  if (tab !== 'overview') overviewTool.value = null
}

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
  loadingOrder.value = true
  loadError.value = ''
  try {
    const res = await orderDetailApi(orderId.value)
    order.value = res.data
    const preferred = defaultAttachmentStage(order.value?.current_stage)
    const allowed = viewableStages(currentUser.value)
    selectedStage.value = allowed.includes(preferred) ? preferred : (allowed[0] || preferred)
    currentFolderId.value = null
  } catch (err) {
    order.value = null
    loadError.value = (err && err.message) || ''
    throw err
  } finally {
    loadingOrder.value = false
  }
}

async function retryLoad() {
  if (!orderId.value) return
  try {
    await loadOrder()
    notificationReadOrderApi(orderId.value).catch(() => {})
    await Promise.all([loadComments(), loadAttachments()])
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  }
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

async function onUploadFile() {
  if (!canUploadSelectedStage.value) {
    uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    return
  }
  try {
    const file = await pickSingleAndroidFile({ kind: 'file', count: 1 })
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
    markOrdersListDirty()
    await reloadStageFiles(selectedStage.value)
    uni.showToast({
      title: REVIEW_REQUIRED_STAGES.has(selectedStage.value)
        ? t('attachments.pendingReview')
        : t('attachments.uploadSuccess'),
      icon: 'none',
    })
  } catch (err) {
    if (err?.code === 'CANCELLED') {
      return
    }
    if (err?.code === 'AUTH_FORBIDDEN') {
      uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    } else if (err?.code === 'PICK_FAILED' || err?.code === 'PICK_UNSUPPORTED') {
      uni.showToast({ title: t('attachments.chooseFileFailed'), icon: 'none' })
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
    const file = await pickSingleAndroidFile({ kind: 'image', count: 1 })
    if (!file?.path) return
    uploadingImage.value = true
    uni.showLoading({ title: t('attachments.uploading'), mask: true })
    const uploadRes = await orderRichMediaUploadApi(orderId.value, file.path)
    const url = uploadRes.data?.url
    if (!url) {
      throw { message: t('attachments.uploadFailed') }
    }
    const content = `<img src="${url}" />`
    await orderCommentCreateApi(orderId.value, selectedStage.value, content)
    markOrdersListDirty()
    await loadComments()
    activeTab.value = 'collaboration'
    uni.showToast({ title: t('attachments.uploadSuccess'), icon: 'none' })
  } catch (err) {
    if (err?.code === 'CANCELLED') {
      return
    }
    if (err?.code === 'AUTH_FORBIDDEN') {
      uni.showToast({ title: t('attachments.noPermission'), icon: 'none' })
    } else if (err?.code === 'PICK_FAILED' || err?.code === 'PICK_UNSUPPORTED') {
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
    markOrdersListDirty()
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
    markOrdersListDirty()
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

function onOpenArrival() {
  const block = arrivalBlockRef.value
  if (block && typeof block.openArrivals === 'function') {
    block.openArrivals()
    return
  }
  try {
    uni.setStorageSync('arrival:pendingOpen', {
      view: 'orders',
      search: order.value?.order_no || '',
    })
  } catch {
    /* ignore */
  }
  uni.switchTab({ url: '/pages/arrivals/index' })
}

function onEditOrder() {
  uni.navigateTo({ url: `/pages/order-form/index?mode=edit&id=${orderId.value}` })
}

function clearOrdersCache() {
  try {
    uni.removeStorageSync('cache:orders:page1')
    uni.removeStorageSync('cache:orders:page1:active:_')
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
    markOrdersListDirty()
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
    markOrdersListDirty()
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
  activeTab.value = 'overview'
  orderId.value = Number(query.id)
  if (!orderId.value) {
    loadError.value = t('orderDetail.missingOrderId')
    return
  }
  try {
    await loadOrder()
    notificationReadOrderApi(orderId.value).catch(() => {})
    await Promise.all([loadComments(), loadAttachments()])
  } catch (err) {
    loadError.value = (err && err.message) || t('common.loadFailed')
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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.detail-tabs {
  display: flex;
  background: $rw-paper;
  border-radius: $rw-radius-control;
  overflow: hidden;
  margin-bottom: $rw-space-sm;
}
.detail-tab {
  flex: 1;
  text-align: center;
  padding: 22rpx 0;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.detail-tab.active {
  color: $rw-accent;
  font-weight: 600;
  border-bottom: 4rpx solid $rw-accent;
}
.overview-tool {
  margin-top: $rw-space-md;
  padding: $rw-space-md;
  background: $rw-paper;
  border-radius: $rw-radius-card;
}
.overview-tool-bar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: $rw-space-sm;
}
.boot-loading {
  text-align: center;
  padding: 80rpx 24rpx;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
.sheet-mask {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: rgba(0, 0, 0, 0.35);
  display: flex;
  align-items: flex-end;
}
.sheet {
  width: 100%;
  background: $rw-paper;
  border-radius: 24rpx 24rpx 0 0;
  padding: 28rpx 28rpx calc(28rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.sheet-title {
  display: block;
  font-size: $rw-font-body;
  font-weight: 600;
  margin-bottom: $rw-space-md;
  color: $rw-brand;
}
.sheet-list {
  max-height: 50vh;
}
.sheet-item {
  padding: 22rpx 8rpx;
  border-bottom: 1px solid $rw-line;
  font-size: $rw-font-aux;
  color: $rw-text;
}
</style>
