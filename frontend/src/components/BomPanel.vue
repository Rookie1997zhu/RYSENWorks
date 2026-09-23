<template>
  <section class="bom-panel panel-inner">
    <div class="section-head">
      <h3>{{ t('bom.title') }}</h3>
      <div class="head-actions">
        <el-button v-if="canCreate" size="small" type="primary" @click="openDialog">
          {{ t('bom.open') }}
        </el-button>
        <el-upload
          v-if="canEdit"
          :show-file-list="false"
          accept=".xlsx,.xls,.csv"
          :disabled="importing"
          :http-request="onImportBom"
        >
          <el-button size="small" :loading="importing">{{ t('bom.import') }}</el-button>
        </el-upload>
        <el-select
          v-if="boms.length > 1"
          v-model="activeId"
          size="small"
          style="width: 160px"
          @change="onSelectBom"
        >
          <el-option
            v-for="b in boms"
            :key="b.id"
            :label="`#${b.id} ${b.version || ''}`"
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
        <div class="bom-document-actions">
          <el-select
            v-if="documents.length > 1"
            v-model="activeDocumentId"
            size="small"
            style="width: 220px"
            @change="onSelectDocument"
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
              :disabled="!canPreviewActiveDocument"
              @click="openDocumentPreview"
            >
              {{ t('bom.preview') }}
            </el-button>
            <el-button size="small" plain :loading="downloadingDoc" @click="downloadActiveDocument">
              {{ t('order.download') }}
            </el-button>
            <el-button
              v-if="canWrite"
              size="small"
              plain
              type="danger"
              :loading="deletingDoc"
              @click="deleteActiveDocument"
            >
              {{ t('common.delete') }}
            </el-button>
          </template>
        </div>
      </div>
      <div v-if="documentsLoading" class="muted">{{ t('common.loading') }}</div>
      <EmptyState v-else-if="!activeDocument" :text="t('bom.documentEmpty')" />
      <div v-else class="bom-document-body">
        <p class="bom-document-name">{{ activeDocument.original_name }}</p>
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
            <el-button size="small" type="primary" :loading="downloadingDoc" @click="downloadActiveDocument">
              {{ t('order.download') }}
            </el-button>
          </div>
        </div>
      </div>
    </el-dialog>

    <el-dialog
      v-model="dialogVisible"
      :title="t('bom.dialogTitle')"
      width="92%"
      top="4vh"
      destroy-on-close
      class="bom-dialog"
      @closed="onDialogClosed"
    >
      <el-form label-position="top" class="bom-form" @submit.prevent>
        <div class="form-grid">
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
          <el-form-item :label="t('bom.status')">
            <el-tag :type="form.status === 'confirmed' ? 'success' : 'info'">
              {{ statusLabel(form.status) }}
            </el-tag>
          </el-form-item>
        </div>

        <div class="items-toolbar">
          <h4>{{ t('bom.items') }}</h4>
          <div v-if="canWrite" class="toolbar-actions">
            <el-button size="small" @click="pickerVisible = true">{{ t('bom.pickStock') }}</el-button>
            <el-button size="small" @click="addItemRow">{{ t('bom.addItem') }}</el-button>
            <el-button size="small" @click="addGroupRow">{{ t('bom.addGroup') }}</el-button>
          </div>
        </div>

        <div ref="itemsTableRef" class="items-table-host">
        <el-table :data="form.items" border size="small" class="items-table" max-height="420">
          <el-table-column :label="t('bom.seqNo')" width="64">
            <template #default="{ row }">
              <el-input v-model="row.seq_no" size="small" :disabled="!canWrite" />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.partName')" min-width="120">
            <template #default="{ row }">
              <el-input
                v-model="row.part_name"
                size="small"
                :disabled="!canWrite"
                :class="{ 'is-group': row.row_type === 'group' }"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.image')" width="110">
            <template #default="{ row }">
              <div v-if="row.row_type !== 'group'" class="img-cell">
                <el-image
                  v-if="row.image_url"
                  :src="row.image_url"
                  fit="cover"
                  class="row-thumb"
                  :preview-src-list="[row.image_url]"
                  preview-teleported
                />
                <el-upload
                  v-if="canWrite"
                  :show-file-list="false"
                  accept="image/*"
                  :http-request="(opt) => uploadRowImage(row, opt)"
                >
                  <el-button size="small" link type="primary">{{ t('bom.uploadImage') }}</el-button>
                </el-upload>
                <el-button
                  v-if="canWrite && row.image_id"
                  size="small"
                  link
                  type="danger"
                  @click="clearRowImage(row)"
                >
                  {{ t('bom.removeImage') }}
                </el-button>
              </div>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.description')" min-width="140">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.description"
                type="textarea"
                :rows="2"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.materialNote')" min-width="110">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.material_note"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.refNo')" width="90">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.ref_no"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.quantity')" width="80">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.quantity"
                size="small"
                :disabled="!canWrite"
                @input="recalcRow(row)"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.unitPrice')" width="90">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.unit_price"
                size="small"
                :disabled="!canWrite"
                @input="recalcRow(row)"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.amount')" width="90">
            <template #default="{ row }">
              <span v-if="row.row_type !== 'group'">{{ row.amount }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.contentNote')" width="90">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.content_note"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.vendorName')" min-width="110">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.vendor_name"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.vendorContact')" width="100">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.vendor_contact"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.vendorPhone')" width="100">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.vendor_phone"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('bom.remark')" min-width="100">
            <template #default="{ row }">
              <el-input
                v-if="row.row_type !== 'group'"
                v-model="row.remark"
                size="small"
                :disabled="!canWrite"
              />
            </template>
          </el-table-column>
          <el-table-column v-if="canWrite" :label="t('common.actions')" width="150" fixed="right">
            <template #default="{ $index }">
              <el-button size="small" link @click="moveRow($index, -1)">{{ t('bom.moveUp') }}</el-button>
              <el-button size="small" link @click="moveRow($index, 1)">{{ t('bom.moveDown') }}</el-button>
              <el-button size="small" link type="danger" @click="removeRow($index)">
                {{ t('bom.removeRow') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        </div>

        <h4 class="sub-title">{{ t('bom.summary') }}</h4>
        <div class="summary-grid">
          <div><span class="label">{{ t('bom.mc') }}</span><strong>{{ summary.mc }}</strong></div>
          <div><span class="label">{{ t('bom.salePrice') }}</span><strong>{{ summary.sale_price }}</strong></div>
          <div><span class="label">{{ t('bom.unitBenefit') }}</span><strong>{{ summary.unit_benefit }}</strong></div>
          <div><span class="label">{{ t('bom.marginRate') }}</span><strong>{{ summary.margin_rate }}</strong></div>
          <div><span class="label">{{ t('bom.totalBenefit') }}</span><strong>{{ summary.total_benefit }}</strong></div>
          <div><span class="label">{{ t('bom.kPrice') }} (MC)</span><strong>{{ summary.mc_k }}</strong></div>
        </div>
      </el-form>

      <template v-if="canWrite" #footer>
        <div class="dialog-footer">
          <span class="gen-status muted">
            {{ t('bom.generationStatus') }}: {{ genLabel(bom?.generation_status || form._gen) }}
          </span>
          <div class="footer-actions">
            <el-button :loading="saving" @click="save('draft')">{{ t('bom.saveDraft') }}</el-button>
            <el-button type="primary" :loading="saving" @click="save('confirmed')">
              {{ t('bom.saveConfirm') }}
            </el-button>
            <el-button type="success" :loading="generating" @click="generateDocument">
              {{ t('bom.generateDocument') }}
            </el-button>
          </div>
        </div>
      </template>
    </el-dialog>

    <StockItemPicker v-model="pickerVisible" @confirm="onPickStock" />
    <PasteReviewDialog
      v-model:visible="pasteDialogVisible"
      :preview="pastePreview"
      @confirm="onPasteConfirm"
    />
  </section>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import StockItemPicker from '@/components/StockItemPicker.vue'
import EmptyState from '@/components/EmptyState.vue'
import PasteReviewDialog from '@/components/PasteReviewDialog.vue'
import { useTableKeyboardNav } from '@/composables/useTableKeyboardNav'
import { useTablePaste } from '@/composables/useTablePaste'
import {
  bomCreateApi,
  bomDocumentDeleteApi,
  bomDocumentImportApi,
  bomDocumentListApi,
  bomGenerateDocumentApi,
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
const generating = ref(false)
const importing = ref(false)
const dialogVisible = ref(false)
const pickerVisible = ref(false)
const boms = ref([])
const activeId = ref(null)
const bom = ref(null)

const documents = ref([])
const documentsLoading = ref(false)
const activeDocumentId = ref(null)
const downloadingDoc = ref(false)
const deletingDoc = ref(false)
const documentPreviewVisible = ref(false)
const documentPreviewPdfUrl = ref('')
const documentPreviewUseIframe = ref(false)
const documentPreviewSlow = ref(false)
let documentPreviewSlowTimer = null

const activeDocument = computed(
  () => documents.value.find((d) => d.id === activeDocumentId.value) || null,
)

const canPreviewActiveDocument = computed(() => {
  const doc = activeDocument.value
  return Boolean(doc && doc.conversion_status === 'done' && doc.preview_pdf_url)
})

const documentPreviewTitle = computed(() => {
  const name = activeDocument.value?.original_name
  return name ? `${t('bom.previewTitle')} · ${name}` : t('bom.previewTitle')
})

const form = reactive(blankForm())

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

function applyBom(s) {
  bom.value = s
  activeId.value = s?.id || null
  const base = blankForm()
  if (!s) {
    Object.assign(form, base)
    form.items = []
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

function bomGenPollKey() {
  return `bom-gen:${props.orderId}`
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

function onSelectDocument() {
  closeDocumentPreview()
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

async function openDocumentPreview() {
  const doc = activeDocument.value
  if (!doc) return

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
    ElMessage.warning(t('bom.importInvalidType'))
    return
  }
  importing.value = true
  try {
    await bomDocumentImportApi(props.orderId, file)
    ElMessage.success(t('bom.importSuccess'))
    await loadDocuments()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  } finally {
    importing.value = false
  }
}

async function downloadActiveDocument() {
  const doc = activeDocument.value
  if (!doc?.file_url) return
  downloadingDoc.value = true
  try {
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
    await ElMessageBox.confirm(t('bom.documentDeleteConfirm'), t('common.delete'))
  } catch {
    return
  }
  deletingDoc.value = true
  try {
    await bomDocumentDeleteApi(doc.id)
    ElMessage.success(t('bom.documentDeleted'))
    await loadDocuments()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  } finally {
    deletingDoc.value = false
  }
}

function onSelectBom(id) {
  const current = boms.value.find((b) => b.id === id)
  applyBom(current || null)
}

async function openDialog() {
  if (!bom.value && canWrite.value) {
    await createBlank()
  }
  dialogVisible.value = true
}

function onDialogClosed() {
  stopPoll()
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
      stock_item: row.stock_item || null,
      image_id: row.image_id || null,
      part_name: row.part_name || '',
      description: row.description || '',
      material_note: row.material_note || '',
      ref_no: row.ref_no || '',
      quantity: row.row_type === 'group' ? 0 : toNum(row.quantity) ?? 0,
      unit_price: row.row_type === 'group' ? 0 : toNum(row.unit_price) ?? 0,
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

function addItemRow() {
  form.items.push(blankItem({ seq_no: String(form.items.filter((r) => r.row_type === 'item').length + 1) }))
}

function addGroupRow() {
  form.items.push(blankItem({ row_type: 'group', part_name: t('bom.groupRow') }))
}

function removeRow(index) {
  form.items.splice(index, 1)
}

const itemsTableRef = ref(null)
useTableKeyboardNav({
  containerRef: itemsTableRef,
  canWrite,
  addRow: addItemRow,
  removeRow,
  items: computed(() => form.items),
})

const pasteDialogVisible = ref(false)
const pastePreview = ref(null)
const pasteColumns = computed(() => [
  { key: 'seq_no', label: t('bom.seqNo'), type: 'text' },
  { key: 'part_name', label: t('bom.partName'), type: 'text' },
  { key: 'description', label: t('bom.description'), type: 'text' },
  { key: 'material_note', label: t('bom.materialNote'), type: 'text' },
  { key: 'ref_no', label: t('bom.refNo'), type: 'text' },
  { key: 'quantity', label: t('bom.quantity'), type: 'number' },
  { key: 'unit_price', label: t('bom.unitPrice'), type: 'number' },
  { key: 'content_note', label: t('bom.contentNote'), type: 'text' },
  { key: 'vendor_name', label: t('bom.vendorName'), type: 'text' },
  { key: 'vendor_contact', label: t('bom.vendorContact'), type: 'text' },
  { key: 'vendor_phone', label: t('bom.vendorPhone'), type: 'text' },
  { key: 'remark', label: t('bom.remark'), type: 'text' },
])
const { applyPaste } = useTablePaste({
  containerRef: itemsTableRef,
  canWrite,
  items: () => form.items,
  blankItem,
  recalcRow,
  columns: pasteColumns,
  skipRow: (row) => row?.row_type === 'group',
  onPreview: (preview) => {
    pastePreview.value = preview
    pasteDialogVisible.value = true
  },
})

function onPasteConfirm(preview) {
  applyPaste(preview)
  pastePreview.value = null
}

function moveRow(index, delta) {
  const target = index + delta
  if (target < 0 || target >= form.items.length) return
  const list = form.items
  const tmp = list[index]
  list[index] = list[target]
  list[target] = tmp
}

function onPickStock(stocks) {
  for (const s of stocks) {
    form.items.push(
      blankItem({
        stock_item: s.id,
        part_name: s.product_detail?.name || '',
        description: s.model_no || '',
        vendor_name: s.supplier_name || '',
        image_url: s.image_url || '',
        quantity: '1',
        unit_price: '',
      }),
    )
  }
}

async function ensureBomId() {
  if (bom.value?.id) return bom.value.id
  await createBlank()
  return bom.value?.id
}

async function uploadRowImage(row, opt) {
  try {
    const bomId = await ensureBomId()
    if (!bomId) return
    const res = await bomUploadImageApi(bomId, opt.file)
    row.image_id = res.data.id
    row.image_url = res.data.url
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  }
}

function clearRowImage(row) {
  row.image_id = null
  row.image_url = ''
}

function stopPoll() {
  unregisterPoll(bomGenPollKey())
}

function startPoll() {
  stopPoll()
  let ticks = 0
  registerPoll(
    bomGenPollKey(),
    async () => {
      ticks += 1
      await loadList()
      const status = bom.value?.generation_status
      if (status === 'done') {
        ElMessage.success(t('bom.generateDone'))
        stopPoll()
        generating.value = false
        await loadDocuments()
        emit('changed')
      } else if (status === 'failed') {
        ElMessage.error(bom.value?.generation_error || t('bom.generateFailed'))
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
    startPoll()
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
.bom-document-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.bom-document-name {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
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
  width: 48px;
  height: 48px;
  border-radius: 4px;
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
</style>
