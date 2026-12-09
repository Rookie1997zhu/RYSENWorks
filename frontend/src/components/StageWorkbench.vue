<template>
  <div class="workbench">
    <!-- 一键 Ordersheet：仅订单阶段（先于 PI） -->
    <OrdersheetPanel
      v-if="stage === 'order' && auth.can('ordersheet.view')"
      ref="ordersheetPanelRef"
      :order-id="orderId"
      @changed="emit('changed')"
      @open-pair="onOrdersheetOpenPair"
    />

    <!-- 一键PI：仅订单阶段 -->
    <ProformaInvoicePanel
      v-if="stage === 'order' && auth.can('pi.view')"
      ref="proformaPanelRef"
      :order-id="orderId"
      @changed="emit('changed')"
      @open-pair="onProformaOpenPair"
    />

    <!-- 采购单提取核对表：采购阶段，仅采购/管理员 -->
    <PurchasePoExtractPanel
      v-if="stage === 'purchase' && (auth.isAdmin || auth.isPurchase)"
      ref="purchasePoPanelRef"
      :order-id="orderId"
    />

    <!-- 一键BOM：仅采购阶段 -->
    <BomPanel
      v-if="stage === 'purchase' && auth.can('bom.view')"
      :order-id="orderId"
      @changed="onBomChanged"
    />

    <!-- 出货单：仅出货阶段 -->
    <ShipmentPanel
      v-if="stage === 'shipping' && auth.can('shipment.view')"
      :order-id="orderId"
      @changed="emit('changed')"
    />

    <!-- 生产报工：仅生产阶段，客户不可见 -->
    <ProductionReportPanel
      v-if="stage === 'production' && !auth.isCustomer"
      :order-id="orderId"
      @changed="emit('changed')"
    />
    <QualityInspectionPanel
      v-if="stage === 'production' && !auth.isCustomer"
      :order-id="orderId"
      @changed="emit('changed')"
    />

    <!-- 文件区：点击打开弹窗 -->
    <section v-if="canViewFiles" class="panel-inner files-entry-section">
      <button type="button" class="files-entry-btn" @click="filesDialogVisible = true">
        <span class="files-entry-main">
          <span class="files-entry-label">{{ t('order.filesOnly') }}</span>
          <span v-if="filesSummary" class="files-entry-meta muted">{{ filesSummary }}</span>
        </span>
        <span class="files-entry-action">{{ t('order.openFiles') }}</span>
      </button>
    </section>

    <el-dialog
      v-if="canViewFiles"
      v-model="filesDialogVisible"
      :title="filesDialogTitle"
      width="920px"
      class="files-dialog"
      destroy-on-close
    >
      <StageFileTree
        :order-id="orderId"
        :stage="stage"
        :can-review="canReview"
        in-dialog
        @changed="onFilesChanged"
        @loaded="onFilesLoaded"
      />
    </el-dialog>


    <!-- 留言区：全阶段共用 -->
    <section class="comments panel-inner">
      <div class="section-head">
        <h3>{{ t('order.comments') }}</h3>
        <SearchCapsule
          v-model="commentSearch"
          :placeholder="t('common.search')"
          :button-label="t('common.search')"
          @search="commentSearchQuery = $event"
        />
      </div>
      <div v-if="threadedComments.length === 0" class="muted">{{ t('order.noMessages') }}</div>
      <div v-else class="comment-list" @click="onCommentLinkClick">
        <div
          v-for="thread in threadedComments"
          :key="thread.root.id"
          class="comment-thread"
          :class="{ 'is-reply-target': replyToId === thread.root.id }"
        >
          <div class="comment-item">
            <div class="comment-row">
              <div
                class="comment-avatar"
                :style="avatarStyle(thread.root)"
              >
                <img v-if="thread.root.author_avatar_url" :src="thread.root.author_avatar_url" alt="" />
                <span v-else>{{ avatarLetter(thread.root.author_name) }}</span>
              </div>
              <div class="comment-main">
            <div class="comment-head">
              <div class="comment-head-left">
                <strong>{{ thread.root.author_name }}</strong>
                <span class="muted">{{ formatTime(thread.root.created_at) }}</span>
              </div>
              <div class="comment-head-actions">
                <el-button link type="primary" size="small" @click="startReply(thread.root)">
                  {{ t('order.reply') }}
                </el-button>
                <el-button
                  link
                  type="primary"
                  size="small"
                  :loading="translationMap[thread.root.id]?.loading"
                  @click="toggleTranslation(thread.root)"
                >
                  {{
                    translationMap[thread.root.id]?.loading
                      ? t('order.translating')
                      : t('order.translate')
                  }}
                </el-button>
              </div>
            </div>
            <div class="rich-readonly comment-body" v-html="thread.root.content" />
            <div v-if="translationMap[thread.root.id]?.visible" class="comment-translation">
              <span class="translation-label">{{ t('order.translationLabel') }}</span>
              <div class="rich-readonly" v-html="translationMap[thread.root.id].html" />
            </div>
              </div>
            </div>
          </div>
          <div
            v-for="reply in thread.replies"
            :key="reply.id"
            class="comment-item comment-reply"
          >
            <div class="comment-row">
              <div class="comment-avatar" :style="avatarStyle(reply)">
                <img v-if="reply.author_avatar_url" :src="reply.author_avatar_url" alt="" />
                <span v-else>{{ avatarLetter(reply.author_name) }}</span>
              </div>
              <div class="comment-main">
            <div class="comment-head">
              <div class="comment-head-left">
                <strong>{{ reply.author_name }}</strong>
                <span v-if="reply.parent_author_name" class="muted reply-to-label">
                  {{ t('order.replyTo', { name: reply.parent_author_name }) }}
                </span>
                <span class="muted">{{ formatTime(reply.created_at) }}</span>
              </div>
              <el-button
                link
                type="primary"
                size="small"
                :loading="translationMap[reply.id]?.loading"
                @click="toggleTranslation(reply)"
              >
                {{
                  translationMap[reply.id]?.loading ? t('order.translating') : t('order.translate')
                }}
              </el-button>
            </div>
            <div class="rich-readonly comment-body" v-html="reply.content" />
            <div v-if="translationMap[reply.id]?.visible" class="comment-translation">
              <span class="translation-label">{{ t('order.translationLabel') }}</span>
              <div class="rich-readonly" v-html="translationMap[reply.id].html" />
            </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="composer">
        <div v-if="replyTarget" class="reply-banner">
          <span>{{ t('order.replyingTo', { name: replyTarget.author_name }) }}</span>
          <el-button link type="primary" size="small" @click="cancelReply">
            {{ t('order.cancelReply') }}
          </el-button>
        </div>
        <RichTextEditor
          ref="commentEditorRef"
          v-model="commentDraft"
          :placeholder="composerPlaceholder"
          :upload-image="uploadRichImage"
          :upload-file="uploadRichFile"
          :image-label="t('order.attachImage')"
          :file-label="t('order.attachFile')"
          :drop-hint="t('order.composerDropHint')"
          :default-image-percent="30"
          enable-mention
          :fetch-mention-users="fetchMentionUsers"
          :mention-loading-label="t('order.mentionLoading')"
          :mention-empty-label="t('order.mentionEmpty')"
        />
        <div class="composer-actions">
          <el-button type="primary" :loading="sending" @click="sendComment">{{ t('order.send') }}</el-button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  commentTranslateApi,
  orderCommentsApi,
  orderCommentCreateApi,
  usersMentionableApi,
  orderRichFileApi,
  orderRichMediaApi,
} from '@/api'
import SearchCapsule from '@/components/SearchCapsule.vue'
import StageFileTree from '@/components/StageFileTree.vue'
import ShipmentPanel from '@/components/ShipmentPanel.vue'
import BomPanel from '@/components/BomPanel.vue'
import ProformaInvoicePanel from '@/components/ProformaInvoicePanel.vue'
import OrdersheetPanel from '@/components/OrdersheetPanel.vue'
import PurchasePoExtractPanel from '@/components/PurchasePoExtractPanel.vue'
import ProductionReportPanel from '@/components/ProductionReportPanel.vue'
import QualityInspectionPanel from '@/components/QualityInspectionPanel.vue'
import { prefetchUniver } from '@/composables/prefetchUniver'
import { useAuthStore } from '@/stores/auth'
import { downloadFile } from '@/utils/fileDownload'
import { formatDateTime } from '@/utils/formatDateTime'

const RichTextEditor = defineAsyncComponent(() => import('@/components/RichTextEditor.vue'))

const props = defineProps({
  orderId: { type: [Number, String], required: true },
  stage: { type: String, required: true },
  canReview: { type: Boolean, default: false },
  canViewFiles: { type: Boolean, default: true },
})

const emit = defineEmits(['changed'])

const { t, locale } = useI18n()
const auth = useAuthStore()
const comments = ref([])
const commentSearch = ref('')
const commentSearchQuery = ref('')
const commentDraft = ref('')
const sending = ref(false)
const replyToId = ref(null)
const commentEditorRef = ref(null)
const translationMap = ref({})
const filesDialogVisible = ref(false)
const filesSummary = ref('')

const purchasePoPanelRef = ref(null)
const ordersheetPanelRef = ref(null)
const proformaPanelRef = ref(null)
let commentsLoadSeq = 0

function onOrdersheetOpenPair(result) {
  const pairId = result?.pair_proforma
  if (!pairId) return
  proformaPanelRef.value?.openEditById?.(pairId)
}

function onProformaOpenPair(result) {
  const pairId = result?.pair_ordersheet
  if (!pairId) return
  ordersheetPanelRef.value?.openEditById?.(pairId)
}

let univerIdleHandle = null
let univerIdleViaTimeout = false

onMounted(() => {
  const run = () => {
    univerIdleHandle = null
    prefetchUniver(locale.value).catch(() => {})
  }
  if (typeof window.requestIdleCallback === 'function') {
    univerIdleViaTimeout = false
    univerIdleHandle = window.requestIdleCallback(run, { timeout: 3000 })
  } else {
    univerIdleViaTimeout = true
    univerIdleHandle = window.setTimeout(run, 1)
  }
})

onBeforeUnmount(() => {
  commentsLoadSeq += 1
  if (univerIdleHandle == null) return
  if (univerIdleViaTimeout) window.clearTimeout(univerIdleHandle)
  else window.cancelIdleCallback?.(univerIdleHandle)
  univerIdleHandle = null
})

const replyTarget = computed(() => {
  if (!replyToId.value) return null
  return comments.value.find((c) => c.id === replyToId.value && !c.parent_id) || null
})

const composerPlaceholder = computed(() => {
  if (replyTarget.value) {
    return t('order.replyPlaceholder', { name: replyTarget.value.author_name })
  }
  return t('common.commentPlaceholder')
})

const filesDialogTitle = computed(() => {
  const stageLabel = t(`order.stages.${props.stage}`)
  return `${t('order.filesDialogTitle')} · ${stageLabel}`
})

function onFilesLoaded({ folderCount, fileCount }) {
  filesSummary.value = t('order.filesSummary', {
    folders: folderCount,
    files: fileCount,
  })
}

function refreshPurchasePoExtract() {
  purchasePoPanelRef.value?.reload?.()
}

function onFilesChanged(payload) {
  if (payload?.summary) {
    onFilesLoaded(payload.summary)
  }
  refreshPurchasePoExtract()
  // 文件区变更只更新角标与采购提取，不向订单详情/列表冒泡，避免左侧整表刷新
}

function onBomChanged() {
  refreshPurchasePoExtract()
  emit('changed')
}

function stripHtml(html) {
  if (!html) return ''
  const div = document.createElement('div')
  div.innerHTML = html
  return div.textContent || div.innerText || ''
}

const threadedComments = computed(() => {
  const list = comments.value || []
  const roots = list.filter((c) => !c.parent_id)
  const repliesByParent = new Map()
  for (const c of list) {
    if (!c.parent_id) continue
    const arr = repliesByParent.get(c.parent_id) || []
    arr.push(c)
    repliesByParent.set(c.parent_id, arr)
  }
  const q = commentSearchQuery.value.trim().toLowerCase()
  const matches = (c) => {
    if (!q) return true
    const text = stripHtml(c.content).toLowerCase()
    const author = (c.author_name || '').toLowerCase()
    return text.includes(q) || author.includes(q)
  }
  return roots
    .map((root) => {
      const replies = repliesByParent.get(root.id) || []
      if (!q) return { root, replies }
      const rootHit = matches(root)
      const hitReplies = replies.filter(matches)
      if (!rootHit && hitReplies.length === 0) return null
      return { root, replies: rootHit ? replies : hitReplies }
    })
    .filter(Boolean)
})

function startReply(item) {
  replyToId.value = item.id
}

function cancelReply() {
  replyToId.value = null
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

function formatTime(v) {
  return formatDateTime(v, locale.value)
}

function isCommentAttachmentHref(href) {
  if (!href) return false
  let decoded = href
  try {
    decoded = decodeURIComponent(href)
  } catch {
    /* keep raw */
  }
  return /rich_files\//i.test(decoded)
}

function isImageHref(href) {
  return /\.(png|jpe?g|gif|webp|bmp|svg)(\?|#|$)/i.test(href || '')
}

function onCommentLinkClick(event) {
  const anchor = event.target?.closest?.('a')
  if (!anchor) return
  const href = anchor.getAttribute('href') || ''
  if (!href || href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return
  if (anchor.querySelector('img') || event.target?.closest?.('img')) return
  if (!isCommentAttachmentHref(href) || isImageHref(href)) return

  event.preventDefault()
  event.stopPropagation()
  const filename = (anchor.textContent || '').trim() || 'download'
  downloadFile(anchor.href, filename)
}

async function uploadRichImage(file) {
  return orderRichMediaApi(props.orderId, file)
}

async function uploadRichFile(file) {
  return orderRichFileApi(props.orderId, file)
}

async function load() {
  const seq = ++commentsLoadSeq
  try {
    const res = await orderCommentsApi(props.orderId)
    if (seq !== commentsLoadSeq) return
    comments.value = res.data
  } catch (e) {
    if (seq !== commentsLoadSeq) return
    throw e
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
    const res = await commentTranslateApi(props.orderId, id, locale.value)
    translationMap.value = {
      ...translationMap.value,
      [id]: { html: res.data?.translated_html || '', visible: true, loading: false },
    }
  } catch (e) {
    const next = { ...translationMap.value }
    delete next[id]
    translationMap.value = next
    if (e?.code === 'GEMINI_NOT_CONFIGURED') {
      ElMessage.error(t('order.translationNotConfigured'))
    } else {
      ElMessage.error(t('order.translationFailed'))
    }
  }
}

async function fetchMentionUsers(query) {
  const res = await usersMentionableApi({ search: query || undefined })
  return res.data || []
}

async function sendComment() {
  const editor = commentEditorRef.value
  if (!editor?.hasContent?.()) {
    ElMessage.warning(t('order.commentEmpty'))
    return
  }
  const content = editor.getHtml()
  const mentionedUserIds = editor.getMentionedUserIds?.() || []
  const parentId = replyToId.value
  sending.value = true
  try {
    const res = await orderCommentCreateApi(
      props.orderId,
      props.stage,
      content,
      mentionedUserIds,
      parentId,
    )
    if (res.data) {
      comments.value = [...comments.value, res.data]
    }
    editor.clear()
    commentDraft.value = ''
    replyToId.value = null
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    sending.value = false
  }
}

watch(
  () => props.orderId,
  () => {
    translationMap.value = {}
    replyToId.value = null
    filesSummary.value = ''
    filesDialogVisible.value = false
    load()
  },
  { immediate: true },
)

watch(
  () => props.stage,
  () => {
    // 附件计数改由打开文件弹窗后 StageFileTree @loaded 回填，避免首屏拉全量
    filesSummary.value = ''
    filesDialogVisible.value = false
  },
)
</script>

<style scoped>
.workbench {
  display: grid;
  gap: 16px;
}
.panel-inner {
  border-top: 1px solid var(--erp-border);
  padding-top: 16px;
}
.section-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.section-head h3 {
  margin: 0;
  font-size: 16px;
  flex-shrink: 0;
}
.section-head .search-capsule {
  margin-left: auto;
}
.rich-readonly {
  line-height: 1.6;
  color: var(--erp-ink);
  word-break: break-word;
}
.rich-readonly :deep(img) {
  /* 覆盖历史留言行内 max-width:100%，统一约三成宽度展示 */
  max-width: 30% !important;
  height: auto;
  border-radius: 8px;
  margin: 8px 0;
  display: inline-block;
  vertical-align: middle;
}
.rich-readonly :deep(a) {
  color: var(--erp-accent);
}
.comment-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 12px;
  max-height: 420px;
  overflow: auto;
}
.comment-thread {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 4px;
  border-radius: 10px;
}
.comment-thread.is-reply-target {
  background: var(--erp-accent-soft, #ccfbf1);
}
.comment-item {
  background: #f8fafc;
  border-radius: 8px;
  padding: 10px 12px;
}
.comment-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.comment-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  overflow: hidden;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  background: var(--erp-accent, #007e73);
}
.comment-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.comment-main {
  flex: 1;
  min-width: 0;
}
.comment-reply {
  margin-left: 16px;
  border-left: 2px solid var(--erp-border);
}
.comment-body {
  margin-top: 6px;
}
.comment-body :deep(.mention) {
  display: inline-block;
  padding: 0 4px;
  margin: 0 1px;
  border-radius: 4px;
  background: #ecfdf5;
  color: var(--erp-accent, #007e73);
  font-weight: 600;
}
.comment-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.comment-head-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.comment-head-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.reply-to-label {
  font-size: 12px;
}
.reply-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 8px;
  background: var(--erp-accent-soft, #ccfbf1);
  font-size: 13px;
}
.comment-translation {
  margin-top: 10px;
  padding: 8px 10px 8px 12px;
  border-left: 3px solid var(--erp-accent);
  background: #f0f7ff;
  border-radius: 0 6px 6px 0;
  font-size: 13px;
}
.translation-label {
  display: block;
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--erp-muted);
  font-weight: 600;
}
.composer {
  display: grid;
  gap: 10px;
  position: relative;
  z-index: 1;
}
.composer-actions {
  display: flex;
  justify-content: flex-end;
}
.files-entry-btn {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid var(--erp-border);
  border-radius: 10px;
  background: #f8fafc;
  cursor: pointer;
  text-align: left;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.files-entry-btn:hover {
  border-color: var(--erp-accent);
  background: var(--erp-accent-soft, #ccfbf1);
}
.files-entry-main {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.files-entry-label {
  font-size: 16px;
  font-weight: 600;
  color: var(--erp-ink);
}
.files-entry-meta {
  font-size: 13px;
}
.files-entry-action {
  flex-shrink: 0;
  font-size: 13px;
  color: var(--erp-accent);
  font-weight: 600;
}

@media (max-width: 768px) {
  .section-head .search-capsule {
    width: 100%;
    max-width: none;
    margin-left: 0;
  }
  .comment-list {
    max-height: 320px;
  }
}
</style>
