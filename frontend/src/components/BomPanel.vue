<template>
  <DocumentEditorShell
    v-model="dialogVisible"
    :title="t('bom.dialogTitle')"
    :default-open="infoDefaultOpen"
    kind="bom"
    :before-leave="guard.beforeLeave"
  >
    <template #status>
      <el-tag :type="form.status === 'confirmed' ? 'success' : 'info'">
        {{ statusLabel(form.status) }}
      </el-tag>
    </template>
    <template #actions>
      <el-button v-if="canWrite" :loading="saving" @click="save('draft')">{{ t('bom.saveDraft') }}</el-button>
      <el-button v-if="canWrite" :loading="saving" @click="save('confirmed')">
        {{ t('bom.saveConfirm') }}
      </el-button>
      <el-button type="primary" :loading="orderDocuments?.exportingKind === 'bom'" @click="exportExcel">
        {{ t('orderDocs.export') }}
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
      <DocumentItemsTable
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
</template>

<script setup>
import { computed, inject, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import StockItemPicker from '@/components/StockItemPicker.vue'
import BomSmartImportDialog from '@/components/BomSmartImportDialog.vue'
import DocumentEditorShell from '@/components/DocumentEditorShell.vue'

import DocumentItemsTable from '@/components/DocumentItemsTable.vue'
import {
  bomCreateApi,
  bomDeleteApi,
  bomImportWorkbookApi,
  bomListApi,
  bomUpdateApi,
  bomUploadImageApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'


const props = defineProps({
  orderId: { type: [Number, String], required: true },
})

const emit = defineEmits(['changed'])

const { t } = useI18n()
const auth = useAuthStore()
const orderDocuments = inject('orderDocuments', null)
const canCreate = computed(() => auth.can('bom.create'))
const canEdit = computed(() => auth.can('bom.edit'))
const canWrite = computed(() => canEdit.value || canCreate.value)

const saving = ref(false)
const workbookImporting = ref(false)
const workbookImportInputRef = ref(null)
const smartImportVisible = ref(false)
const dialogVisible = ref(false)
const sheetRef = ref(null)
const infoDefaultOpen = ref([])
const pickerVisible = ref(false)
const boms = ref([])
const activeId = ref(null)
const bom = ref(null)


const form = reactive(blankForm())
const guard = useUnsavedGuard({
  t,
  canWrite,
  payload: () => buildPayload(),
  save: () => save(form.status),
  discard: () => applyBom(bom.value),
})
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

let preserveSheetHistory = false

function applyBom(s) {
  bom.value = s
  activeId.value = s?.id || null
  const base = blankForm()
  if (!s) {
    Object.assign(form, base)
    form.items = []
    guard.mark()
    if (!preserveSheetHistory) sheetRef.value?.reload(form.items)
    return
  }
  Object.keys(base).forEach((key) => {
    if (key === 'items') return
    form[key] = s[key] ?? base[key]
  })
  form.items = (s.items || []).map((it) => {
    const row = blankItem({ ...it })
    row.image_id = it.image_id ?? null
    row.image_url = it.image_url || it.stock_item_detail?.image_url || ''
    recalcRow(row)
    return row
  })
  guard.mark()
  if (!preserveSheetHistory) sheetRef.value?.reload(form.items)
}

function onSheetItems(items) {
  form.items = items
}

async function loadList() {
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
  }
}

// 先保存再导出，避免 Excel 里是旧内容
async function exportExcel() {
  if (!form.items.length) {
    ElMessage.warning(t('bom.needItems'))
    return
  }
  if (!(await guard.saveChanges())) return
  await orderDocuments?.exportFile('bom', bom.value.id)
}

async function openEditById(id) {
  await loadList()
  const target = boms.value.find((item) => item.id === id) || boms.value[0] || null
  if (!target) return
  applyBom(target)
  infoDefaultOpen.value = []
  dialogVisible.value = true
}

async function createFrom(source) {
  if (!(await createBlank(source))) return false
  infoDefaultOpen.value = ['info']
  dialogVisible.value = true
  return true
}

function openImport() {
  smartImportVisible.value = true
}

async function removeById(id) {
  await loadList()
  const target = boms.value.find((item) => item.id === id)
  if (!target) return
  applyBom(target)
  await deleteCurrentBom()
}

defineExpose({
  openEditById,
  createFrom,
  openImport,
  removeById,
})

async function deleteCurrentBom() {
  const id = bom.value?.id
  if (!id) return
  try {
    await ElMessageBox.confirm(t('bom.deleteBomConfirm'), t('bom.deleteBom'))
  } catch {
    return
  }
  try {
    await bomDeleteApi(id)
    dialogVisible.value = false
    ElMessage.success(t('bom.deleted'))
    activeId.value = null
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
  }
}

async function createBlank(source = 'none') {
  saving.value = true
  try {
    const res = await bomCreateApi(props.orderId, {
      title: '',
      version: 'V 1.0P',
      status: 'draft',
      items: [],
      prefill_source: source,
    })
    ElMessage.success(t('bom.created'))
    applyBom(res.data)
    await loadList()
    emit('changed')
    return true
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
    return false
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
    if (!bom.value?.id) return false
  }
  saving.value = true
  try {
    const res = await bomUpdateApi(bom.value.id, buildPayload(status))
    ElMessage.success(t('bom.saved'))
    applyBom(res.data)
    await loadList()
    emit('changed')
    return true
  } catch (e) {
    ElMessage.error(e?.message || t('bom.saveFailed'))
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
    orderDocuments?.select('bom', res.data.id)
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
  orderDocuments?.select('bom', bomData.id)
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
