<template>
  <el-dialog
    :model-value="modelValue"
    :title="t('documentSmart.title')"
    width="980px"
    append-to-body
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
    @closed="onClosed"
  >
    <div class="smart-toolbar">
      <el-upload
        v-if="canCreate"
        :show-file-list="false"
        accept=".xlsx,.pdf"
        :disabled="uploading || processing"
        :http-request="onUpload"
      >
        <el-button type="primary" size="small" :loading="uploading">{{ t('documentSmart.upload') }}</el-button>
      </el-upload>
      <el-button v-if="processing" size="small" :loading="polling" @click="refreshJob">{{ t('documentSmart.refresh') }}</el-button>
      <el-button v-if="job && ['failed', 'cancelled'].includes(job.status)" size="small" :loading="retrying" @click="retryJob">
        {{ t('documentSmart.retry') }}
      </el-button>
      <span v-if="job" class="muted">
        {{ t(`documentSmart.status.${job.status}`) }}
        <template v-if="job.source_kind"> · {{ t(`documentSmart.kind.${job.source_kind}`) }}</template>
        <template v-if="job.original_name"> · {{ job.original_name }}</template>
      </span>
    </div>
    <p class="hint muted">{{ t('documentSmart.hint') }}</p>
    <div v-if="job?.status === 'failed'" class="error-box">{{ job.error || t('documentSmart.failed') }}</div>
    <div v-else-if="processing" class="muted processing-box">{{ t('documentSmart.processing') }}</div>
    <template v-else-if="canEditPreview">
      <div v-if="(headerIssues || []).length" class="issues-box">
        <div class="issues-title">{{ t('documentSmart.issues') }}</div>
        <ul>
          <li v-for="(issue, idx) in headerIssues" :key="idx">{{ issue }}</li>
        </ul>
      </div>
      <div class="header-grid">
        <template v-if="targetKind === 'ordersheet'">
          <el-input v-model="header.customer_display" size="small" :placeholder="t('ordersheet.customerDisplay')" />
          <el-input v-model="header.end_customer_display" size="small" :placeholder="t('ordersheet.endCustomerDisplay')" />
          <el-input v-model="header.order_date" size="small" :placeholder="t('ordersheet.orderDate')" />
          <el-input v-model="header.export_date" size="small" :placeholder="t('ordersheet.exportDate')" />
        </template>
        <template v-else-if="targetKind === 'proforma'">
          <el-input v-model="header.pi_no" size="small" placeholder="PI No" />
          <el-input v-model="header.issue_date" size="small" :placeholder="t('proforma.issueDate')" />
          <el-input v-model="header.customer_name" size="small" :placeholder="t('proforma.customer')" />
          <el-input v-model="header.exchange_rate" size="small" :placeholder="t('proforma.exchangeRate')" />
          <el-input v-model="header.freight_amount" size="small" :placeholder="t('proforma.freightAmount')" />
        </template>
        <template v-else>
          <el-select v-model="header.transport_mode" size="small" :placeholder="t('documentSmart.transportMode')">
            <el-option :label="t('documentSmart.air')" value="air" />
            <el-option :label="t('documentSmart.sea')" value="sea" />
          </el-select>
          <el-input v-model="header.invoice_no" size="small" :placeholder="t('shipment.invoiceNo')" />
          <el-input v-model="header.consignee_name" size="small" :placeholder="t('shipment.consigneeName')" />
          <el-input v-model="header.port_of_loading" size="small" :placeholder="t('shipment.portOfLoading')" />
          <el-input v-model="header.final_destination" size="small" :placeholder="t('shipment.finalDestination')" />
        </template>
      </div>
      <el-table :data="editableItems" size="small" border max-height="420">
        <el-table-column :label="t('documentSmart.exclude')" width="70" align="center">
          <template #default="{ row }"><el-checkbox v-model="row.excluded" /></template>
        </el-table-column>
        <el-table-column v-for="col in columns" :key="col.key" :label="col.label" :min-width="col.width">
          <template #default="{ row }"><el-input v-model="row[col.key]" size="small" /></template>
        </el-table-column>
        <el-table-column :label="t('documentSmart.source')" min-width="120">
          <template #default="{ row }">
            <span class="muted">{{ formatSource(row.source) }}</span>
            <div v-if="(row.issues || []).length" class="row-issues">{{ row.issues.join(', ') }}</div>
          </template>
        </el-table-column>
      </el-table>
    </template>
    <div v-else-if="pendingJobs.length" class="pending-list">
      <div class="issues-title">{{ t('documentSmart.recent') }}</div>
      <ul>
        <li v-for="item in pendingJobs" :key="item.id">
          <button type="button" class="linkish" @click="openJob(item)">#{{ item.id }} {{ item.original_name }}</button>
        </li>
      </ul>
    </div>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
      <el-button v-if="job && !['confirmed', 'cancelled'].includes(job.status)" :loading="cancelling" @click="cancelJob">
        {{ t('documentSmart.cancel') }}
      </el-button>
      <el-button v-if="canEditPreview" plain type="primary" :loading="saving" @click="savePreview">{{ t('documentSmart.savePreview') }}</el-button>
      <el-button v-if="canEditPreview" type="primary" :loading="confirming" @click="confirmJob">{{ t('documentSmart.confirm') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  documentSmartImportCancelApi,
  documentSmartImportConfirmApi,
  documentSmartImportDetailApi,
  documentSmartImportListApi,
  documentSmartImportRetryApi,
  documentSmartImportUpdateApi,
  documentSmartImportUploadApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  orderId: { type: [Number, String], required: true },
  targetKind: { type: String, required: true },
})
const emit = defineEmits(['update:modelValue', 'confirmed', 'open-pair'])
const { t } = useI18n()
const auth = useAuthStore()
const permissionCode = {
  ordersheet: 'ordersheet.create',
  proforma: 'pi.create',
  shipment: 'shipment.create',
}
const canCreate = computed(() => auth.can(permissionCode[props.targetKind]))
const job = ref(null)
const pendingJobs = ref([])
const editableItems = ref([])
const header = reactive({})
const uploading = ref(false)
const polling = ref(false)
const saving = ref(false)
const confirming = ref(false)
const cancelling = ref(false)
const retrying = ref(false)
let pollTimer = null

const processing = computed(() => Boolean(job.value && ['pending', 'processing'].includes(job.value.status)))
const canEditPreview = computed(() => job.value?.status === 'ready')
const headerIssues = computed(() => job.value?.preview?.issues || [])
const columns = computed(() => {
  if (props.targetKind === 'ordersheet') {
    return [
      { key: 'description', label: t('ordersheet.description'), width: 160 },
      { key: 'model_no', label: t('ordersheet.modelNo'), width: 120 },
      { key: 'quantity', label: t('ordersheet.quantity'), width: 90 },
      { key: 'spare_quantity', label: t('ordersheet.spareQuantity'), width: 100 },
      { key: 'hs_code', label: t('ordersheet.hsCode'), width: 110 },
    ]
  }
  if (props.targetKind === 'proforma') {
    return [
      { key: 'model_name', label: t('proforma.model'), width: 160 },
      { key: 'quantity', label: t('proforma.quantity'), width: 90 },
      { key: 'unit_price', label: t('proforma.unitPrice'), width: 100 },
      { key: 'real_price', label: t('proforma.realPrice'), width: 100 },
      { key: 'remark', label: t('proforma.itemRemark'), width: 120 },
    ]
  }
  return [
    { key: 'description', label: t('shipment.description'), width: 150 },
    { key: 'name_cn', label: t('shipment.nameCn'), width: 120 },
    { key: 'quantity', label: t('shipment.quantity'), width: 90 },
    { key: 'cartons', label: t('shipment.cartons'), width: 90 },
    { key: 'qty_per_carton', label: t('shipment.qtyPerCarton'), width: 100 },
    { key: 'gross_per_carton', label: t('shipment.grossPerCarton'), width: 100 },
    { key: 'length_cm', label: t('shipment.L'), width: 80 },
    { key: 'width_cm', label: t('shipment.W'), width: 80 },
    { key: 'height_cm', label: t('shipment.H'), width: 80 },
    { key: 'hs_code', label: t('shipment.hsCode'), width: 110 },
  ]
})

function formatSource(source) {
  if (!source) return ''
  if (source.page) return `p.${source.page}`
  if (source.cell) return `${source.sheet || ''} ${source.cell}`.trim()
  if (source.row) return `${source.sheet || ''} row ${source.row}`.trim()
  return ''
}

function primaryResultText(data) {
  if (data.target_kind === 'ordersheet') return t('documentSmart.resultOrdersheetOk')
  if (data.target_kind === 'proforma') return t('documentSmart.resultProformaOk')
  return t('documentSmart.resultShipment')
}

function pairInfoText(data) {
  if (data.target_kind === 'ordersheet') {
    if (data.pair_status === 'created') return t('documentSmart.resultOrdersheetPairCreated')
    if (data.pair_status === 'overwritten') return t('documentSmart.resultOrdersheetPairOverwritten')
    if (data.pair_status === 'skipped_exists') return t('documentSmart.resultOrdersheetPairSkipped')
    if (data.pair_status === 'skipped_permission') return t('documentSmart.resultOrdersheetPairNoPerm')
  }
  if (data.target_kind === 'proforma') {
    if (data.pair_status === 'created') return t('documentSmart.resultProformaPairCreated')
    if (data.pair_status === 'overwritten') return t('documentSmart.resultProformaPairOverwritten')
    if (data.pair_status === 'skipped_exists') return t('documentSmart.resultProformaPairSkipped')
    if (data.pair_status === 'skipped_permission') return t('documentSmart.resultProformaPairNoPerm')
  }
  return ''
}

function overwriteConfirmMessage(errors) {
  const lines = [t('documentSmart.overwriteBody')]
  const primary = errors?.primary
  if (primary?.kind === 'ordersheet') {
    lines.push(t('documentSmart.overwritePrimaryOrdersheet', { id: primary.id }))
  } else if (primary?.kind === 'proforma') {
    lines.push(t('documentSmart.overwritePrimaryProforma', { id: primary.id }))
  }
  const pair = errors?.pair
  if (pair?.kind === 'ordersheet') {
    lines.push(t('documentSmart.overwritePairOrdersheet', { id: pair.id }))
  } else if (pair?.kind === 'proforma') {
    lines.push(t('documentSmart.overwritePairProforma', { id: pair.id }))
  }
  return lines.join('\n')
}

async function notifyConfirmResult(data) {
  ElMessage.success(primaryResultText(data))
  const pairInfo = pairInfoText(data)
  if (data.target_kind === 'shipment' || !data.pair_status || data.pair_status === 'not_applicable') {
    return
  }
  if (data.pair_status === 'created' || data.pair_status === 'overwritten') {
    const askKey =
      data.target_kind === 'ordersheet'
        ? data.pair_status === 'overwritten'
          ? 'documentSmart.pairOverwrittenAskProforma'
          : 'documentSmart.pairCreatedAskProforma'
        : data.pair_status === 'overwritten'
          ? 'documentSmart.pairOverwrittenAskOrdersheet'
          : 'documentSmart.pairCreatedAskOrdersheet'
    const confirmLabel =
      data.target_kind === 'ordersheet'
        ? t('documentSmart.editPairProforma')
        : t('documentSmart.editPairOrdersheet')
    try {
      await ElMessageBox.confirm(pairInfo || t(askKey), t(askKey), {
        type: 'success',
        confirmButtonText: confirmLabel,
        cancelButtonText: t('documentSmart.pairCreatedCancel'),
        distinguishCancelAndClose: true,
      })
      emit('open-pair', data)
    } catch {
      // user cancelled or closed — keep primary editor flow only
    }
    return
  }
  if (pairInfo) ElMessage.info(pairInfo)
}

function applyJob(data) {
  job.value = data
  editableItems.value = (data?.preview?.items || []).map((row) => ({ ...row, excluded: Boolean(row.excluded), issues: row.issues || [] }))
  Object.keys(header).forEach((key) => delete header[key])
  Object.assign(header, data?.preview?.header || {})
  if (['pending', 'processing'].includes(data?.status)) startPoll()
  else stopPoll()
}

function stopPoll() {
  if (pollTimer) clearTimeout(pollTimer)
  pollTimer = null
}

function startPoll() {
  stopPoll()
  pollTimer = setTimeout(async () => {
    if (job.value?.id) await refreshJob()
  }, 2000)
}

async function loadRecent() {
  const res = await documentSmartImportListApi(props.orderId, props.targetKind)
  pendingJobs.value = (res.data || []).filter((item) => ['pending', 'processing', 'ready', 'failed'].includes(item.status))
}

async function openJob(item) {
  const res = await documentSmartImportDetailApi(props.orderId, item.id)
  applyJob(res.data)
}

async function refreshJob() {
  if (!job.value?.id) return
  polling.value = true
  try {
    await openJob(job.value)
  } finally {
    polling.value = false
  }
}

function buildPreview() {
  return {
    header: { ...header },
    items: editableItems.value.map((row) => ({ ...row })),
    issues: headerIssues.value,
    source_meta: job.value?.preview?.source_meta || {},
  }
}

async function onUpload(option) {
  const file = option.file
  const name = (file?.name || '').toLowerCase()
  if (!name.endsWith('.xlsx') && !name.endsWith('.pdf')) {
    ElMessage.warning(t('documentSmart.invalidType'))
    return
  }
  uploading.value = true
  try {
    const res = await documentSmartImportUploadApi(props.orderId, props.targetKind, file)
    applyJob(res.data)
    ElMessage.success(t('documentSmart.uploaded'))
  } catch (error) {
    ElMessage.error(error?.message || t('documentSmart.failed'))
  } finally {
    uploading.value = false
  }
}

async function savePreview() {
  saving.value = true
  try {
    const res = await documentSmartImportUpdateApi(props.orderId, job.value.id, buildPreview())
    applyJob(res.data)
    ElMessage.success(t('documentSmart.previewSaved'))
  } catch (error) {
    ElMessage.error(error?.message || t('documentSmart.failed'))
  } finally {
    saving.value = false
  }
}

async function confirmJob() {
  confirming.value = true
  try {
    await documentSmartImportUpdateApi(props.orderId, job.value.id, buildPreview())
    let res
    try {
      res = await documentSmartImportConfirmApi(props.orderId, job.value.id, { overwrite: false })
    } catch (error) {
      if (error?.code !== 'DOC_SMART_OVERWRITE_REQUIRED') throw error
      try {
        await ElMessageBox.confirm(
          overwriteConfirmMessage(error.errors),
          t('documentSmart.overwriteTitle'),
          {
            type: 'warning',
            confirmButtonText: t('documentSmart.overwriteConfirm'),
            cancelButtonText: t('documentSmart.overwriteCancel'),
            distinguishCancelAndClose: true,
          },
        )
      } catch {
        return
      }
      res = await documentSmartImportConfirmApi(props.orderId, job.value.id, { overwrite: true })
    }
    emit('update:modelValue', false)
    emit('confirmed', res.data)
    await notifyConfirmResult(res.data)
  } catch (error) {
    ElMessage.error(error?.message || t('documentSmart.failed'))
  } finally {
    confirming.value = false
  }
}

async function cancelJob() {
  cancelling.value = true
  try {
    const res = await documentSmartImportCancelApi(props.orderId, job.value.id)
    applyJob(res.data)
    ElMessage.success(t('documentSmart.cancelled'))
  } catch (error) {
    ElMessage.error(error?.message || t('documentSmart.failed'))
  } finally {
    cancelling.value = false
  }
}

async function retryJob() {
  retrying.value = true
  try {
    const res = await documentSmartImportRetryApi(props.orderId, job.value.id)
    applyJob(res.data)
    ElMessage.success(t('documentSmart.retried'))
  } catch (error) {
    ElMessage.error(error?.message || t('documentSmart.failed'))
  } finally {
    retrying.value = false
  }
}

function onClosed() {
  stopPoll()
}

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) {
      stopPoll()
      return
    }
    try {
      await loadRecent()
      const ready = pendingJobs.value.find((item) => item.status === 'ready')
      if (ready) await openJob(ready)
    } catch (error) {
      ElMessage.error(error?.message || t('documentSmart.failed'))
    }
  },
)

onBeforeUnmount(stopPoll)
</script>

<style scoped>
.smart-toolbar, .header-grid { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; }
.header-grid > * { width: 180px; }
.hint { margin: 0 0 12px; font-size: 13px; }
.processing-box, .error-box, .issues-box, .pending-list { margin-bottom: 12px; padding: 10px 12px; border-radius: 6px; background: var(--el-fill-color-light); }
.error-box { color: var(--el-color-danger); }
.issues-title { font-weight: 600; margin-bottom: 6px; }
.row-issues { color: var(--el-color-warning); font-size: 12px; }
.linkish { border: 0; background: transparent; color: var(--el-color-primary); cursor: pointer; padding: 0; }
.muted { color: var(--el-text-color-secondary); }
</style>
