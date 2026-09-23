<template>
  <section class="pi-panel panel-inner">
    <div class="section-head">
      <h3>{{ t('proforma.title') }}</h3>
      <div class="head-actions">
        <el-button v-if="canCreate" size="small" type="primary" @click="openDialog">
          {{ t('proforma.open') }}
        </el-button>
        <el-select
          v-if="proformas.length > 1"
          v-model="activeId"
          size="small"
          style="width: 180px"
          @change="onSelectProforma"
        >
          <el-option
            v-for="p in proformas"
            :key="p.id"
            :label="`#${p.id} ${p.pi_no || ''}`"
            :value="p.id"
          />
        </el-select>
      </div>
    </div>
    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>
    <EmptyState v-else-if="!proforma" :text="t('proforma.empty')" />
    <div v-else class="pi-summary-line muted">
      {{ proforma.pi_no }} · {{ statusLabel(proforma.status) }} · {{ genLabel(proforma.generation_status) }}
    </div>

    <div class="pi-document-zone">
      <div class="pi-document-head">
        <h4>{{ t('proforma.documentZone') }}</h4>
        <div class="pi-document-actions">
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
              {{ t('proforma.preview') }}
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
      <EmptyState v-else-if="!activeDocument" :text="t('proforma.documentEmpty')" />
      <div v-else class="pi-document-body">
        <p class="pi-document-name">{{ activeDocument.original_name }}</p>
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
      <div class="pi-document-preview-body">
        <PdfViewer
          v-if="documentPreviewVisible && documentPreviewPdfUrl && !documentPreviewUseIframe"
          :url="documentPreviewPdfUrl"
          @ready="onDocumentPreviewReady"
          @error="onDocumentPreviewError"
        />
        <iframe
          v-else-if="documentPreviewVisible && documentPreviewPdfUrl && documentPreviewUseIframe"
          :src="documentPreviewPdfUrl"
          class="pi-preview-iframe"
          title="pi-preview"
          @load="onDocumentPreviewReady"
        />
        <div v-if="documentPreviewSlow" class="pi-preview-fallback">
          <p class="muted">{{ t('order.previewSlow') }}</p>
          <div class="pi-preview-fallback-actions">
            <el-button size="small" @click="openDocumentPreviewInNewTab">
              {{ t('order.openInNewTab') }}
            </el-button>
            <el-button
              size="small"
              type="primary"
              :disabled="generating"
              :loading="downloadingDoc"
              @click="downloadActiveDocument"
            >
              {{ t('order.download') }}
            </el-button>
          </div>
        </div>
      </div>
    </el-dialog>

    <el-dialog
      v-model="dialogVisible"
      :title="t('proforma.dialogTitle')"
      width="94%"
      top="3vh"
      destroy-on-close
      class="pi-dialog"
      @closed="onDialogClosed"
    >
      <el-form label-position="top" class="pi-form" @submit.prevent>
        <h4 class="sub-title">{{ t('proforma.piNo') }} / {{ t('proforma.issueDate') }}</h4>
        <div class="form-grid">
          <el-form-item :label="t('proforma.piNo')">
            <el-input v-model="form.pi_no" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('proforma.issueDate')">
            <el-date-picker
              v-model="form.issue_date"
              type="date"
              value-format="YYYY-MM-DD"
              :disabled="!canWrite"
              style="width: 100%"
              @change="onIssueDateChange"
            />
          </el-form-item>
          <el-form-item :label="t('proforma.status')">
            <el-tag :type="form.status === 'confirmed' ? 'success' : 'info'">
              {{ statusLabel(form.status) }}
            </el-tag>
          </el-form-item>
        </div>

        <h4 class="sub-title">{{ t('proforma.customer') }}</h4>
        <div class="form-grid">
          <el-form-item :label="t('proforma.selectCustomer')">
            <el-select
              v-model="form.customer"
              filterable
              :disabled="!canWrite"
              style="width: 100%"
              @change="onCustomerChange"
            >
              <el-option
                v-for="c in customers"
                :key="c.id"
                :label="c.display_name || c.name"
                :value="c.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item :label="t('proforma.customerName')">
            <el-input v-model="form.customer_name" :disabled="!canWrite" @input="markSnapshotDirty" />
          </el-form-item>
          <el-form-item :label="t('proforma.customerContact')">
            <el-input v-model="form.customer_contact" :disabled="!canWrite" @input="markSnapshotDirty" />
          </el-form-item>
          <el-form-item :label="t('proforma.customerPhone')">
            <el-input v-model="form.customer_phone" :disabled="!canWrite" @input="markSnapshotDirty" />
          </el-form-item>
          <el-form-item :label="t('proforma.customerFax')">
            <el-input v-model="form.customer_fax" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('proforma.customerAddress')" class="span-2">
            <el-input
              v-model="form.customer_address"
              type="textarea"
              :rows="2"
              :disabled="!canWrite"
              @input="markSnapshotDirty"
            />
          </el-form-item>
          <el-form-item :label="t('proforma.logisticsNote')" class="span-2">
            <el-input v-model="form.logistics_note" :disabled="!canWrite" />
          </el-form-item>
        </div>

        <div class="items-toolbar">
          <h4>{{ t('proforma.items') }}</h4>
          <div v-if="canWrite" class="toolbar-actions">
            <el-button size="small" @click="pickerVisible = true">{{ t('proforma.pickStock') }}</el-button>
            <el-button size="small" @click="addItemRow">{{ t('proforma.addItem') }}</el-button>
          </div>
        </div>

        <div ref="itemsTableRef" class="items-table-host">
        <el-table :data="form.items" border size="small" class="items-table" max-height="380">
          <el-table-column :label="t('proforma.itemNo')" width="58">
            <template #default="{ $index }">{{ $index + 1 }}</template>
          </el-table-column>
          <el-table-column :label="t('proforma.model')" min-width="140">
            <template #default="{ row }">
              <el-input v-model="row.model_name" size="small" :disabled="!canWrite" />
            </template>
          </el-table-column>
          <el-table-column :label="t('proforma.specification')" min-width="120">
            <template #default="{ row }">
              <el-input v-model="row.specification" size="small" :disabled="!canWrite" />
            </template>
          </el-table-column>
          <el-table-column :label="t('proforma.picture')" width="110">
            <template #default="{ row }">
              <div class="img-cell">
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
                  <el-button size="small" link type="primary">{{ t('proforma.uploadImage') }}</el-button>
                </el-upload>
                <el-button
                  v-if="canWrite && row.image_id"
                  size="small"
                  link
                  type="danger"
                  @click="clearRowImage(row)"
                >
                  {{ t('proforma.removeImage') }}
                </el-button>
                <span v-if="!row.image_url && !canWrite" class="muted">—</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('proforma.endCustomer')" width="100">
            <template #default="{ row }">
              <el-input v-model="row.end_customer" size="small" :disabled="!canWrite" />
            </template>
          </el-table-column>
          <el-table-column :label="t('proforma.quantity')" width="90">
            <template #default="{ row }">
              <el-input v-model="row.quantity" size="small" :disabled="!canWrite" @input="recalcRow(row)" />
            </template>
          </el-table-column>
          <el-table-column :label="t('proforma.unitPrice')" width="100">
            <template #default="{ row }">
              <el-input v-model="row.unit_price" size="small" :disabled="!canWrite" @input="recalcRow(row)" />
            </template>
          </el-table-column>
          <el-table-column :label="t('proforma.total')" width="100">
            <template #default="{ row }">{{ row.total || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('proforma.realPrice')" width="100">
            <template #default="{ row }">
              <el-input v-model="row.real_price" size="small" :disabled="!canWrite" @input="recalcRow(row)" />
            </template>
          </el-table-column>
          <el-table-column :label="t('proforma.totalReal')" width="100">
            <template #default="{ row }">{{ row.total_real || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('proforma.profit')" width="90">
            <template #default="{ row }">{{ row.profit || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('proforma.profitTotal')" width="100">
            <template #default="{ row }">{{ row.profit_total || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('proforma.percentage')" width="90">
            <template #default="{ row }">{{ formatPct(row.percentage) }}</template>
          </el-table-column>
          <el-table-column :label="t('proforma.itemRemark')" min-width="100">
            <template #default="{ row }">
              <el-input v-model="row.remark" size="small" :disabled="!canWrite" />
            </template>
          </el-table-column>
          <el-table-column v-if="canWrite" :label="t('common.actions')" width="150" fixed="right">
            <template #default="{ $index }">
              <el-button size="small" link @click="moveRow($index, -1)">{{ t('proforma.moveUp') }}</el-button>
              <el-button size="small" link @click="moveRow($index, 1)">{{ t('proforma.moveDown') }}</el-button>
              <el-button size="small" link type="danger" @click="removeRow($index)">
                {{ t('proforma.removeRow') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        </div>

        <h4 class="sub-title">{{ t('proforma.summary') }}</h4>
        <div class="summary-grid">
          <div><span class="label">{{ t('proforma.quantity') }}</span><strong>{{ summary.quantity }}</strong></div>
          <div><span class="label">{{ t('proforma.total') }}</span><strong>{{ summary.total }}</strong></div>
          <div><span class="label">{{ t('proforma.totalReal') }}</span><strong>{{ summary.total_real }}</strong></div>
          <div><span class="label">{{ t('proforma.profitTotal') }}</span><strong>{{ summary.profit_total }}</strong></div>
          <div><span class="label">{{ t('proforma.percentage') }}</span><strong>{{ summary.percentage }}</strong></div>
        </div>

        <div class="form-grid">
          <el-form-item :label="t('proforma.offerNote')" class="span-2">
            <el-input v-model="form.offer_note" type="textarea" :rows="2" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('proforma.paymentTerms')" class="span-2">
            <el-input v-model="form.payment_terms" type="textarea" :rows="2" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('proforma.remark')" class="span-2">
            <el-input v-model="form.remark" type="textarea" :rows="2" :disabled="!canWrite" />
          </el-form-item>
        </div>
      </el-form>

      <template v-if="canWrite" #footer>
        <div class="dialog-footer">
          <span class="gen-status muted">
            {{ t('proforma.generationStatus') }}: {{ genLabel(proforma?.generation_status || form._gen) }}
          </span>
          <div class="footer-actions">
            <el-button :loading="saving" @click="save('draft')">{{ t('proforma.saveDraft') }}</el-button>
            <el-button type="primary" :loading="saving" @click="save('confirmed')">
              {{ t('proforma.saveConfirm') }}
            </el-button>
            <el-button type="success" :loading="generating" @click="generateDocument">
              {{ t('proforma.generateDocument') }}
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
import { computed, defineAsyncComponent, inject, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import StockItemPicker from '@/components/StockItemPicker.vue'
import EmptyState from '@/components/EmptyState.vue'
import PasteReviewDialog from '@/components/PasteReviewDialog.vue'
import { useTableKeyboardNav } from '@/composables/useTableKeyboardNav'
import { useTablePaste } from '@/composables/useTablePaste'
import {
  customerListApi,
  orderDetailApi,
  proformaCreateApi,
  proformaDocumentDeleteApi,
  proformaDocumentListApi,
  proformaGenerateDocumentApi,
  proformaListApi,
  proformaUpdateApi,
  proformaUploadImageApi,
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
const canCreate = computed(() => auth.can('pi.create'))
const canEdit = computed(() => auth.can('pi.edit'))
const canDelete = computed(() => auth.can('pi.delete'))
const canWrite = computed(() => canEdit.value || canCreate.value)
const sharedOrderDetail = inject('orderDetail', null)

const loading = ref(false)
const saving = ref(false)
const generating = ref(false)
const dialogVisible = ref(false)
const pickerVisible = ref(false)
const proformas = ref([])
const activeId = ref(null)
const proforma = ref(null)
const customers = ref([])
const snapshotDirty = ref(false)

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
  return name ? `${t('proforma.previewTitle')} · ${name}` : t('proforma.previewTitle')
})

const form = reactive(blankForm())

function blankForm() {
  return {
    customer: null,
    pi_no: '',
    issue_date: '',
    customer_name: '',
    customer_contact: '',
    customer_phone: '',
    customer_fax: '',
    customer_address: '',
    logistics_note: '국제물류 / 송금방식 확인중…',
    offer_note: 'We take the pleasure in offering you as follows :',
    payment_terms: '1. Payment Terms : TT in Advance (정식 발주 50% / 출고 전 50%, EX-Work)',
    remark: '',
    status: 'draft',
    items: [],
    _gen: 'idle',
  }
}

function blankItem(overrides = {}) {
  return {
    id: null,
    stock_item: null,
    image_id: null,
    image_url: '',
    model_name: '',
    specification: '',
    end_customer: '',
    quantity: '',
    unit_price: '',
    real_price: '',
    remark: '',
    total: '',
    total_real: '',
    profit: '',
    profit_total: '',
    percentage: null,
    ...overrides,
  }
}

function toNum(v) {
  if (v === '' || v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function recalcRow(row) {
  const qty = toNum(row.quantity)
  const price = toNum(row.unit_price)
  const cost = toNum(row.real_price)
  if (qty != null && price != null) {
    row.total = (qty * price).toFixed(2)
  } else {
    row.total = ''
  }
  if (qty != null && cost != null) {
    row.total_real = (qty * cost).toFixed(2)
  } else {
    row.total_real = ''
  }
  if (price != null && cost != null) {
    row.profit = (price - cost).toFixed(2)
    row.profit_total = qty != null ? ((price - cost) * qty).toFixed(2) : ''
    row.percentage = cost === 0 ? null : price / cost - 1
  } else {
    row.profit = ''
    row.profit_total = ''
    row.percentage = null
  }
}

function formatPct(v) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return `${(n * 100).toFixed(3)}%`
}

const summary = computed(() => {
  let qty = 0
  let total = 0
  let totalReal = 0
  let profitTotal = 0
  let hasQty = false
  let hasTotal = false
  let hasTotalReal = false
  let hasProfit = false
  for (const row of form.items) {
    const q = toNum(row.quantity)
    const t = toNum(row.total)
    const tr = toNum(row.total_real)
    const pt = toNum(row.profit_total)
    if (q != null) {
      qty += q
      hasQty = true
    }
    if (t != null) {
      total += t
      hasTotal = true
    }
    if (tr != null) {
      totalReal += tr
      hasTotalReal = true
    }
    if (pt != null) {
      profitTotal += pt
      hasProfit = true
    }
  }
  const pct = hasTotal && total !== 0 && hasProfit ? profitTotal / total : null
  return {
    quantity: hasQty ? qty.toFixed(0) : '—',
    total: hasTotal ? total.toFixed(2) : '—',
    total_real: hasTotalReal ? totalReal.toFixed(2) : '—',
    profit_total: hasProfit ? profitTotal.toFixed(2) : '—',
    percentage: formatPct(pct),
  }
})

function statusLabel(status) {
  return status === 'confirmed' ? t('proforma.confirmed') : t('proforma.draft')
}

function genLabel(status) {
  return t(`proforma.gen.${status || 'idle'}`)
}

function markSnapshotDirty() {
  snapshotDirty.value = true
}

function applyCustomerSnapshot(c) {
  if (!c) return
  form.customer = c.id
  form.customer_name = (c.name_en || '').trim() || (c.name || '').trim()
  form.customer_contact = (c.contact || '').trim()
  form.customer_phone = (c.phone || '').trim()
  form.customer_address = (c.address_en || '').trim() || (c.address || '').trim()
  snapshotDirty.value = false
}

function defaultPiNo(dateStr) {
  const d = dateStr ? new Date(dateStr) : new Date()
  const yy = String(d.getFullYear()).slice(-2)
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `RE-PI-${yy}${mm}${dd}`
}

function onIssueDateChange() {
  if (!form.pi_no || /^RE-PI-\d{6}$/.test(form.pi_no)) {
    form.pi_no = defaultPiNo(form.issue_date)
  }
}

async function onCustomerChange(id) {
  const c = customers.value.find((x) => x.id === id)
  if (!c) return
  if (snapshotDirty.value) {
    try {
      await ElMessageBox.confirm(t('proforma.customerSwitchConfirm'), t('proforma.customer'))
    } catch {
      form.customer = proforma.value?.customer || form.customer
      return
    }
  }
  applyCustomerSnapshot(c)
}

function applyProforma(p) {
  proforma.value = p
  activeId.value = p?.id || null
  const base = blankForm()
  if (!p) {
    Object.assign(form, base)
    form.items = []
    snapshotDirty.value = false
    return
  }
  Object.keys(base).forEach((key) => {
    if (key === 'items' || key === '_gen') return
    form[key] = p[key] ?? base[key]
  })
  form._gen = p.generation_status || 'idle'
  form.items = (p.items || []).map((it) => {
    const row = blankItem({ ...it })
    row.image_id = it.image_id ?? null
    row.image_url = it.image_url || it.stock_item_detail?.image_url || ''
    recalcRow(row)
    return row
  })
  snapshotDirty.value = false
}

async function loadCustomers() {
  try {
    const res = await customerListApi({ page_size: 200 })
    const data = res.data
    customers.value = Array.isArray(data) ? data : data?.items || []
  } catch {
    customers.value = []
  }
}

async function loadList() {
  loading.value = true
  try {
    const res = await proformaListApi(props.orderId)
    proformas.value = res.data || []
    if (proformas.value.length) {
      const current = proformas.value.find((p) => p.id === activeId.value) || proformas.value[0]
      applyProforma(current)
    } else {
      applyProforma(null)
    }
  } catch (e) {
    ElMessage.error(e?.message || t('proforma.loadFailed'))
  } finally {
    loading.value = false
  }
}

function piDocPollKey() {
  return `pi-doc:${props.orderId}`
}

function piGenPollKey() {
  return `pi-gen:${props.orderId}`
}

function stopDocumentPoll() {
  unregisterPoll(piDocPollKey())
}

function startDocumentPollIfNeeded() {
  stopDocumentPoll()
  const needsPoll = documents.value.some((d) =>
    ['pending', 'processing'].includes(d.conversion_status),
  )
  if (!needsPoll) return
  registerPoll(
    piDocPollKey(),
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
    const res = await proformaDocumentListApi(props.orderId)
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
    if (!silent) ElMessage.error(e?.message || t('proforma.documentLoadFailed'))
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
  closeDocumentPreview()
}

function onDocumentPreviewReady() {
  clearDocumentPreviewSlowTimer()
  documentPreviewSlow.value = false
}

function onDocumentPreviewError() {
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
  documentPreviewSlow.value = false
  documentPreviewPdfUrl.value = fresh.preview_pdf_url
  documentPreviewVisible.value = true
  startDocumentPreviewSlowWatch()
}

async function downloadActiveDocument() {
  if (generating.value) return
  downloadingDoc.value = true
  try {
    await loadDocuments({ silent: true })
    const doc = activeDocument.value
    if (!doc?.file_url) {
      ElMessage.error(t('proforma.documentLoadFailed'))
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
  if (generating.value) return
  const doc = activeDocument.value
  if (!doc) return
  try {
    await ElMessageBox.confirm(t('proforma.documentDeleteConfirm'), t('common.delete'))
  } catch {
    return
  }
  deletingDoc.value = true
  try {
    await proformaDocumentDeleteApi(doc.id)
    ElMessage.success(t('proforma.documentDeleted'))
    await loadDocuments()
    emit('changed')
  } catch (e) {
    if (e?.code === 'NOT_FOUND') {
      await loadDocuments({ preferNewest: true })
      ElMessage.success(t('proforma.documentDeleted'))
      emit('changed')
    } else {
      ElMessage.error(e?.message || t('proforma.saveFailed'))
    }
  } finally {
    deletingDoc.value = false
  }
}

function onSelectProforma(id) {
  const current = proformas.value.find((p) => p.id === id)
  applyProforma(current || null)
}

async function openDialog() {
  await loadCustomers()
  if (!proforma.value && canWrite.value) {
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
    let customerId = null
    try {
      const shared = sharedOrderDetail?.value
      if (shared && shared.id === props.orderId) {
        customerId = shared.customer || shared.customer_detail?.id || null
      } else {
        const orderRes = await orderDetailApi(props.orderId)
        customerId = orderRes.data?.customer || orderRes.data?.customer_detail?.id || null
      }
    } catch {
      customerId = null
    }
    const today = new Date()
    const issueDate = today.toISOString().slice(0, 10)
    const payload = {
      customer: customerId,
      pi_no: defaultPiNo(issueDate),
      issue_date: issueDate,
      status: 'draft',
      items: [],
    }
    const c = customers.value.find((x) => x.id === customerId)
    if (c) {
      payload.customer_name = (c.name_en || '').trim() || (c.name || '').trim()
      payload.customer_contact = (c.contact || '').trim()
      payload.customer_phone = (c.phone || '').trim()
      payload.customer_address = (c.address_en || '').trim() || (c.address || '').trim()
    }
    const res = await proformaCreateApi(props.orderId, payload)
    ElMessage.success(t('proforma.created'))
    applyProforma(res.data)
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('proforma.saveFailed'))
  } finally {
    saving.value = false
  }
}

function buildPayload(status) {
  return {
    customer: form.customer,
    pi_no: form.pi_no,
    issue_date: form.issue_date || null,
    customer_name: form.customer_name,
    customer_contact: form.customer_contact,
    customer_phone: form.customer_phone,
    customer_fax: form.customer_fax,
    customer_address: form.customer_address,
    logistics_note: form.logistics_note || '',
    offer_note: form.offer_note || '',
    payment_terms: form.payment_terms || '',
    remark: form.remark || '',
    status: status || form.status || 'draft',
    items: form.items.map((row, idx) => ({
      id: row.id || undefined,
      line_no: idx + 1,
      stock_item: row.stock_item || null,
      image_id: row.image_id ?? null,
      model_name: row.model_name || '',
      specification: row.specification || '',
      end_customer: row.end_customer || '',
      // 以表单字符串提交，避免 JS 浮点写回
      quantity: row.quantity === '' || row.quantity == null ? '0' : String(row.quantity),
      unit_price: row.unit_price === '' || row.unit_price == null ? '0' : String(row.unit_price),
      real_price: row.real_price === '' || row.real_price == null ? '0' : String(row.real_price),
      remark: row.remark || '',
    })),
  }
}

async function save(status) {
  if (!proforma.value?.id) {
    await createBlank()
    if (!proforma.value?.id) return
  }
  saving.value = true
  try {
    const res = await proformaUpdateApi(proforma.value.id, buildPayload(status))
    ElMessage.success(t('proforma.saved'))
    applyProforma(res.data)
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('proforma.saveFailed'))
  } finally {
    saving.value = false
  }
}

function addItemRow() {
  form.items.push(blankItem())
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
  { key: 'model_name', label: t('proforma.model'), type: 'text' },
  { key: 'specification', label: t('proforma.specification'), type: 'text' },
  { key: 'end_customer', label: t('proforma.endCustomer'), type: 'text' },
  { key: 'quantity', label: t('proforma.quantity'), type: 'number' },
  { key: 'unit_price', label: t('proforma.unitPrice'), type: 'number' },
  { key: 'real_price', label: t('proforma.realPrice'), type: 'number' },
  { key: 'remark', label: t('proforma.itemRemark'), type: 'text' },
])
const { applyPaste } = useTablePaste({
  containerRef: itemsTableRef,
  canWrite,
  items: () => form.items,
  blankItem,
  recalcRow,
  columns: pasteColumns,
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
    const row = blankItem({
      stock_item: s.id,
      model_name: s.model_no || s.product_detail?.name || '',
      specification: s.specification || '',
      image_id: null,
      image_url: s.image_url || '',
      quantity: '1',
      unit_price: '',
      real_price: '',
    })
    recalcRow(row)
    form.items.push(row)
  }
}

async function ensureProformaId() {
  if (proforma.value?.id) return proforma.value.id
  await createBlank()
  return proforma.value?.id
}

async function uploadRowImage(row, opt) {
  try {
    const piId = await ensureProformaId()
    if (!piId) return
    const res = await proformaUploadImageApi(piId, opt.file)
    row.image_id = res.data.id
    row.image_url = res.data.url
  } catch (e) {
    ElMessage.error(e?.message || t('proforma.saveFailed'))
  }
}

function clearRowImage(row) {
  row.image_id = null
  row.image_url = ''
}

function stopPoll() {
  unregisterPoll(piGenPollKey())
}

function startPoll() {
  stopPoll()
  let ticks = 0
  registerPoll(
    piGenPollKey(),
    async () => {
      ticks += 1
      await loadList()
      const status = proforma.value?.generation_status
      if (status === 'done') {
        ElMessage.success(t('proforma.generateDone'))
        stopPoll()
        generating.value = false
        closeDocumentPreview()
        await loadDocuments({ preferNewest: true })
        emit('changed')
      } else if (status === 'failed') {
        ElMessage.error(proforma.value?.generation_error || t('proforma.generateFailed'))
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
  if (!proforma.value?.id) {
    ElMessage.warning(t('proforma.saveFirst'))
    return
  }
  if (!form.items.length) {
    ElMessage.warning(t('proforma.needItems'))
    return
  }
  await save(form.status || 'draft')
  if (!proforma.value?.id) return
  generating.value = true
  closeDocumentPreview()
  try {
    const res = await proformaGenerateDocumentApi(proforma.value.id)
    ElMessage.success(t('proforma.generateQueued'))
    applyProforma({
      ...proforma.value,
      generation_status: res.data?.generation_status || 'pending',
    })
    startPoll()
  } catch (e) {
    generating.value = false
    ElMessage.error(e?.message || t('proforma.generateFailed'))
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
.pi-panel {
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
.pi-summary-line {
  font-size: 13px;
}
.pi-document-zone {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 10px;
  background: #fafbfc;
}
.pi-document-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.pi-document-head h4 {
  margin: 0;
  font-size: 14px;
}
.pi-document-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.pi-document-name {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
}
.converting-hint {
  margin: 0;
  font-size: 12px;
}
.pi-document-preview-body {
  min-height: 240px;
}
.pi-preview-iframe {
  width: 100%;
  height: calc(92vh - 140px);
  border: none;
  border-radius: 8px;
  background: #f8fafc;
}
.pi-preview-fallback {
  margin-top: 12px;
  padding: 12px;
  border: 1px dashed var(--erp-border, #e5e7eb);
  border-radius: 8px;
  background: #fafafa;
}
.pi-preview-fallback-actions {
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
.form-grid :deep(.span-2) {
  grid-column: span 2;
}
.items-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 12px 0 8px;
}
.items-toolbar h4,
.sub-title {
  margin: 12px 0 8px;
  font-size: 14px;
}
.toolbar-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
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
  .form-grid :deep(.span-2) {
    grid-column: span 2;
  }
}
</style>
