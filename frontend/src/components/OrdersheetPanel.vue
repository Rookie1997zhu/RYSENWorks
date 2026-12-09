<template>
  <section class="os-panel panel-inner">
    <div class="section-head">
      <h3>{{ t('ordersheet.title') }}</h3>
      <div class="head-actions">
        <el-button v-if="canCreate" size="small" type="primary" @click="openDialog">
          {{ t('ordersheet.open') }}
        </el-button>
        <el-button v-if="canCreate" size="small" @click="smartImportVisible = true">
          {{ t('ordersheet.smartImport') }}
        </el-button>
        <el-button
          v-if="canDelete && sheet"
          size="small"
          type="danger"
          plain
          :loading="deleting"
          @click="deleteCurrentSheet"
        >
          {{ t('ordersheet.deleteSheet') }}
        </el-button>
        <el-select
          v-if="sheets.length > 1"
          v-model="activeId"
          size="small"
          style="width: 180px"
          @change="onSelectSheet"
        >
          <el-option
            v-for="p in sheets"
            :key="p.id"
            :label="`#${p.id}`"
            :value="p.id"
          />
        </el-select>
      </div>
    </div>
    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>
    <EmptyState v-else-if="!sheet" :text="t('ordersheet.empty')" />
    <div v-else class="os-summary-line muted">
      #{{ sheet.id }} · {{ statusLabel(sheet.status) }} · {{ genLabel(sheet.generation_status) }}
    </div>

    <div class="os-document-zone">
      <div class="os-document-head">
        <h4>{{ t('ordersheet.documentZone') }}</h4>
        <div class="os-document-actions">
          <el-select
            v-if="documents.length > 1"
            v-model="activeDocumentId"
            size="small"
            style="width: 220px"
            @change="closeDocumentPreview"
          >
            <el-option
              v-for="doc in documents"
              :key="doc.id"
              :label="doc.original_name"
              :value="doc.id"
            />
          </el-select>
          <template v-if="activeDocument">
            <el-button
              size="small"
              plain
              :disabled="generating || !canPreviewActiveDocument"
              @click="openDocumentPreview"
            >
              {{ t('ordersheet.preview') }}
            </el-button>
            <el-button
              size="small"
              plain
              :disabled="generating"
              :loading="downloadingDoc"
              @click="downloadActiveDocument"
            >
              {{ t('order.download') }}
            </el-button>
            <el-button
              v-if="canWrite"
              size="small"
              plain
              type="danger"
              :disabled="generating"
              :loading="deletingDoc"
              @click="deleteActiveDocument"
            >
              {{ t('common.delete') }}
            </el-button>
          </template>
        </div>
      </div>
      <div v-if="documentsLoading" class="muted">{{ t('common.loading') }}</div>
      <EmptyState v-else-if="!activeDocument" :text="t('ordersheet.documentEmpty')" />
      <div v-else class="os-document-body">
        <p class="os-document-name">{{ activeDocument.original_name }}</p>
        <p
          v-if="['pending', 'processing'].includes(activeDocument.conversion_status)"
          class="muted converting-hint"
        >
          {{ t('order.converting') }}
        </p>
        <p
          v-else-if="activeDocument.conversion_status === 'failed'"
          class="muted converting-hint"
        >
          {{ t('order.convertFailed') }}
        </p>
      </div>
    </div>

    <el-dialog
      v-model="documentPreviewVisible"
      :title="t('ordersheet.previewTitle')"
      class="responsive-dialog preview-dialog"
      width="80%"
      destroy-on-close
      append-to-body
      @closed="closeDocumentPreview"
    >
      <div class="os-document-preview-body">
        <PdfViewer
          v-if="documentPreviewVisible && documentPreviewPdfUrl && !documentPreviewUseIframe"
          :url="documentPreviewPdfUrl"
          @ready="onDocumentPreviewReady"
          @error="onDocumentPreviewError"
        />
        <iframe
          v-else-if="documentPreviewVisible && documentPreviewPdfUrl && documentPreviewUseIframe"
          :src="documentPreviewPdfUrl"
          class="os-preview-iframe"
          title="ordersheet-preview"
          @load="onDocumentPreviewReady"
        />
      </div>
    </el-dialog>

    <el-dialog
      v-model="dialogVisible"
      :title="t('ordersheet.dialogTitle')"
      width="94%"
      top="3vh"
      destroy-on-close
      class="os-dialog"
      :close-on-press-escape="!sheetFullscreen"
      @closed="onDialogClosed"
    >
      <el-form label-position="top" class="os-form" @submit.prevent>
        <div class="form-grid">
          <el-form-item :label="t('ordersheet.customerDisplay')">
            <el-input v-model="form.customer_display" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('ordersheet.endCustomerDisplay')">
            <el-input v-model="form.end_customer_display" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('ordersheet.orderDate')">
            <el-date-picker
              v-model="form.order_date"
              type="date"
              value-format="YYYY-MM-DD"
              :disabled="!canWrite"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item :label="t('ordersheet.exportDate')">
            <el-date-picker
              v-model="form.export_date"
              type="date"
              value-format="YYYY-MM-DD"
              :disabled="!canWrite"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item :label="t('ordersheet.exportMethod')">
            <el-input v-model="form.export_method" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('ordersheet.note')">
            <el-input v-model="form.note" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('ordersheet.designIssue')" class="span-2">
            <el-input
              v-model="form.design_issue"
              type="textarea"
              :rows="3"
              :disabled="!canWrite"
            />
          </el-form-item>
        </div>

        <SheetFullscreen v-model:fullscreen="sheetFullscreen" :normal-max-height="380">
          <template #toolbar>
            <h4>{{ t('ordersheet.items') }}</h4>
            <div v-if="canWrite" class="toolbar-actions">
              <el-button size="small" @click="addItemRow">{{ t('ordersheet.addItem') }}</el-button>
            </div>
            <p v-if="canWrite" class="sheet-hint">{{ t('sheet.hint') }}</p>
          </template>
          <template #default="{ tableMaxHeight }">
            <UniverSheet
              v-if="dialogVisible"
              ref="sheetRef"
              :height="tableMaxHeight"
              :columns="sheetColumns"
              :items="form.items"
              :can-write="canWrite"
              :blank-item="blankItem"
              :recalc-row="recalcRow"
              :upload-image="uploadRowImage"
              :clear-image="clearRowImage"
              @items-change="onSheetItems"
            />
          </template>
        </SheetFullscreen>
      </el-form>

      <template v-if="canWrite" #footer>
        <div class="dialog-footer">
          <span class="gen-status muted">
            {{ t('ordersheet.generationStatus') }}:
            {{ genLabel(sheet?.generation_status || 'idle') }}
          </span>
          <div class="footer-actions">
            <el-button :loading="saving" @click="save('draft')">{{ t('ordersheet.saveDraft') }}</el-button>
            <el-button type="primary" :loading="saving" @click="save('confirmed')">
              {{ t('ordersheet.saveConfirm') }}
            </el-button>
            <el-button type="success" :loading="generating" @click="generateDocument">
              {{ t('ordersheet.generateDocument') }}
            </el-button>
          </div>
        </div>
      </template>
    </el-dialog>
    <DocumentSmartImportDialog
      v-model="smartImportVisible"
      :order-id="orderId"
      target-kind="ordersheet"
      @confirmed="onSmartConfirmed"
      @open-pair="onOpenPair"
    />
  </section>
</template>

<script setup>
import { computed, defineAsyncComponent, inject, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import EmptyState from '@/components/EmptyState.vue'
import SheetFullscreen from '@/components/SheetFullscreen.vue'
import {
  ordersheetCreateApi,
  ordersheetDeleteApi,
  ordersheetDocumentDeleteApi,
  ordersheetDocumentListApi,
  ordersheetGenerateDocumentApi,
  ordersheetListApi,
  ordersheetUpdateApi,
  ordersheetUploadImageApi,
  orderDetailApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import { downloadFile } from '@/utils/fileDownload'
import { registerPoll, unregisterPoll } from '@/utils/pollScheduler'

const UniverSheet = defineAsyncComponent(() => import('@/components/UniverSheet.vue'))
const DocumentSmartImportDialog = defineAsyncComponent(() => import('@/components/DocumentSmartImportDialog.vue'))
const PdfViewer = defineAsyncComponent(() => import('@/components/PdfViewer.vue'))

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})
const emit = defineEmits(['changed', 'open-pair'])

const { t } = useI18n()
const auth = useAuthStore()
const sharedOrderDetail = inject('orderDetail', null)

const canCreate = computed(() => auth.can('ordersheet.create'))
const canWrite = computed(() => auth.can('ordersheet.edit'))
const canDelete = computed(() => auth.can('ordersheet.delete'))

const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const generating = ref(false)
const smartImportVisible = ref(false)
const sheets = ref([])
const sheet = ref(null)
const activeId = ref(null)
const dialogVisible = ref(false)
const sheetFullscreen = ref(false)
const sheetRef = ref(null)
const documents = ref([])
const documentsLoading = ref(false)
const activeDocumentId = ref(null)
const downloadingDoc = ref(false)
const deletingDoc = ref(false)
const documentPreviewVisible = ref(false)
const documentPreviewPdfUrl = ref('')
const documentPreviewUseIframe = ref(false)
let documentPreviewSlowTimer = null
let preserveSheetHistory = false

const form = reactive(blankForm())

function blankForm() {
  return {
    customer_display: '',
    end_customer_display: '',
    order_date: '',
    export_date: '',
    export_method: '',
    note: '',
    design_issue: '',
    status: 'draft',
    items: [],
  }
}

function blankItem(extra = {}) {
  return {
    id: null,
    description: '',
    model_no: '',
    quantity: '',
    spare_quantity: '',
    note_link: '',
    hs_code: '',
    picture_text: '',
    image_id: null,
    image_url: '',
    ...extra,
  }
}

function recalcRow() {}

function statusLabel(status) {
  return status === 'confirmed' ? t('ordersheet.confirmed') : t('ordersheet.draft')
}

function genLabel(status) {
  return t(`ordersheet.gen.${status || 'idle'}`)
}

const activeDocument = computed(
  () => documents.value.find((d) => d.id === activeDocumentId.value) || null,
)
const canPreviewActiveDocument = computed(() => {
  const doc = activeDocument.value
  return Boolean(doc?.preview_pdf_url && doc.conversion_status === 'done')
})

const sheetColumns = computed(() => [
  {
    key: 'line_no',
    label: t('ordersheet.itemNo'),
    type: 'computed',
    width: 56,
    fixed: true,
    display: (_row, index) => index + 1,
  },
  { key: 'description', label: t('ordersheet.description'), type: 'text', width: 200, fixed: true },
  { key: 'image', label: t('ordersheet.picture'), type: 'image', width: 180 },
  { key: 'model_no', label: t('ordersheet.modelNo'), type: 'text', width: 140 },
  { key: 'quantity', label: t('ordersheet.quantity'), type: 'number', width: 100 },
  { key: 'spare_quantity', label: t('ordersheet.spareQuantity'), type: 'number', width: 100 },
  { key: 'note_link', label: t('ordersheet.noteLink'), type: 'text', minWidth: 140 },
  { key: 'hs_code', label: t('ordersheet.hsCode'), type: 'text', width: 130 },
])

function applySheet(data) {
  sheet.value = data
  activeId.value = data?.id || null
  Object.assign(form, blankForm(), {
    customer_display: data?.customer_display || '',
    end_customer_display: data?.end_customer_display || '',
    order_date: data?.order_date || '',
    export_date: data?.export_date || '',
    export_method: data?.export_method || '',
    note: data?.note || '',
    design_issue: data?.design_issue || '',
    status: data?.status || 'draft',
    items: (data?.items || []).map((it) =>
      blankItem({
        id: it.id,
        description: it.description || '',
        model_no: it.model_no || '',
        quantity: it.quantity == null ? '' : String(it.quantity),
        spare_quantity: it.spare_quantity == null ? '' : String(it.spare_quantity),
        note_link: it.note_link || '',
        hs_code: it.hs_code || '',
        picture_text: it.picture_text || '',
        image_id: it.image_id ?? null,
        image_url: it.image_url || '',
      }),
    ),
  })
}

function onSheetItems(items) {
  form.items = items
}

function osDocPollKey() {
  return `os-doc:${props.orderId}`
}
function osGenPollKey() {
  return `os-gen:${props.orderId}`
}

function stopDocumentPoll() {
  unregisterPoll(osDocPollKey())
}
function stopPoll() {
  unregisterPoll(osGenPollKey())
}

async function loadList() {
  loading.value = true
  try {
    const res = await ordersheetListApi(props.orderId)
    sheets.value = res.data || []
    const current =
      sheets.value.find((s) => s.id === activeId.value) || sheets.value[0] || null
    if (!preserveSheetHistory) applySheet(current)
    else if (current) {
      sheet.value = current
      activeId.value = current.id
    }
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.loadFailed'))
  } finally {
    loading.value = false
  }
}

function startDocumentPollIfNeeded() {
  stopDocumentPoll()
  const needsPoll = documents.value.some((d) =>
    ['pending', 'processing'].includes(d.conversion_status),
  )
  if (!needsPoll) return
  registerPoll(
    osDocPollKey(),
    async () => {
      await loadDocuments({ silent: true })
      const stillPending = documents.value.some((d) =>
        ['pending', 'processing'].includes(d.conversion_status),
      )
      if (!stillPending) stopDocumentPoll()
    },
    { maxTicks: 40 },
  )
}

async function loadDocuments({ silent = false, preferNewest = false } = {}) {
  if (!silent) documentsLoading.value = true
  try {
    const res = await ordersheetDocumentListApi(props.orderId)
    documents.value = res.data || []
    if (!documents.value.length) {
      activeDocumentId.value = null
      closeDocumentPreview()
      return
    }
    const keep = preferNewest
      ? documents.value[0]
      : documents.value.find((d) => d.id === activeDocumentId.value) || documents.value[0]
    activeDocumentId.value = keep.id
    startDocumentPollIfNeeded()
  } catch (e) {
    if (!silent) ElMessage.error(e?.message || t('ordersheet.documentLoadFailed'))
  } finally {
    if (!silent) documentsLoading.value = false
  }
}

function clearDocumentPreviewSlowTimer() {
  if (documentPreviewSlowTimer) {
    clearTimeout(documentPreviewSlowTimer)
    documentPreviewSlowTimer = null
  }
}

function closeDocumentPreview() {
  clearDocumentPreviewSlowTimer()
  documentPreviewVisible.value = false
  documentPreviewPdfUrl.value = ''
  documentPreviewUseIframe.value = false
}

function onDocumentPreviewReady() {
  clearDocumentPreviewSlowTimer()
}

function onDocumentPreviewError() {
  documentPreviewUseIframe.value = true
}

async function openDocumentPreview() {
  const doc = activeDocument.value
  if (!doc) return
  if (doc.conversion_status === 'pending' || doc.conversion_status === 'processing') {
    ElMessage.info(t('order.convertingWait'))
    return
  }
  if (doc.conversion_status === 'failed') {
    ElMessage.warning(t('order.convertFailed'))
    return
  }
  await loadDocuments({ silent: true })
  const fresh = activeDocument.value
  if (!fresh?.preview_pdf_url || fresh.conversion_status !== 'done') {
    ElMessage.warning(t('order.convertFailed'))
    return
  }
  documentPreviewUseIframe.value = false
  documentPreviewPdfUrl.value = fresh.preview_pdf_url
  documentPreviewVisible.value = true
}

async function downloadActiveDocument() {
  downloadingDoc.value = true
  try {
    await loadDocuments({ silent: true })
    const doc = activeDocument.value
    if (!doc?.file_url) {
      ElMessage.error(t('ordersheet.documentLoadFailed'))
      return
    }
    await downloadFile(doc.file_url, doc.original_name)
  } catch (e) {
    ElMessage.error(e?.message || t('common.downloadFailed'))
  } finally {
    downloadingDoc.value = false
  }
}

async function deleteActiveDocument() {
  const doc = activeDocument.value
  if (!doc) return
  try {
    await ElMessageBox.confirm(t('ordersheet.documentDeleteConfirm'), t('common.delete'))
  } catch {
    return
  }
  deletingDoc.value = true
  try {
    await ordersheetDocumentDeleteApi(doc.id)
    ElMessage.success(t('ordersheet.documentDeleted'))
    await loadDocuments()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.saveFailed'))
  } finally {
    deletingDoc.value = false
  }
}

function onSelectSheet(id) {
  applySheet(sheets.value.find((s) => s.id === id) || null)
}

async function deleteCurrentSheet() {
  const id = sheet.value?.id
  if (!id || !canDelete.value) return
  try {
    await ElMessageBox.confirm(t('ordersheet.deleteSheetConfirm'), t('ordersheet.deleteSheet'))
  } catch {
    return
  }
  deleting.value = true
  try {
    await ordersheetDeleteApi(id)
    dialogVisible.value = false
    ElMessage.success(t('ordersheet.deleted'))
    activeId.value = null
    sheet.value = null
    applySheet(null)
    await loadList()
    await loadDocuments()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.saveFailed'))
  } finally {
    deleting.value = false
  }
}

async function openDialog() {
  if (!sheet.value && canWrite.value) await createBlank()
  await loadDocuments({ silent: true })
  dialogVisible.value = true
}

function onDialogClosed() {
  stopPoll()
}

async function createBlank() {
  saving.value = true
  try {
    let customerDisplay = ''
    let endCustomerDisplay = ''
    let orderDate = ''
    let exportDate = ''
    try {
      const shared = sharedOrderDetail?.value
      const detail =
        shared && shared.id === props.orderId
          ? shared
          : (await orderDetailApi(props.orderId)).data
      const customerName =
        (detail?.customer_detail?.name_en || '').trim() ||
        (detail?.customer_detail?.name || '').trim()
      const endName =
        (detail?.end_customer_detail?.name_en || '').trim() ||
        (detail?.end_customer_detail?.name_ko || '').trim() ||
        (detail?.end_customer_detail?.name || '').trim()
      // Ordersheet 表头：客户与最终客户分列，不再拼成「客户(最终客户)」
      customerDisplay = customerName
      endCustomerDisplay = endName
      // DATE 取订单创建日期（非开始日期）
      orderDate = detail?.created_at ? String(detail.created_at).slice(0, 10) : ''
      exportDate = detail?.delivery_date || ''
    } catch {
      /* defaults left empty; backend fills */
    }
    const payload = {
      customer_display: customerDisplay,
      end_customer_display: endCustomerDisplay,
      order_date: orderDate || null,
      export_date: exportDate || null,
      status: 'draft',
      items: [],
    }
    const res = await ordersheetCreateApi(props.orderId, payload)
    ElMessage.success(t('ordersheet.created'))
    applySheet(res.data)
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.saveFailed'))
  } finally {
    saving.value = false
  }
}

function buildPayload(status) {
  return {
    customer_display: form.customer_display || '',
    end_customer_display: form.end_customer_display || '',
    order_date: form.order_date || null,
    export_date: form.export_date || null,
    export_method: form.export_method || '',
    note: form.note || '',
    design_issue: form.design_issue || '',
    status: status || form.status || 'draft',
    items: form.items.map((row, idx) => ({
      id: row.id || undefined,
      line_no: idx + 1,
      description: row.description || '',
      model_no: row.model_no || '',
      quantity: row.quantity === '' || row.quantity == null ? '0' : String(row.quantity),
      spare_quantity:
        row.spare_quantity === '' || row.spare_quantity == null
          ? '0'
          : String(row.spare_quantity),
      note_link: row.note_link || '',
      hs_code: row.hs_code || '',
      picture_text: row.picture_text || '',
      image_id: row.image_id ?? null,
    })),
  }
}

async function save(status) {
  if (!sheet.value?.id) {
    await createBlank()
    if (!sheet.value?.id) return
  }
  saving.value = true
  try {
    const res = await ordersheetUpdateApi(sheet.value.id, buildPayload(status))
    ElMessage.success(t('ordersheet.saved'))
    applySheet(res.data)
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.saveFailed'))
  } finally {
    saving.value = false
  }
}

function addItemRow() {
  if (sheetRef.value) sheetRef.value.appendRows([blankItem()])
  else form.items.push(blankItem())
}

async function ensureSheetId() {
  if (sheet.value?.id) return sheet.value.id
  const kept = form.items.slice()
  preserveSheetHistory = true
  try {
    await createBlank()
    if (sheet.value?.id) form.items.splice(0, form.items.length, ...kept)
    await sheetRef.value?.reload(form.items)
  } finally {
    preserveSheetHistory = false
  }
  return sheet.value?.id
}

async function uploadRowImage(row, file) {
  const id = await ensureSheetId()
  if (!id) throw new Error(t('ordersheet.saveFailed'))
  const res = await ordersheetUploadImageApi(id, file)
  row.image_id = res.data.id
  row.image_url = res.data.url
}

function clearRowImage(row) {
  row.image_id = null
  row.image_url = ''
}

function startPoll() {
  stopPoll()
  let ticks = 0
  registerPoll(
    osGenPollKey(),
    async () => {
      ticks += 1
      await loadList()
      const status = sheet.value?.generation_status
      if (status === 'done') {
        ElMessage.success(t('ordersheet.generateDone'))
        stopPoll()
        generating.value = false
        closeDocumentPreview()
        await loadDocuments({ preferNewest: true })
        emit('changed')
      } else if (status === 'failed') {
        ElMessage.error(sheet.value?.generation_error || t('ordersheet.generateFailed'))
        stopPoll()
        generating.value = false
      } else if (ticks >= 40) {
        stopPoll()
        generating.value = false
      }
    },
    { maxTicks: 40 },
  )
}

async function generateDocument() {
  if (!sheet.value?.id) {
    ElMessage.warning(t('ordersheet.saveFirst'))
    return
  }
  if (!form.items.length) {
    ElMessage.warning(t('ordersheet.needItems'))
    return
  }
  await save(form.status || 'draft')
  if (!sheet.value?.id) return
  generating.value = true
  closeDocumentPreview()
  try {
    const res = await ordersheetGenerateDocumentApi(sheet.value.id)
    ElMessage.success(t('ordersheet.generateQueued'))
    applySheet({
      ...sheet.value,
      generation_status: res.data?.generation_status || 'pending',
    })
    startPoll()
  } catch (e) {
    generating.value = false
    ElMessage.error(e?.message || t('ordersheet.generateFailed'))
  }
}

async function openEditById(id) {
  await loadList()
  const target =
    sheets.value.find((item) => item.id === id) || sheets.value[0] || null
  if (!target) return
  applySheet(target)
  await loadDocuments({ preferNewest: true, silent: true })
  dialogVisible.value = true
  if (['pending', 'processing'].includes(target.generation_status)) {
    generating.value = true
    startPoll()
  }
}

async function onSmartConfirmed(result) {
  await loadList()
  const created = sheets.value.find((item) => item.id === result.result_ordersheet)
  if (created) applySheet(created)
  await loadDocuments({ preferNewest: true })
  if (['pending', 'processing'].includes(sheet.value?.generation_status)) {
    generating.value = true
    startPoll()
  }
  dialogVisible.value = true
  emit('changed')
}

function onOpenPair(result) {
  emit('open-pair', result)
}

defineExpose({ openEditById })

watch(
  () => props.orderId,
  () => {
    stopPoll()
    stopDocumentPoll()
    applySheet(null)
    documents.value = []
    activeDocumentId.value = null
    loadList()
  },
  { immediate: true },
)

watch(dialogVisible, (open) => {
  if (!open) sheetFullscreen.value = false
})

onBeforeUnmount(() => {
  stopPoll()
  stopDocumentPoll()
  clearDocumentPreviewSlowTimer()
})
</script>

<style scoped>
.os-panel {
  display: grid;
  gap: 12px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.head-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}
.os-summary-line {
  font-size: 13px;
}
.os-document-zone {
  border: 1px solid var(--el-border-color, #dcdfe6);
  border-radius: 10px;
  padding: 12px;
}
.os-document-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}
.os-document-head h4 {
  margin: 0;
}
.os-document-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.os-document-name {
  margin: 0;
  word-break: break-all;
}
.converting-hint {
  margin: 6px 0 0;
}
.os-document-preview-body {
  min-height: 60vh;
}
.os-preview-iframe {
  width: 100%;
  min-height: 60vh;
  border: 0;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 16px;
}
.form-grid .span-2 {
  grid-column: span 2;
}
.toolbar-actions {
  display: flex;
  gap: 8px;
}
.sheet-hint {
  margin: 4px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.dialog-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
}
.footer-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
.os-import-input {
  display: none;
}
@media (max-width: 768px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
  .form-grid .span-2 {
    grid-column: auto;
  }
  .dialog-footer {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
