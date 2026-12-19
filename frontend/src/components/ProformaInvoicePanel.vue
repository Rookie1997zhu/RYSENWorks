<template>
  <DocumentEditorShell
    v-model="dialogVisible"
    :title="t('proforma.dialogTitle')"
    :default-open="['info']"
    kind="proforma"
    :before-leave="guard.beforeLeave"
  >
    <template #status>
      <el-tag :type="form.status === 'confirmed' ? 'success' : 'info'">
        {{ statusLabel(form.status) }}
      </el-tag>
    </template>
    <template #actions>
      <el-button v-if="canWrite" :loading="saving" @click="save('draft')">{{ t('proforma.saveDraft') }}</el-button>
      <el-button v-if="canWrite" :loading="saving" @click="save('confirmed')">
        {{ t('proforma.saveConfirm') }}
      </el-button>
      <el-button type="primary" :loading="orderDocuments?.exportingKind === 'proforma'" @click="exportExcel">
        {{ t('orderDocs.export') }}
      </el-button>
    </template>
    <template #info>
      <el-form label-position="top" class="pi-form" @submit.prevent>
        <el-collapse-item name="info" :title="t('common.basicInfo')">
          <div class="doc-editor-fields">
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
        </el-collapse-item>

        <el-collapse-item name="terms" :title="t('proforma.paymentTerms')">
          <div class="doc-editor-fields">
            <el-form-item :label="t('proforma.offerNote')" class="span-2">
              <el-input v-model="form.offer_note" type="textarea" :rows="2" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('proforma.paymentTerms')" class="span-2">
              <el-input v-model="form.payment_terms" type="textarea" :rows="2" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('proforma.remark')" class="span-2">
              <el-input v-model="form.remark" type="textarea" :rows="2" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('proforma.exchangeRate')">
              <el-input v-model="form.exchange_rate" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('proforma.orderAmountKrw')">
              <el-input v-model="form.order_amount_krw" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('proforma.freightNote')">
              <el-input v-model="form.freight_note" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('proforma.freightAmount')">
              <el-input v-model="form.freight_amount" :disabled="!canWrite" />
            </el-form-item>
          </div>
        </el-collapse-item>
      </el-form>
    </template>
    <template #toolbar>
      <h4>{{ t('proforma.items') }}</h4>
      <div v-if="canWrite" class="toolbar-actions">
        <el-button size="small" @click="pickerVisible = true">{{ t('proforma.pickStock') }}</el-button>
        <el-button size="small" @click="addItemRow">{{ t('proforma.addItem') }}</el-button>
      </div>
      <p v-if="canWrite" class="sheet-hint">{{ t('sheet.hint') }}</p>
    </template>
    <template #table="{ tableHeight }">
      <DocumentItemsTable
        v-if="dialogVisible"
        ref="sheetRef"
        :height="tableHeight"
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
    <template #extra>
      <h4 class="sub-title">{{ t('proforma.summary') }}</h4>
      <div class="summary-grid">
        <div><span class="label">{{ t('proforma.quantity') }}</span><strong>{{ summary.quantity }}</strong></div>
        <div><span class="label">{{ t('proforma.total') }}</span><strong>{{ summary.total }}</strong></div>
        <div><span class="label">{{ t('proforma.totalReal') }}</span><strong>{{ summary.total_real }}</strong></div>
        <div><span class="label">{{ t('proforma.profitTotal') }}</span><strong>{{ summary.profit_total }}</strong></div>
        <div><span class="label">{{ t('proforma.percentage') }}</span><strong>{{ summary.percentage }}</strong></div>
      </div>
    </template>
  </DocumentEditorShell>

  <StockItemPicker v-model="pickerVisible" @confirm="onPickStock" />
  <DocumentSmartImportDialog
    v-model="smartImportVisible"
    :order-id="orderId"
    target-kind="proforma"
    @confirmed="onSmartConfirmed"
    @open-pair="onOpenPair"
  />
</template>

<script setup>
import { computed, defineAsyncComponent, inject, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import StockItemPicker from '@/components/StockItemPicker.vue'
import DocumentEditorShell from '@/components/DocumentEditorShell.vue'
import DocumentItemsTable from '@/components/DocumentItemsTable.vue'
const DocumentSmartImportDialog = defineAsyncComponent(() => import('@/components/DocumentSmartImportDialog.vue'))
import {
  customerListApi,
  orderDetailApi,
  proformaCreateApi,
  proformaDeleteApi,
  proformaListApi,
  proformaUpdateApi,
  proformaUploadImageApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'


const props = defineProps({
  orderId: { type: [Number, String], required: true },
})

const emit = defineEmits(['changed', 'open-pair'])

const { t } = useI18n()
const auth = useAuthStore()
const canCreate = computed(() => auth.can('pi.create'))
const canEdit = computed(() => auth.can('pi.edit'))
const canDelete = computed(() => auth.can('pi.delete'))
const canWrite = computed(() => canEdit.value || canCreate.value)
const sharedOrderDetail = inject('orderDetail', null)
const orderDocuments = inject('orderDocuments', null)

const saving = ref(false)
const smartImportVisible = ref(false)
const dialogVisible = ref(false)
const sheetRef = ref(null)
const pickerVisible = ref(false)
const proformas = ref([])
const activeId = ref(null)
const proforma = ref(null)
const customers = ref([])
const snapshotDirty = ref(false)


const form = reactive(blankForm())
const guard = useUnsavedGuard({
  t,
  canWrite,
  payload: () => buildPayload(),
  save: () => save(form.status),
  discard: () => applyProforma(proforma.value),
})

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
    exchange_rate: '',
    order_amount_krw: '',
    freight_note: '',
    freight_amount: '',
    status: 'draft',
    items: [],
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
    source_line_no: '',
    quantity: '',
    unit_price: '',
    real_price: '',
    remark: '',
    picture_text: '',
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

let preserveSheetHistory = false

function applyProforma(p) {
  proforma.value = p
  activeId.value = p?.id || null
  const base = blankForm()
  if (!p) {
    Object.assign(form, base)
    form.items = []
    snapshotDirty.value = false
    guard.mark()
    if (!preserveSheetHistory) sheetRef.value?.reload(form.items)
    return
  }
  Object.keys(base).forEach((key) => {
    if (key === 'items') return
    form[key] = p[key] ?? base[key]
  })
  form.items = (p.items || []).map((it) => {
    const row = blankItem({ ...it })
    row.image_id = it.image_id ?? null
    row.image_url = it.image_url || it.stock_item_detail?.image_url || ''
    recalcRow(row)
    return row
  })
  snapshotDirty.value = false
  guard.mark()
  if (!preserveSheetHistory) sheetRef.value?.reload(form.items)
}

function onSheetItems(items) {
  form.items = items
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
  }
}

async function createBlank(source = 'none') {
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
      prefill_source: source,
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
    if ((res.data?.items || []).length) {
      ElMessage.info(t('proforma.prefilledFromOrdersheet'))
    }
    applyProforma(res.data)
    await loadList()
    emit('changed')
    return true
  } catch (e) {
    ElMessage.error(e?.message || t('proforma.saveFailed'))
    return false
  } finally {
    saving.value = false
  }
}

async function deleteCurrentProforma() {
  const id = proforma.value?.id
  if (!id || !canDelete.value) return
  try {
    await ElMessageBox.confirm(t('proforma.deleteProformaConfirm'), t('proforma.deleteProforma'), {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await proformaDeleteApi(id)
    dialogVisible.value = false
    ElMessage.success(t('proforma.deleted'))
    activeId.value = null
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('proforma.saveFailed'))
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
    exchange_rate: form.exchange_rate === '' ? null : form.exchange_rate,
    order_amount_krw: form.order_amount_krw === '' ? null : form.order_amount_krw,
    freight_note: form.freight_note || '',
    freight_amount: form.freight_amount === '' ? null : form.freight_amount,
    status: status || form.status || 'draft',
    items: form.items.map((row, idx) => ({
      id: row.id || undefined,
      line_no: idx + 1,
      source_line_no: row.source_line_no || '',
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
      picture_text: row.picture_text || '',
    })),
  }
}

async function save(status) {
  if (!proforma.value?.id) {
    await createBlank()
    if (!proforma.value?.id) return false
  }
  saving.value = true
  try {
    const res = await proformaUpdateApi(proforma.value.id, buildPayload(status))
    ElMessage.success(t('proforma.saved'))
    applyProforma(res.data)
    await loadList()
    emit('changed')
    return true
  } catch (e) {
    ElMessage.error(e?.message || t('proforma.saveFailed'))
    return false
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
  addSheetRows([blankItem()])
}

const sheetFullscreen = ref(false)
watch(dialogVisible, (open) => {
  if (!open) sheetFullscreen.value = false
})
const sheetColumns = computed(() => [
  { key: 'line_no', label: t('proforma.itemNo'), type: 'computed', width: 70, fixed: true, display: (_row, index) => index + 1 },
  { key: 'model_name', label: t('proforma.model'), type: 'text', width: 180, fixed: true },
  { key: 'specification', label: t('proforma.specification'), type: 'text', minWidth: 144 },
  { key: 'image', label: t('proforma.picture'), type: 'image', width: 120 },
  { key: 'end_customer', label: t('proforma.endCustomer'), type: 'text', width: 120 },
  { key: 'quantity', label: t('proforma.quantity'), type: 'number', width: 108 },
  { key: 'unit_price', label: t('proforma.unitPrice'), type: 'number', width: 120 },
  { key: 'total', label: t('proforma.total'), type: 'computed', width: 120, display: (row) => row.total || '—' },
  { key: 'real_price', label: t('proforma.realPrice'), type: 'number', width: 120 },
  { key: 'total_real', label: t('proforma.totalReal'), type: 'computed', width: 120, display: (row) => row.total_real || '—' },
  { key: 'profit', label: t('proforma.profit'), type: 'computed', width: 108, display: (row) => row.profit || '—' },
  { key: 'profit_total', label: t('proforma.profitTotal'), type: 'computed', width: 120, display: (row) => row.profit_total || '—' },
  { key: 'percentage', label: t('proforma.percentage'), type: 'computed', width: 108, display: (row) => formatPct(row.percentage) },
  { key: 'remark', label: t('proforma.itemRemark'), type: 'text', minWidth: 120 },
])

function onPickStock(stocks) {
  addSheetRows(stocks.map((s) => {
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
    return row
  }))
}

async function ensureProformaId() {
  if (proforma.value?.id) return proforma.value.id
  const kept = form.items.slice()
  preserveSheetHistory = true
  try {
    await createBlank()
    if (proforma.value?.id) form.items.splice(0, form.items.length, ...kept)
    await sheetRef.value?.reload(form.items)
  } finally {
    preserveSheetHistory = false
  }
  return proforma.value?.id
}

async function uploadRowImage(row, file) {
  const piId = await ensureProformaId()
  if (!piId) throw new Error(t('proforma.saveFailed'))
  const res = await proformaUploadImageApi(piId, file)
  row.image_id = res.data.id
  row.image_url = res.data.url
}

function clearRowImage(row) {
  row.image_id = null
  row.image_url = ''
}


// 先保存再导出，避免 Excel 里是旧内容
async function exportExcel() {
  if (!form.items.length) {
    ElMessage.warning(t('proforma.needItems'))
    return
  }
  if (!(await guard.saveChanges())) return
  await orderDocuments?.exportFile('proforma', proforma.value.id)
}

async function openEditById(id) {
  await Promise.all([loadList(), loadCustomers()])
  const target =
    proformas.value.find((item) => item.id === id) || proformas.value[0] || null
  if (!target) return
  applyProforma(target)
  dialogVisible.value = true
}

async function onSmartConfirmed(result) {
  await Promise.all([loadList(), loadCustomers()])
  const created = proformas.value.find((item) => item.id === result.result_proforma)
  if (created) {
    applyProforma(created)
    orderDocuments?.select('proforma', created.id)
  }
  dialogVisible.value = true
  emit('changed')
}

function onOpenPair(result) {
  emit('open-pair', result)
}

async function createFrom(source) {
  await loadCustomers()
  if (!(await createBlank(source))) return false
  dialogVisible.value = true
  return true
}

function openImport() {
  smartImportVisible.value = true
}

async function removeById(id) {
  await loadList()
  const target = proformas.value.find((item) => item.id === id)
  if (!target) return
  applyProforma(target)
  await deleteCurrentProforma()
}

defineExpose({
  openEditById,
  createFrom,
  openImport,
  removeById,
})

</script>

<style scoped>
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
  width: 64px;
  height: 64px;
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
