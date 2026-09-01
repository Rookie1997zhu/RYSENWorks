<template>
  <div class="workbench">
    <!-- 图片区：订单级富文本 -->
    <section class="panel-inner image-section">
      <div class="section-head">
        <h3>{{ t('order.images') }}</h3>
        <el-button v-if="canEditImage && !imageEditing" size="small" @click="startImageEdit">{{ t('order.editContent') }}</el-button>
        <template v-else>
          <el-button size="small" @click="cancelImageEdit">{{ t('common.cancel') }}</el-button>
          <el-button size="small" type="primary" :loading="imageSaving" @click="saveImageContent">
            {{ t('order.saveContent') }}
          </el-button>
        </template>
      </div>
      <div v-if="!imageEditing">
        <div v-if="imageHtml" class="rich-readonly" v-html="imageHtml" />
        <p v-else class="muted">{{ t('order.noImages') }}</p>
      </div>
      <RichTextEditor
        v-else
        ref="imageEditorRef"
        v-model="imageDraft"
        :placeholder="t('order.imageEditorPlaceholder')"
        :upload-image="uploadRichImage"
        :upload-file="uploadRichFile"
        :image-label="t('order.attachImage')"
        :file-label="t('order.attachFile')"
        :drop-hint="t('order.composerDropHint')"
      />
    </section>

    

    <!-- 一键BOM：仅采购阶段 -->
    <BomPanel
      v-if="stage === 'purchase' && !auth.isCustomer"
      :order-id="orderId"
      @changed="emit('changed')"
    />

    <!-- 出货单：仅出货阶段 -->
    <ShipmentPanel
      v-if="stage === 'shipping' && !auth.isCustomer"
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
      width="760px"
      class="files-dialog"
      destroy-on-close
      @opened="onFilesDialogOpened"
    >
      <StageFileTree
        ref="stageFileTreeRef"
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
      <div v-if="filteredComments.length === 0" class="muted">{{ t('order.noMessages') }}</div>
      <div v-else class="comment-list">
        <div v-for="item in filteredComments" :key="item.id" class="comment-item">
          <div class="comment-head">
            <div class="comment-head-left">
              <strong>{{ item.author_name }}</strong>
              <span class="muted">{{ formatTime(item.created_at) }}</span>
            </div>
            <el-button
              link
              type="primary"
              size="small"
              :loading="translationMap[item.id]?.loading"
              @click="toggleTranslation(item)"
            >
              {{ translationMap[item.id]?.loading ? t('order.translating') : t('order.translate') }}
            </el-button>
          </div>
          <div class="rich-readonly comment-body" v-html="item.content" />
          <div v-if="translationMap[item.id]?.visible" class="comment-translation">
            <span class="translation-label">{{ t('order.translationLabel') }}</span>
            <div class="rich-readonly" v-html="translationMap[item.id].html" />
          </div>
        </div>
      </div>

      <div class="composer">
      <RichTextEditor
        ref="commentEditorRef"
        v-model="commentDraft"
        :placeholder="t('common.commentPlaceholder')"
        :upload-image="uploadRichImage"
        :upload-file="uploadRichFile"
        :image-label="t('order.attachImage')"
        :file-label="t('order.attachFile')"
        :drop-hint="t('order.composerDropHint')"
      />
        <div class="composer-actions">
          <el-button type="primary" :loading="sending" @click="sendComment">{{ t('order.send') }}</el-button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  commentTranslateApi,
  orderCommentsApi,
  orderCommentCreateApi,
  orderImageContentApi,
  orderRichFileApi,
  orderRichMediaApi,
  stageAttachmentsApi,
  stageFoldersApi,
} from '@/api'
import SearchCapsule from '@/components/SearchCapsule.vue'
import StageFileTree from '@/components/StageFileTree.vue'
import ShipmentPanel from '@/components/ShipmentPanel.vue'
import BomPanel from '@/components/BomPanel.vue'
import { useAuthStore } from '@/stores/auth'

const RichTextEditor = defineAsyncComponent(() => import('@/components/RichTextEditor.vue'))

const props = defineProps({
  orderId: { type: [Number, String], required: true },
  stage: { type: String, required: true },
  imageHtml: { type: String, default: '' },
  canReview: { type: Boolean, default: false },
  canViewFiles: { type: Boolean, default: true },
  canEditImage: { type: Boolean, default: true },
})

const emit = defineEmits(['changed', 'image-updated'])

const { t, locale } = useI18n()
const auth = useAuthStore()
const comments = ref([])
const commentSearch = ref('')
const commentSearchQuery = ref('')
const commentDraft = ref('')
const sending = ref(false)
const imageEditing = ref(false)
const imageDraft = ref('')
const imageSaving = ref(false)
const imageEditorRef = ref(null)
const commentEditorRef = ref(null)
const translationMap = ref({})
const filesDialogVisible = ref(false)
const stageFileTreeRef = ref(null)
const filesSummary = ref('')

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

function onFilesChanged(payload) {
  if (payload?.summary) {
    onFilesLoaded(payload.summary)
  }
}

function onFilesDialogOpened() {
  stageFileTreeRef.value?.reload?.()
}

async function loadFilesSummary() {
  if (!props.canViewFiles) {
    filesSummary.value = ''
    return
  }
  try {
    const [a, f] = await Promise.all([
      stageAttachmentsApi(props.orderId, props.stage),
      stageFoldersApi(props.orderId, props.stage),
    ])
    const panelFiles = (a.data || []).filter(
      (item) => (item.display_zone || 'panel') === 'panel',
    )
    onFilesLoaded({
      folderCount: (f.data || []).length,
      fileCount: panelFiles.length,
    })
  } catch {
    filesSummary.value = ''
  }
}

function stripHtml(html) {
  if (!html) return ''
  const div = document.createElement('div')
  div.innerHTML = html
  return div.textContent || div.innerText || ''
}

const filteredComments = computed(() => {
  const q = commentSearchQuery.value.trim().toLowerCase()
  if (!q) return comments.value
  return comments.value.filter((c) => {
    const text = stripHtml(c.content).toLowerCase()
    const author = (c.author_name || '').toLowerCase()
    return text.includes(q) || author.includes(q)
  })
})

function formatTime(v) {
  if (!v) return ''
  return new Date(v).toLocaleString(locale.value === 'ko-KR' ? 'ko-KR' : 'zh-CN')
}

async function uploadRichImage(file) {
  return orderRichMediaApi(props.orderId, file)
}

async function uploadRichFile(file) {
  return orderRichFileApi(props.orderId, file)
}

async function load() {
  const res = await orderCommentsApi(props.orderId)
  comments.value = res.data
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

function startImageEdit() {
  imageDraft.value = props.imageHtml || ''
  imageEditing.value = true
}

function cancelImageEdit() {
  imageEditing.value = false
  imageDraft.value = ''
}

async function saveImageContent() {
  imageSaving.value = true
  try {
    const html = imageEditorRef.value?.getHtml?.() ?? imageDraft.value
    const res = await orderImageContentApi(props.orderId, html)
    emit('image-updated', res.data?.image_html ?? html)
    imageEditing.value = false
    ElMessage.success(t('order.saveContent'))
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    imageSaving.value = false
  }
}

async function sendComment() {
  const editor = commentEditorRef.value
  if (!editor?.hasContent?.()) {
    ElMessage.warning(t('order.commentEmpty'))
    return
  }
  const content = editor.getHtml()
  sending.value = true
  try {
    const res = await orderCommentCreateApi(props.orderId, props.stage, content)
    if (res.data) {
      comments.value = [...comments.value, res.data]
    }
    editor.clear()
    commentDraft.value = ''
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    sending.value = false
  }
}

watch(
  () => props.orderId,
  () => {
    translationMap.value = {}
    load()
  },
  { immediate: true },
)

watch(
  () => props.stage,
  () => {
    if (props.canViewFiles) {
      loadFilesSummary()
    }
  },
  { immediate: true },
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
  max-width: 100%;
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
.comment-item {
  background: #f8fafc;
  border-radius: 8px;
  padding: 10px 12px;
}
.comment-body {
  margin-top: 6px;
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
  align-items: center;
  gap: 8px;
  min-width: 0;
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
  background: var(--erp-accent-soft, #eff6ff);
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
