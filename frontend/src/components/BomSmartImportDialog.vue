<template>
  <el-dialog
    :model-value="modelValue"
    :title="t('bom.smartImportTitle')"
    width="960px"
    append-to-body
    destroy-on-close
    class="bom-smart-import-dialog"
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
        <el-button type="primary" size="small" :loading="uploading">
          {{ t('bom.smartImportUpload') }}
        </el-button>
      </el-upload>
      <el-button
        v-if="job && ['pending', 'processing'].includes(job.status)"
        size="small"
        :loading="polling"
        @click="refreshJob"
      >
        {{ t('bom.smartImportRefresh') }}
      </el-button>
      <el-button
        v-if="job && ['failed', 'cancelled'].includes(job.status)"
        size="small"
        :loading="retrying"
        @click="retryJob"
      >
        {{ t('bom.smartImportRetry') }}
      </el-button>
      <span v-if="job" class="muted status-line">
        {{ statusLabel(job.status) }}
        <template v-if="job.source_kind"> · {{ sourceKindLabel(job.source_kind) }}</template>
        <template v-if="job.original_name"> · {{ job.original_name }}</template>
      </span>
    </div>

    <p class="hint muted">{{ t('bom.smartImportHint') }}</p>

    <div v-if="job?.status === 'failed'" class="error-box">
      {{ job.error || t('bom.smartImportFailed') }}
    </div>

    <div v-else-if="processing" class="muted processing-box">
      {{ t('bom.smartImportProcessing') }}
    </div>

    <template v-else-if="job?.status === 'ready' || (job?.status === 'confirmed' && editableItems.length)">
      <div v-if="(preview.issues || []).length" class="issues-box">
        <div class="issues-title">{{ t('bom.smartImportIssues') }}</div>
        <ul>
          <li v-for="(issue, idx) in preview.issues" :key="idx">{{ issue }}</li>
        </ul>
        <el-select
          v-if="needsQuantityKind"
          v-model="quantityKind"
          size="small"
          style="width: 220px; margin-top: 8px"
          :placeholder="t('bom.smartImportQuantityKind')"
          @change="onQuantityKindChange"
        >
          <el-option :label="t('bom.smartImportQtyUnit')" value="unit_usage" />
          <el-option :label="t('bom.smartImportQtyPurchase')" value="purchase_total" />
        </el-select>
      </div>

      <el-table :data="editableItems" size="small" border max-height="420" row-key="_key">
        <el-table-column :label="t('bom.smartImportExclude')" width="70" align="center">
          <template #default="{ row }">
            <el-checkbox v-model="row.excluded" :disabled="!canEditPreview" />
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.smartImportRowType')" width="100">
          <template #default="{ row }">
            <el-select v-model="row.row_type" size="small" :disabled="!canEditPreview">
              <el-option :label="t('bom.addItem')" value="item" />
              <el-option :label="t('bom.groupRow')" value="group" />
              <el-option :label="t('bom.productRow')" value="product" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.partName')" min-width="140">
          <template #default="{ row }">
            <el-input v-model="row.part_name" size="small" :disabled="!canEditPreview" />
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.description')" min-width="160">
          <template #default="{ row }">
            <el-input v-model="row.description" size="small" :disabled="!canEditPreview" />
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.quantity')" width="110">
          <template #default="{ row }">
            <el-input v-model="row.quantity" size="small" :disabled="!canEditPreview" />
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.unitPrice')" width="140">
          <template #default="{ row }">
            <div class="price-cell">
              <el-input
                v-model="row.unit_price"
                size="small"
                :disabled="!canEditPreview || row.price_missing"
              />
              <el-checkbox
                v-model="row.price_missing"
                :disabled="!canEditPreview || row.row_type !== 'item'"
                @change="(v) => onPriceMissing(row, v)"
              >
                {{ t('bom.smartImportPriceMissing') }}
              </el-checkbox>
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.vendorName')" min-width="120">
          <template #default="{ row }">
            <el-input v-model="row.vendor_name" size="small" :disabled="!canEditPreview" />
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.smartImportSource')" min-width="120">
          <template #default="{ row }">
            <span class="muted source-text">{{ formatSource(row.source) }}</span>
            <div v-if="(row.issues || []).length" class="row-issues">
              {{ (row.issues || []).join(', ') }}
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('bom.image')" width="70" align="center">
          <template #default="{ row }">
            <span v-if="row.has_image || row.image_token">✓</span>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
      </el-table>
    </template>

    <div v-else-if="pendingJobs.length" class="pending-list">
      <div class="issues-title">{{ t('bom.smartImportRecent') }}</div>
      <ul>
        <li v-for="item in pendingJobs" :key="item.id" class="pending-row">
          <button type="button" class="linkish" @click="openJob(item)">
            #{{ item.id }} {{ item.original_name }} · {{ statusLabel(item.status) }}
          </button>
        </li>
      </ul>
    </div>

    <template #footer>
      <el-button @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
      <el-button
        v-if="job && job.status !== 'confirmed' && job.status !== 'cancelled'"
        :loading="cancelling"
        @click="cancelJob"
      >
        {{ t('bom.smartImportCancel') }}
      </el-button>
      <el-button
        v-if="canEditPreview"
        type="primary"
        plain
        :loading="saving"
        @click="savePreview"
      >
        {{ t('bom.smartImportSavePreview') }}
      </el-button>
      <el-button
        v-if="canEditPreview"
        type="primary"
        :loading="confirming"
        @click="confirmJob"
      >
        {{ t('bom.smartImportConfirm') }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  bomSmartImportCancelApi,
  bomSmartImportConfirmApi,
  bomSmartImportDetailApi,
  bomSmartImportListApi,
  bomSmartImportRetryApi,
  bomSmartImportUpdateApi,
  bomSmartImportUploadApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  orderId: { type: [Number, String], required: true },
})

const emit = defineEmits(['update:modelValue', 'confirmed'])

const { t } = useI18n()
const auth = useAuthStore()
const canCreate = computed(() => auth.can('bom.create'))

const job = ref(null)
const pendingJobs = ref([])
const editableItems = ref([])
const quantityKind = ref('')
const uploading = ref(false)
const polling = ref(false)
const saving = ref(false)
const confirming = ref(false)
const cancelling = ref(false)
const retrying = ref(false)
let pollTimer = null

const preview = computed(() => job.value?.preview || {})
const processing = computed(() =>
  Boolean(job.value && ['pending', 'processing'].includes(job.value.status)),
)
const canEditPreview = computed(() => job.value?.status === 'ready')
const needsQuantityKind = computed(() =>
  (preview.value.issues || []).some((x) => String(x).includes('数量口径')),
)

function statusLabel(status) {
  return t(`bom.smartImportStatus.${status || 'pending'}`)
}

function sourceKindLabel(kind) {
  return t(`bom.smartImportKind.${kind || 'hetero_xlsx'}`)
}

function formatSource(source) {
  if (!source || typeof source !== 'object') return ''
  if (source.cell) return `${source.sheet || ''} ${source.cell}`.trim()
  if (source.page) return `p.${source.page}`
  if (source.row) return `row ${source.row}`
  return source.kind || ''
}

function hydrateItems(items) {
  return (items || []).map((row, idx) => ({
    ...row,
    _key: `${row.line_no || idx}-${row.part_name || ''}-${idx}`,
    excluded: Boolean(row.excluded),
    price_missing: Boolean(row.price_missing),
    issues: Array.isArray(row.issues) ? [...row.issues] : [],
  }))
}

function applyJob(data) {
  job.value = data
  editableItems.value = hydrateItems(data?.preview?.items)
  quantityKind.value = data?.preview?.source_meta?.quantity_kind || ''
  if (['pending', 'processing'].includes(data?.status)) startPoll()
  else stopPoll()
}

function onPriceMissing(row, value) {
  if (value) row.unit_price = '0'
}

function onQuantityKindChange(value) {
  if (!job.value?.preview) return
  const meta = { ...(job.value.preview.source_meta || {}), quantity_kind: value }
  const issues = (job.value.preview.issues || []).filter(
    (x) => !String(x).includes('数量口径'),
  )
  job.value = {
    ...job.value,
    preview: {
      ...job.value.preview,
      source_meta: meta,
      issues,
    },
  }
}

function buildPreviewPayload() {
  const header = preview.value.header || {}
  const source_meta = {
    ...(preview.value.source_meta || {}),
    quantity_kind: quantityKind.value || preview.value.source_meta?.quantity_kind || 'unknown',
  }
  let issues = [...(preview.value.issues || [])]
  if (source_meta.quantity_kind && source_meta.quantity_kind !== 'unknown') {
    issues = issues.filter((x) => !String(x).includes('数量口径'))
  }
  return {
    header,
    items: editableItems.value.map(({ _key, ...rest }) => rest),
    issues,
    column_map: preview.value.column_map || {},
    source_meta,
  }
}

async function loadRecent() {
  try {
    const res = await bomSmartImportListApi(props.orderId)
    pendingJobs.value = (res.data || []).filter((j) =>
      ['pending', 'processing', 'ready', 'failed'].includes(j.status),
    )
  } catch {
    pendingJobs.value = []
  }
}

async function openJob(item) {
  polling.value = true
  try {
    const res = await bomSmartImportDetailApi(props.orderId, item.id)
    applyJob(res.data)
  } catch (e) {
    ElMessage.error(e?.message || t('bom.smartImportFailed'))
  } finally {
    polling.value = false
  }
}

async function refreshJob() {
  if (!job.value?.id) return
  polling.value = true
  try {
    const res = await bomSmartImportDetailApi(props.orderId, job.value.id)
    applyJob(res.data)
  } catch (e) {
    ElMessage.error(e?.message || t('bom.smartImportFailed'))
  } finally {
    polling.value = false
  }
}

function startPoll() {
  stopPoll()
  pollTimer = setInterval(() => {
    if (!job.value?.id) return
    if (!['pending', 'processing'].includes(job.value.status)) {
      stopPoll()
      return
    }
    bomSmartImportDetailApi(props.orderId, job.value.id)
      .then((res) => applyJob(res.data))
      .catch(() => {})
  }, 2000)
}

function stopPoll() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function onUpload(opt) {
  const file = opt?.file
  if (!file) return
  const name = (file.name || '').toLowerCase()
  if (!name.endsWith('.xlsx') && !name.endsWith('.pdf')) {
    ElMessage.warning(t('bom.smartImportInvalidType'))
    return
  }
  uploading.value = true
  try {
    const res = await bomSmartImportUploadApi(props.orderId, file)
    applyJob(res.data)
    ElMessage.success(t('bom.smartImportUploaded'))
    await loadRecent()
  } catch (e) {
    ElMessage.error(e?.message || t('bom.smartImportFailed'))
  } finally {
    uploading.value = false
  }
}

async function savePreview() {
  if (!job.value?.id) return
  saving.value = true
  try {
    const res = await bomSmartImportUpdateApi(
      props.orderId,
      job.value.id,
      buildPreviewPayload(),
    )
    applyJob(res.data)
    ElMessage.success(t('bom.smartImportPreviewSaved'))
  } catch (e) {
    ElMessage.error(e?.message || t('bom.smartImportFailed'))
  } finally {
    saving.value = false
  }
}

async function confirmJob() {
  if (!job.value?.id) return
  confirming.value = true
  try {
    await bomSmartImportUpdateApi(props.orderId, job.value.id, buildPreviewPayload())
    const res = await bomSmartImportConfirmApi(props.orderId, job.value.id)
    ElMessage.success(t('bom.smartImportConfirmSuccess'))
    emit('confirmed', res.data)
    emit('update:modelValue', false)
  } catch (e) {
    ElMessage.error(e?.message || t('bom.smartImportFailed'))
    await refreshJob()
  } finally {
    confirming.value = false
  }
}

async function cancelJob() {
  if (!job.value?.id) return
  cancelling.value = true
  try {
    const res = await bomSmartImportCancelApi(props.orderId, job.value.id)
    applyJob(res.data)
    ElMessage.success(t('bom.smartImportCancelled'))
    await loadRecent()
  } catch (e) {
    ElMessage.error(e?.message || t('bom.smartImportFailed'))
  } finally {
    cancelling.value = false
  }
}

async function retryJob() {
  if (!job.value?.id) return
  retrying.value = true
  try {
    const res = await bomSmartImportRetryApi(props.orderId, job.value.id)
    applyJob(res.data)
    ElMessage.success(t('bom.smartImportRetried'))
  } catch (e) {
    ElMessage.error(e?.message || t('bom.smartImportFailed'))
  } finally {
    retrying.value = false
  }
}

function onClosed() {
  stopPoll()
  job.value = null
  editableItems.value = []
}

watch(
  () => props.modelValue,
  async (open) => {
    if (open) {
      await loadRecent()
      const ready = pendingJobs.value.find((j) => j.status === 'ready')
      if (ready) await openJob(ready)
    } else {
      stopPoll()
    }
  },
)

onBeforeUnmount(stopPoll)
</script>

<style scoped>
.smart-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.hint {
  margin: 0 0 12px;
  font-size: 13px;
}
.status-line {
  font-size: 13px;
}
.processing-box,
.error-box,
.issues-box,
.pending-list {
  margin-bottom: 12px;
  padding: 10px 12px;
  border-radius: 6px;
  background: var(--el-fill-color-light);
}
.error-box {
  color: var(--el-color-danger);
}
.issues-title {
  font-weight: 600;
  margin-bottom: 6px;
}
.issues-box ul,
.pending-list ul {
  margin: 0;
  padding-left: 18px;
}
.price-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.source-text,
.row-issues {
  font-size: 12px;
}
.row-issues {
  color: var(--el-color-warning);
}
.linkish {
  border: 0;
  background: transparent;
  color: var(--el-color-primary);
  cursor: pointer;
  padding: 0;
  text-align: left;
}
.pending-row {
  margin: 4px 0;
}
.muted {
  color: var(--el-text-color-secondary);
}
</style>
