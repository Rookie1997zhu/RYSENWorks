<template>
  <section class="bom-panel panel-inner">
    <div class="section-head">
      <h3>{{ t('bom.title') }}</h3>
      <div class="head-actions">
        <el-button v-if="canCreate" size="small" type="primary" @click="openDialog">
          {{ t('bom.open') }}
        </el-button>
        <el-button
          v-if="canCreate"
          size="small"
          type="primary"
          plain
          @click="smartImportVisible = true"
        >
          {{ t('bom.smartImport') }}
        </el-button>
        <el-button v-if="canCreate && bom" size="small" @click="createAnother">
          {{ t('bom.create') }}
        </el-button>
        <el-button
          v-if="canDelete && bom"
          size="small"
          type="danger"
          plain
          :loading="deleting"
          @click="deleteCurrentBom"
        >
          {{ t('bom.deleteBom') }}
        </el-button>
        <el-upload
          v-if="canEdit"
          multiple
          :show-file-list="false"
          accept=".xlsx,.xls,.csv"
          :disabled="importing"
          :http-request="onImportBom"
        >
          <el-button size="small" :loading="importing">{{ t('bom.import') }}</el-button>
        </el-upload>
        <el-select
          v-if="boms.length >= 1"
          v-model="activeId"
          size="small"
          style="width: 180px"
          @change="onSelectBom"
        >
          <el-option
            v-for="b in boms"
            :key="b.id"
            :label="bomOptionLabel(b)"
            :value="b.id"
          />
        </el-select>
      </div>
    </div>
    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>
    <EmptyState v-else-if="!bom" :text="t('bom.empty')" />
    <div v-else class="bom-summary-line muted">
      {{ bom.title }} · {{ statusLabel(bom.status) }} · {{ genLabel(bom.generation_status) }}
    </div>

    <div class="bom-document-zone">
      <div class="bom-document-head">
        <h4>{{ t('bom.documentZone') }}</h4>
      </div>
      <div v-if="documentsLoading" class="muted">{{ t('common.loading') }}</div>
      <EmptyState v-else-if="!documents.length" :text="t('bom.documentEmpty')" />
      <ul v-else class="bom-document-list">
        <li v-for="doc in documents" :key="doc.id" class="bom-document-row">
          <div class="bom-document-main">
            <p class="bom-document-name">{{ doc.original_name }}</p>
            <p
              v-if="['pending', 'processing'].includes(doc.conversion_status)"
              class="muted converting-hint"
            >
              {{ t('order.converting') }}
            </p>
            <p v-else-if="doc.conversion_status === 'failed'" class="muted converting-hint">
              {{ t('order.convertFailed') }}
            </p>
          </div>
          <div class="bom-document-actions">
            <el-button
              size="small"
              plain
              :disabled="!canPreviewDocument(doc)"
              @click="openDocumentPreview(doc)"
            >
              {{ t('bom.preview') }}
            </el-button>
            <el-button
              size="small"
              plain
              :loading="downloadingDocId === doc.id"
              @click="downloadDocument(doc)"
            >
              {{ t('order.download') }}
            </el-button>
            <el-button
              v-if="canWrite"
              size="small"
              plain
              type="danger"
              :loading="deletingDocId === doc.id"
              @click="deleteDocument(doc)"
            >
              {{ t('common.delete') }}
            </el-button>
          </div>
        </li>
      </ul>
    </div>

    <el-dialog
      v-model="documentPreviewVisible"
      :title="documentPreviewTitle"
      class="responsive-dialog preview-dialog"
      width="80%"
      destroy-on-close
      append-to-body
      @closed="onDocumentPreviewClosed"
    >
      <div class="bom-document-preview-body">
        <PdfViewer
          v-if="documentPreviewVisible && documentPreviewPdfUrl && !documentPreviewUseIframe"
          :url="documentPreviewPdfUrl"
          @ready="onDocumentPreviewReady"
          @error="onDocumentPreviewError"
        />
        <iframe
          v-else-if="documentPreviewVisible && documentPreviewPdfUrl && documentPreviewUseIframe"
          :src="documentPreviewPdfUrl"
          class="bom-preview-iframe"
          title="bom-preview"
          @load="onDocumentPreviewReady"
        />
        <div v-if="documentPreviewSlow" class="bom-preview-fallback">
          <p class="muted">{{ t('order.previewSlow') }}</p>
          <div class="bom-preview-fallback-actions">
            <el-button size="small" @click="openDocumentPreviewInNewTab">
              {{ t('order.openInNewTab') }}
            </el-button>
            <el-button
              size="small"
              type="primary"
              :loading="downloadingDocId === activeDocument?.id"
              :disabled="!activeDocument"
              @click="downloadDocument(activeDocument)"
            >
              {{ t('order.download') }}
            </el-button>
          </div>
        </div>
      </div>
    </el-dialog>

    <DocumentEditorShell
      v-model="dialogVisible"
      :title="t('bom.dialogTitle')"
      :default-open="infoDefaultOpen"
    >
      <template #status>
        <el-tag :type="form.status === 'confirmed' ? 'success' : 'info'">
          {{ statusLabel(form.status) }}
        </el-tag>
        <span class="muted">
          {{ t('bom.generationStatus') }}: {{ genLabel(bom?.generation_status || form._gen) }}
        </span>
      </template>
      <template v-if="canWrite" #actions>
        <el-button :loading="saving" @click="save('draft')">{{ t('bom.saveDraft') }}</el-button>
        <el-button type="primary" :loading="saving" @click="save('confirmed')">
          {{ t('bom.saveConfirm') }}
        </el-button>
        <el-button type="success" :loading="generating" @click="generateDocument">
          {{ t('bom.generateDocument') }}
        </el-button>
      </template>
      <template #info>
        <el-collapse-item name="info">
          <template #title>
            {{ t('common.basicInfo') }}
            <span v-if="infoSummary" class="doc-editor-summary">{{ infoSummary }}</span>
          </template>
          <el-form label-position="top" class="bom-form" @submit.prevent>
            <div class="doc-editor-fields">
              <el-form-item :label="t('bom.title')">
                <el-input v-model="form.title" :disabled="!canWrite" />
              </el-form-item>
              <el-form-item :label="t('bom.version')">
                <el-input v-model="form.version" :disabled="!canWrite" />
              </el-form-item>
              <el-form-item :label="t('bom.docDate')">
                <el-date-picker
                  v-model="form.doc_date"
                  type="date"
                  value-format="YYYY-MM-DD"
                  :disabled="!canWrite"
                  style="width: 100%"
                />
              </el-form-item>
              <el-form-item :label="t('bom.author')">
                <el-input v-model="form.author" :disabled="!canWrite" />
              </el-form-item>
              <el-form-item :label="t('bom.planQuantity')">
                <el-input v-model="form.plan_quantity" :disabled="!canWrite" />
              </el-form-item>
              <el-form-item :label="t('bom.salePrice')">
                <el-input v-model="form.sale_price" :disabled="!canWrite" />
              </el-form-item>
              <el-form-item :label="t('bom.exchangeRate')">
                <el-input v-model="form.exchange_rate" :disabled="!canWrite" />
              </el-form-item>
            </div>
          </el-form>
        </el-collapse-item>
      </template>
      <template #toolbar>
        <h4>{{ t('bom.items') }}</h4>
        <div v-if="canWrite" class="toolbar-actions">
          <el-button size="small" @click="pickerVisible = true">{{ t('bom.pickStock') }}</el-button>
          <el-button size="small" @click="addItemRow">{{ t('bom.addItem') }}</el-button>
          <el-button size="small" @click="addGroupRow">{{ t('bom.addGroup') }}</el-button>
          <el-button size="small" @click="addProductRow">{{ t('bom.addProduct') }}</el-button>
          <el-button size="small" @click="smartImportVisible = true">{{ t('bom.smartImport') }}</el-button>
          <el-button size="small" :loading="workbookImporting" @click="triggerWorkbookImport">{{ t('bom.importWorkbook') }}</el-button>
          <input ref="workbookImportInputRef" class="bom-workbook-import-input" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" @change="onWorkbookImportFile" />
        </div>
        <p v-if="canWrite" class="sheet-hint sheet-hint-full">{{ t('sheet.hint') }}</p>
      </template>
      <template #table="{ tableHeight }">
        <UniverSheet
          v-if="dialogVisible"
          ref="sheetRef"
          :height="tableHeight"
          :columns="sheetColumns"
          :items="form.items"
          :can-write="canWrite"
          :blank-item="blankItem"
          :recalc-row="recalcRow"
          :is-group-row="isGroupRow"
          :upload-image="uploadRowImage"
          :clear-image="clearRowImage"
          @items-change="onSheetItems"
        />
      </template>
      <template #extra>
        <h4 class="sub-title">{{ t('bom.summary') }}</h4>
        <div class="summary-grid">
          <div><span class="label">{{ t('bom.mc') }}</span><strong>{{ summary.mc }}</strong></div>
          <div><span class="label">{{ t('bom.salePrice') }}</span><strong>{{ summary.sale_price }}</strong></div>
          <div><span class="label">{{ t('bom.unitBenefit') }}</span><strong>{{ summary.unit_benefit }}</strong></div>
          <div><span class="label">{{ t('bom.marginRate') }}</span><strong>{{ summary.margin_rate }}</strong></div>
          <div><span class="label">{{ t('bom.totalBenefit') }}</span><strong>{{ summary.total_benefit }}</strong></div>
          <div><span class="label">{{ t('bom.kPrice') }} (MC)</span><strong>{{ summary.mc_k }}</strong></div>
        </div>
      </template>
    </DocumentEditorShell>

    <StockItemPicker v-model="pickerVisible" @confirm="onPickStock" />
    <BomSmartImportDialog
      v-model="smartImportVisible"
      :order-id="orderId"
      @confirmed="onSmartImportConfirmed"
    />
  </section>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import StockItemPicker from '@/components/StockItemPicker.vue'
import BomSmartImportDialog from '@/components/BomSmartImportDialog.vue'
import DocumentEditorShell from '@/components/DocumentEditorShell.vue'
import EmptyState from '@/components/EmptyState.vue'

const UniverSheet = defineAsyncComponent(() => import('@/components/UniverSheet.vue'))
import {
  bomCreateApi,
  bomDeleteApi,
  bomDocumentDeleteApi,
  bomDocumentImportApi,
  bomDocumentListApi,
  bomGenerateDocumentApi,
  bomImportWorkbookApi,
  bomListApi,
  bomUpdateApi,
  bomUploadImageApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import { downloadFile } from '@/utils/fileDownload'
import { registerPoll, unregisterPoll } from '@/utils/pollScheduler'

const PdfViewer = defineAsyncComponent(() => import('@/components/PdfViewer.vue'))

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})

const emit = defineEmits(['changed'])

const { t } = useI18n()
const auth = useAuthStore()
const canCreate = computed(() => auth.can('bom.create'))
const canEdit = computed(() => auth.can('bom.edit'))
const canDelete = computed(() => auth.can('bom.delete'))
const canWrite = computed(() => canEdit.value || canCreate.value)

const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const generating = ref(false)
const workbookImporting = ref(false)
const workbookImportInputRef = ref(null)
const smartImportVisible = ref(false)
const pollingBomIds = new Set()
const importing = ref(false)
let importInFlight = 0
let importHadSuccess = false
const dialogVisible = ref(false)
const sheetRef = ref(null)
const infoDefaultOpen = ref([])
const pickerVisible = ref(false)
const boms = ref([])
const activeId = ref(null)
const bom = ref(null)

const documents = ref([])
const documentsLoading = ref(false)
const activeDocumentId = ref(null)
const downloadingDocId = ref(null)
const deletingDocId = ref(null)
const documentPreviewVisible = ref(false)
const documentPreviewPdfUrl = ref('')
const documentPreviewUseIframe = ref(false)
const documentPreviewSlow = ref(false)
let documentPreviewSlowTimer = null

const activeDocument = computed(
  () => documents.value.find((d) => d.id === activeDocumentId.value) || null,
)

function canPreviewDocument(doc) {
  return Boolean(doc && doc.conversion_status === 'done' && doc.preview_pdf_url)
}

const documentPreviewTitle = computed(() => {
  const name = activeDocument.value?.original_name
  return name ? `${t('bom.previewTitle')} · ${name}` : t('bom.previewTitle')
})

const form = reactive(blankForm())
const infoSummary = computed(() => {
  const parts = []
  if (form.version) parts.push(form.version)
  if (form.doc_date) parts.push(form.doc_date)
  if (form.plan_quantity) parts.push(`${t('bom.planQuantity')} ${form.plan_quantity}`)
  return parts.join(' · ')
})

function blankForm() {
  return {
    title: '',
    version: 'V 1.0P',
    doc_date: '',
    author: '',
    status: 'draft',
    plan_quantity: '',
    sale_price: '',
    exchange_rate: '',
    remark: '',
    items: [],
    _gen: 'idle',
  }
}

function blankItem(overrides = {}) {
  return {
    id: null,
    line_no: 1,
    row_type: 'item',
    seq_no: '',
    stock_item: null,
    image_id: null,
    image_url: '',
    part_name: '',
    group_label: '',
    level: 0,
    type1: '',
    type_note: '',
    official_vendor: '',
    description: '',
    material_note: '',
    ref_no: '',
    quantity: '',
    unit_price: '',
    amount: '',
    content_note: '',
    vendor_name: '',
    vendor_contact: '',
    vendor_phone: '',
    remark: '',
    ...overrides,
  }
}

function toNum(v) {
  if (v === '' || v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function recalcRow(row) {
  if (row.row_type === 'group') {
    row.amount = ''
    return
  }
  const qty = toNum(row.quantity)
  const price = toNum(row.unit_price)
  if (qty != null && price != null) {
    row.amount = (qty * price).toFixed(5)
  } else {
    row.amount = ''
  }
}

const summary = computed(() => {
  let mc = 0
  for (const row of form.items) {
    if (row.row_type === 'group') continue
    const a = toNum(row.amount)
    if (a != null) mc += a
  }
  const sale = toNum(form.sale_price)
  const qty = toNum(form.plan_quantity)
  const rate = toNum(form.exchange_rate)
  const unitBenefit = sale != null ? sale - mc : null
  const marginRate = sale && unitBenefit != null ? unitBenefit / sale : null
  const totalBenefit = unitBenefit != null && qty != null ? unitBenefit * qty : null
  const fmt = (v, digits = 5) => (v == null || Number.isNaN(v) ? '—' : Number(v).toFixed(digits))
  return {
    mc: fmt(mc),
    sale_price: fmt(sale),
    unit_benefit: fmt(unitBenefit),
    margin_rate: marginRate == null ? '—' : `${(marginRate * 100).toFixed(2)}%`,
    total_benefit: fmt(totalBenefit),
    mc_k: rate != null ? fmt(mc * rate) : '—',
  }
})

function statusLabel(status) {
  return status === 'confirmed' ? t('bom.confirmed') : t('bom.draft')
}

function genLabel(status) {
  const key = `bom.gen.${status || 'idle'}`
  return t(key)
}

let preserveSheetHistory = false

function applyBom(s) {
  bom.value = s
  activeId.value = s?.id || null
  const base = blankForm()
  if (!s) {
    Object.assign(form, base)
    form.items = []
    if (!preserveSheetHistory) sheetRef.value?.reload(form.items)
    return
  }
  Object.keys(base).forEach((key) => {
    if (key === 'items' || key === '_gen') return
    form[key] = s[key] ?? base[key]
  })
  form._gen = s.generation_status || 'idle'
  form.items = (s.items || []).map((it) => {
    const row = blankItem({ ...it })
    row.image_id = it.image_id ?? null
    row.image_url = it.image_url || it.stock_item_detail?.image_url || ''
    recalcRow(row)
    return row
  })
  if (!preserveSheetHistory) sheetRef.value?.reload(form.items)
}

function onSheetItems(items) {
  form.items = items
}

async function loadList() {
  loading.value = true
  try {
    const res = await bomListApi(props.orderId)
    boms.value = res.data || []
    if (boms.value.length) {
      const current = boms.value.find((b) => b.id === activeId.value) || boms.value[0]
      applyBom(current)
    } else {
      applyBom(null)
    }
  } catch (e) {
    ElMessage.error(e?.message || t('bom.loadFailed'))
  } finally {
    loading.value = false
  }
}

function bomDocPollKey() {
  return `bom-doc:${props.orderId}`
}

function bomOptionLabel(item) {
  const title = (item?.title || '').trim()
  if (title) return title
  const version = (item?.version || '').trim()
  if (version) return version
  return `#${item.id}`
}

function bomGenPollKey(bomId) {
  return `bom-gen:${props.orderId}:${bomId}`
}

function stopDocumentPoll() {
  unregisterPoll(bomDocPollKey())
}

function startDocumentPollIfNeeded() {
  stopDocumentPoll()
  const needsPoll = documents.value.some((d) =>
    ['pending', 'processing'].includes(d.conversion_status),
  )
  if (!needsPoll) return
  registerPoll(
    bomDocPollKey(),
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

async function loadDocuments({ silent = false } = {}) {
  if (!silent) documentsLoading.value = true
  try {
    const res = await bomDocumentListApi(props.orderId)
    documents.value = res.data || []
    if (!documents.value.length) {
      activeDocumentId.value = null
      closeDocumentPreview()
      return
    }
    const keep =
      documents.value.find((d) => d.id === activeDocumentId.value) || documents.value[0]
    activeDocumentId.value = keep.id
    startDocumentPollIfNeeded()
  } catch (e) {
    if (!silent) ElMessage.error(e?.message || t('bom.documentLoadFailed'))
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

function startDocumentPreviewSlowWatch() {
  clearDocumentPreviewSlowTimer()
  documentPreviewSlow.value = false
  documentPreviewSlowTimer = setTimeout(() => {
    documentPreviewSlow.value = true
  }, 8000)
}

function closeDocumentPreview() {
  clearDocumentPreviewSlowTimer()
  documentPreviewVisible.value = false
  documentPreviewPdfUrl.value = ''
  documentPreviewUseIframe.value = false
  documentPreviewSlow.value = false
}

function onDocumentPreviewClosed() {
  clearDocumentPreviewSlowTimer()
  documentPreviewPdfUrl.value = ''
  documentPreviewUseIframe.value = false
  documentPreviewSlow.value = false
}

function onDocumentPreviewReady() {
  clearDocumentPreviewSlowTimer()
  documentPreviewSlow.value = false
}

function onDocumentPreviewError() {
  // 与附件预览一致：PdfViewer 失败后改 iframe，不立刻关弹窗
  documentPreviewUseIframe.value = true
  startDocumentPreviewSlowWatch()
}

function openDocumentPreviewInNewTab() {
  const url = documentPreviewPdfUrl.value
  if (url) window.open(url, '_blank', 'noopener')
}

async function openDocumentPreview(doc) {
  if (!doc) return
  activeDocumentId.value = doc.id

  const status = doc.conversion_status
  if (status === 'pending' || status === 'processing') {
    ElMessage.info(t('order.convertingWait'))
    return
  }
  if (status === 'failed') {
    ElMessage.warning(t('order.convertFailed'))
    return
  }

  // 打开前静默刷新，降低签名 URL 过期导致空白的概率
  await loadDocuments({ silent: true })
  const fresh = activeDocument.value
  if (!fresh?.preview_pdf_url || fresh.conversion_status !== 'done') {
    if (['pending', 'processing'].includes(fresh?.conversion_status)) {
      ElMessage.info(t('order.convertingWait'))
    } else {
      ElMessage.warning(t('order.convertFailed'))
    }
    return
  }

  documentPreviewUseIframe.value = false
  documentPreviewSlow.value = false
  documentPreviewPdfUrl.value = fresh.preview_pdf_url
  documentPreviewVisible.value = true
  startDocumentPreviewSlowWatch()
}

function isAllowedBomFile(file) {
  const name = (file?.name || '').toLowerCase()
  return name.endsWith('.xlsx') || name.endsWith('.xls') || name.endsWith('.csv')
}

async function onImportBom(opt) {
  const file = opt?.file
  if (!file) return
  if (!isAllowedBomFile(file)) {
    ElMessage.warning(`${file.name}：${t('bom.importInvalidType')}`)
    return
  }
  if (importInFlight === 0) importHadSuccess = false
  importInFlight += 1
  importing.value = true
  try {
    await bomDocumentImportApi(props.orderId, file)
    importHadSuccess = true
    ElMessage.success(`${file.name}：${t('bom.importSuccess')}`)
  } catch (e) {
    ElMessage.error(`${file.name}：${e?.message || t('bom.saveFailed')}`)
  } finally {
    importInFlight -= 1
    if (importInFlight === 0) {
      importing.value = false
      if (importHadSuccess) {
        await loadDocuments()
        emit('changed')
      }
    }
  }
}

async function downloadDocument(doc) {
  if (!doc?.file_url) return
  downloadingDocId.value = doc.id
  try {
    await downloadFile(doc.file_url, doc.original_name)
  } catch (e) {
    ElMessage.error(e?.message || t('common.downloadFailed'))
  } finally {
    downloadingDocId.value = null
  }
}

async function deleteDocument(doc) {
  if (!doc) return
  try {
    await ElMessageBox.confirm(t('bom.documentDeleteConfirm'), t('common.delete'))
  } catch {
    return
  }
  deletingDocId.value = doc.id
  try {
    await bomDocumentDeleteApi(doc.id)
    ElMessage.success(t('bom.documentDeleted'))
    await loadDocuments()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  } finally {
    deletingDocId.value = null
  }
}

function syncGenerating() {
  generating.value = Boolean(activeId.value && pollingBomIds.has(activeId.value))
}

function onSelectBom(id) {
  const current = boms.value.find((b) => b.id === id)
  applyBom(current || null)
  syncGenerating()
}

async function openDialog() {
  const creating = !bom.value && canWrite.value
  if (creating) await createBlank()
  infoDefaultOpen.value = creating ? ['info'] : []
  if (bom.value) {
    await loadDocuments({ silent: true })
    dialogVisible.value = true
  }
}

async function createAnother() {
  await createBlank()
  infoDefaultOpen.value = ['info']
  if (bom.value?.id) dialogVisible.value = true
}

async function deleteCurrentBom() {
  const id = bom.value?.id
  if (!id) return
  try {
    await ElMessageBox.confirm(t('bom.deleteBomConfirm'), t('bom.deleteBom'))
  } catch {
    return
  }
  deleting.value = true
  try {
    await bomDeleteApi(id)
    stopPoll(id)
    dialogVisible.value = false
    ElMessage.success(t('bom.deleted'))
    activeId.value = null
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  } finally {
    deleting.value = false
  }
}

async function createBlank() {
  saving.value = true
  try {
    const res = await bomCreateApi(props.orderId, {
      title: '',
      version: 'V 1.0P',
      status: 'draft',
      items: [],
    })
    ElMessage.success(t('bom.created'))
    applyBom(res.data)
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  } finally {
    saving.value = false
  }
}

function buildPayload(status) {
  return {
    title: form.title,
    version: form.version,
    doc_date: form.doc_date || null,
    author: form.author,
    status: status || form.status || 'draft',
    plan_quantity: toNum(form.plan_quantity),
    sale_price: toNum(form.sale_price),
    exchange_rate: toNum(form.exchange_rate),
    remark: form.remark || '',
    items: form.items.map((row, idx) => ({
      id: row.id || undefined,
      line_no: idx + 1,
      row_type: row.row_type || 'item',
      seq_no: row.seq_no || '',
      group_label: row.group_label || '',
      level: Number(row.level) || 0,
      stock_item: row.stock_item || null,
      image_id: row.image_id || null,
      part_name: row.part_name || '',
      description: row.description || '',
      material_note: row.material_note || '',
      ref_no: row.ref_no || '',
      type1: row.type1 || '',
      type_note: row.type_note || '',
      official_vendor: row.official_vendor || '',
      quantity: row.row_type === 'group' ? 0 : toNum(row.quantity) ?? 0,
      unit_price:
        row.row_type === 'group' || row.row_type === 'product'
          ? 0
          : toNum(row.unit_price) ?? 0,
      content_note: row.content_note || '',
      vendor_name: row.vendor_name || '',
      vendor_contact: row.vendor_contact || '',
      vendor_phone: row.vendor_phone || '',
      remark: row.remark || '',
    })),
  }
}

async function save(status) {
  if (!bom.value?.id) {
    await createBlank()
    if (!bom.value?.id) return
  }
  saving.value = true
  try {
    const res = await bomUpdateApi(bom.value.id, buildPayload(status))
    ElMessage.success(t('bom.saved'))
    applyBom(res.data)
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  } finally {
    saving.value = false
  }
}

function addSheetRows(rows) {
  if (sheetRef.value) {
    sheetRef.value.appendRows(rows)
    return
  }
  form.items.push(...rows)
}

function addItemRow() {
  addSheetRows([blankItem({ seq_no: String(form.items.filter((r) => r.row_type === 'item').length + 1) })])
}

function addGroupRow() {
  addSheetRows([blankItem({ row_type: 'group', part_name: t('bom.groupRow') })])
}

function addProductRow() {
  addSheetRows([blankItem({ row_type: 'product', part_name: t('bom.productRow'), quantity: '' })])
}

function triggerWorkbookImport() {
  workbookImportInputRef.value?.click()
}

async function onWorkbookImportFile(event) {
  const file = event?.target?.files?.[0]
  if (workbookImportInputRef.value) workbookImportInputRef.value.value = ''
  if (!file) return
  if (!(file.name || '').toLowerCase().endsWith('.xlsx')) {
    ElMessage.error(t('bom.importInvalidType'))
    return
  }
  workbookImporting.value = true
  try {
    const res = await bomImportWorkbookApi(props.orderId, file)
    ElMessage.success(t('bom.importWorkbookSuccess'))
    applyBom(res.data)
    await loadList()
    emit('changed')
    if (!dialogVisible.value) dialogVisible.value = true
  } catch (e) {
    if (e?.code === 'BOM_IMPORT_NONSTANDARD') {
      ElMessage.warning(e.message || t('bom.smartImportUseInstead'))
      smartImportVisible.value = true
    } else {
      ElMessage.error(e?.message || t('bom.importFailed'))
    }
  } finally {
    workbookImporting.value = false
  }
}

async function onSmartImportConfirmed(bomData) {
  applyBom(bomData)
  await loadList()
  emit('changed')
  if (!dialogVisible.value) dialogVisible.value = true
}

function isGroupRow(row) {
  return row?.row_type === 'group' || row?.row_type === 'product'
}

const sheetColumns = computed(() => [
  { key: 'seq_no', label: t('bom.seqNo'), type: 'text', width: 76, fixed: true, groupEditable: true },
  { key: 'part_name', label: t('bom.partName'), type: 'text', width: 180, fixed: true, groupEditable: true },
  { key: 'image', label: t('bom.image'), type: 'image', width: 120 },
  { key: 'description', label: t('bom.description'), type: 'text', minWidth: 180, multiline: true },
  { key: 'material_note', label: t('bom.materialNote'), type: 'text', minWidth: 132 },
  { key: 'ref_no', label: t('bom.refNo'), type: 'text', width: 108 },
  { key: 'level', label: t('bom.level'), type: 'number', width: 72 },
  { key: 'type1', label: t('bom.type1'), type: 'text', width: 100 },
  { key: 'official_vendor', label: t('bom.officialVendor'), type: 'text', width: 120 },
  { key: 'quantity', label: t('bom.quantity'), type: 'number', width: 96 },
  { key: 'unit_price', label: t('bom.unitPrice'), type: 'number', width: 108 },
  { key: 'amount', label: t('bom.amount'), type: 'computed', width: 108, display: (row) => (row.row_type === 'group' || row.row_type === 'product' ? '' : row.amount || '') },
  { key: 'content_note', label: t('bom.contentNote'), type: 'text', width: 108 },
  { key: 'vendor_name', label: t('bom.vendorName'), type: 'text', minWidth: 132 },
  { key: 'vendor_contact', label: t('bom.vendorContact'), type: 'text', width: 120 },
  { key: 'vendor_phone', label: t('bom.vendorPhone'), type: 'text', width: 120 },
  { key: 'remark', label: t('bom.remark'), type: 'text', minWidth: 120 },
])

function onPickStock(stocks) {
  addSheetRows(stocks.map((s) => blankItem({
    stock_item: s.id,
    part_name: s.product_detail?.name || '',
    description: s.model_no || '',
    vendor_name: s.supplier_name || '',
    image_url: s.image_url || '',
    quantity: '1',
    unit_price: '',
  })))
}

async function ensureBomId() {
  if (bom.value?.id) return bom.value.id
  const kept = form.items.slice()
  preserveSheetHistory = true
  try {
    await createBlank()
    if (bom.value?.id) form.items.splice(0, form.items.length, ...kept)
    await sheetRef.value?.reload(form.items)
  } finally {
    preserveSheetHistory = false
  }
  return bom.value?.id
}

async function uploadRowImage(row, file) {
  const bomId = await ensureBomId()
  if (!bomId) throw new Error(t('bom.saveFailed'))
  const res = await bomUploadImageApi(bomId, file)
  row.image_id = res.data.id
  row.image_url = res.data.url
}

function clearRowImage(row) {
  row.image_id = null
  row.image_url = ''
}

function stopPoll(bomId) {
  if (bomId) {
    unregisterPoll(bomGenPollKey(bomId))
    pollingBomIds.delete(bomId)
  } else {
    for (const id of pollingBomIds) unregisterPoll(bomGenPollKey(id))
    pollingBomIds.clear()
  }
  syncGenerating()
}

function startPoll(bomId) {
  stopPoll(bomId)
  pollingBomIds.add(bomId)
  syncGenerating()
  let ticks = 0
  registerPoll(
    bomGenPollKey(bomId),
    async () => {
      ticks += 1
      const res = await bomListApi(props.orderId)
      const list = res.data || []
      boms.value = list
      const target = list.find((item) => item.id === bomId) || null
      if (activeId.value === bomId) applyBom(target || list[0] || null)
      const status = target?.generation_status
      if (status === 'done') {
        ElMessage.success(t('bom.generateDone'))
        stopPoll(bomId)
        await loadDocuments()
        emit('changed')
      } else if (status === 'failed') {
        ElMessage.error(target?.generation_error || t('bom.generateFailed'))
        stopPoll(bomId)
      } else if (!target || ticks >= 40) {
        stopPoll(bomId)
      }
    },
    { maxTicks: 40 },
  )
}

async function generateDocument() {
  if (!bom.value?.id) {
    ElMessage.warning(t('bom.saveFirst'))
    return
  }
  if (!form.items.length) {
    ElMessage.warning(t('bom.needItems'))
    return
  }
  await save(form.status || 'draft')
  if (!bom.value?.id) return
  generating.value = true
  try {
    const res = await bomGenerateDocumentApi(bom.value.id)
    ElMessage.success(t('bom.generateQueued'))
    applyBom({ ...bom.value, generation_status: res.data?.generation_status || 'pending' })
    startPoll(bom.value.id)
  } catch (e) {
    generating.value = false
    ElMessage.error(e?.message || t('bom.generateFailed'))
  }
}

watch(
  () => props.orderId,
  () => {
    stopPoll()
    stopDocumentPoll()
    activeId.value = null
    activeDocumentId.value = null
    documents.value = []
    loadList()
    loadDocuments()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  stopPoll()
  stopDocumentPoll()
  clearDocumentPreviewSlowTimer()
})
</script>

<style scoped>
.bom-panel {
  margin-bottom: 12px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.section-head h3 {
  margin: 0;
  font-size: 15px;
}
.head-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}
.bom-summary-line {
  font-size: 13px;
}
.bom-document-zone {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 10px;
  background: #fafbfc;
}
.bom-document-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.bom-document-head h4 {
  margin: 0;
  font-size: 14px;
}
.bom-document-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.bom-document-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding-top: 8px;
  border-top: 1px solid var(--erp-border, #e5e7eb);
}
.bom-document-row:first-child {
  padding-top: 0;
  border-top: none;
}
.bom-document-main {
  min-width: 0;
  flex: 1;
}
.bom-document-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.bom-document-name {
  margin: 0 0 4px;
  font-size: 13px;
  font-weight: 600;
  word-break: break-all;
}
.converting-hint {
  margin: 0;
  font-size: 12px;
}
.bom-document-preview-body {
  min-height: 240px;
}
.bom-preview-iframe {
  width: 100%;
  height: calc(92vh - 140px);
  border: none;
  border-radius: 8px;
  background: #f8fafc;
}
.bom-preview-fallback {
  margin-top: 12px;
  padding: 12px;
  border: 1px dashed var(--erp-border, #e5e7eb);
  border-radius: 8px;
  background: #fafafa;
}
.bom-preview-fallback-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.muted {
  color: var(--el-text-color-secondary);
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(140px, 1fr));
  gap: 8px 12px;
}
.items-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 12px 0 8px;
}
.items-toolbar h4,
.sub-title {
  margin: 0 0 8px;
  font-size: 14px;
}
.toolbar-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.items-table-host {
  height: 100%;
}
.items-table :deep(.is-group input) {
  font-weight: 700;
}
.items-table :deep(.el-table__header th) {
  background: #92d050 !important;
}
.items-table :deep(.el-table__header .cell) {
  white-space: pre-line;
  line-height: 1.25;
  text-align: center;
  font-weight: 700;
  color: #111;
}
.img-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
}
.row-thumb {
  width: 64px;
  height: 64px;
  border-radius: 4px;
}
.sheet-hint-full {
  flex: 1 0 100%;
  margin: 0;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(160px, 1fr));
  gap: 8px 16px;
  margin-bottom: 8px;
}
.summary-grid .label {
  display: block;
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
}
@media (max-width: 900px) {
  .form-grid,
  .summary-grid {
    grid-template-columns: 1fr 1fr;
  }
}
.bom-workbook-import-input { display: none; }
</style>
