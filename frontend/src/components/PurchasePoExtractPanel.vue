<template>
  <section class="po-extract-panel" v-loading="loading">
    <div class="panel-head">
      <h3>{{ t('purchasePo.title') }}</h3>
      <div class="panel-actions">
        <el-button
          v-if="visibleExtracts.length"
          link
          type="primary"
          :loading="translating"
          @click="toggleTranslation"
        >
          {{ translating ? t('order.translating') : t('order.translate') }}
        </el-button>
        <el-button link type="primary" :loading="backfilling" @click="backfill">
          {{ t('purchasePo.backfill') }}
        </el-button>
        <el-button link type="primary" :loading="loading" @click="loadAll">
          {{ t('purchasePo.refresh') }}
        </el-button>
      </div>
    </div>
    <p class="hint muted">{{ t('purchasePo.hint') }}</p>

    <!-- 样品价格（图片上传展示） -->
    <div class="po-section">
      <div class="section-head">
        <h4>{{ t('purchasePo.sampleTitle') }}</h4>
        <div class="section-actions">
          <template v-if="!sampleEditing">
            <el-button size="small" @click="startSampleEdit">{{ t('purchasePo.sampleEdit') }}</el-button>
          </template>
          <template v-else>
            <el-button size="small" @click="cancelSampleEdit">{{ t('common.cancel') }}</el-button>
            <el-button size="small" type="primary" :loading="sampleSaving" @click="saveSample">
              {{ t('purchasePo.saveSample') }}
            </el-button>
          </template>
        </div>
      </div>
      <p class="hint muted">{{ t('purchasePo.sampleHint') }}</p>
      <div v-if="!sampleEditing">
        <div v-if="sampleImageHtml" class="rich-readonly" v-html="sampleImageHtml" />
        <p v-else class="muted">{{ t('purchasePo.sampleEmpty') }}</p>
      </div>
      <RichTextEditor
        v-else
        ref="sampleEditorRef"
        v-model="sampleDraft"
        :placeholder="t('order.imageEditorPlaceholder')"
        :upload-image="uploadSampleImage"
        :upload-file="uploadSampleFile"
        :image-label="t('order.attachImage')"
        :file-label="t('order.attachFile')"
        :drop-hint="t('order.composerDropHint')"
      />
    </div>

    <!-- 成本价格（自动提取） -->
    <div class="po-section cost-section">
      <div class="section-head">
        <h4>{{ t('purchasePo.costTitle') }}</h4>
      </div>
      <EmptyState
        v-if="!loading && !visibleExtracts.length"
        size="inline"
        :text="t('purchasePo.empty')"
      />
      <template v-else>
        <div v-for="doc in visibleExtracts" :key="doc.id" class="po-doc">
          <div class="po-doc-head">
            <div class="po-doc-main">
              <strong>{{ doc.po_no || t('purchasePo.unknownPo') }}</strong>
              <span class="muted">{{ doc.supplier_name || '—' }}</span>
              <div
                v-if="translatedDocText(doc, 'supplier_name')"
                class="translated"
              >
                {{ t('order.translationLabel') }}：{{ translatedDocText(doc, 'supplier_name') }}
              </div>
              <el-tag size="small" :type="statusType(doc.status)">
                {{ statusLabel(doc.status) }}
              </el-tag>
            </div>
            <div class="po-doc-side">
              <div class="po-doc-meta muted">
                <span v-if="doc.currency">{{ doc.currency }}</span>
                <span v-if="doc.payment_term">{{ doc.payment_term }}</span>
                <span>{{ doc.source_file || '—' }}</span>
              </div>
              <el-button
                v-if="doc.status === 'failed'"
                class="doc-close"
                link
                type="danger"
                :loading="deletingId === doc.id"
                :aria-label="t('purchasePo.deleteFailed')"
                @click="removeFailedExtract(doc)"
              >
                ×
              </el-button>
            </div>
          </div>
          <p v-if="doc.status === 'failed' && doc.error" class="error-line">{{ doc.error }}</p>
          <el-table
            v-if="doc.lines?.length"
            :data="doc.lines"
            size="small"
            border
            class="po-table"
            show-summary
            :summary-method="(param) => docAmountSummary(param, doc)"
          >
            <el-table-column :label="t('purchasePo.lineNo')" prop="line_no" width="60" />
            <el-table-column :label="t('purchasePo.product')" min-width="120">
              <template #default="{ row }">
                <div>{{ row.product || '—' }}</div>
                <div v-if="translatedLineText(doc, row, 'product')" class="translated">
                  {{ t('order.translationLabel') }}：{{ translatedLineText(doc, row, 'product') }}
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('purchasePo.description')" min-width="140">
              <template #default="{ row }">
                <div>{{ row.description || '—' }}</div>
                <div v-if="translatedLineText(doc, row, 'description')" class="translated">
                  {{ t('order.translationLabel') }}：{{ translatedLineText(doc, row, 'description') }}
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('purchasePo.attr')" min-width="90">
              <template #default="{ row }">
                <div>{{ row.attr_text || '—' }}</div>
                <div v-if="translatedLineText(doc, row, 'attr_text')" class="translated">
                  {{ t('order.translationLabel') }}：{{ translatedLineText(doc, row, 'attr_text') }}
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('purchasePo.supplierPn')" min-width="90">
              <template #default="{ row }">
                <div>{{ row.supplier_pn || '—' }}</div>
                <div v-if="translatedLineText(doc, row, 'supplier_pn')" class="translated">
                  {{ t('order.translationLabel') }}：{{ translatedLineText(doc, row, 'supplier_pn') }}
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('purchasePo.unit')" prop="unit" width="70" />
            <el-table-column :label="t('purchasePo.quantity')" width="90">
              <template #default="{ row }">{{ formatQty(row.quantity) }}</template>
            </el-table-column>
            <el-table-column :label="t('purchasePo.unitPrice')" width="100">
              <template #default="{ row }">{{ formatMoney(row.unit_price) }}</template>
            </el-table-column>
            <el-table-column :label="t('purchasePo.amount')" prop="amount" width="110">
              <template #default="{ row }">{{ formatMoney(row.amount) }}</template>
            </el-table-column>
            <el-table-column :label="t('purchasePo.deliveryDate')" prop="delivery_date" width="110" />
          </el-table>
          <p v-else-if="doc.status === 'skipped_duplicate'" class="muted skip-hint">
            {{ t('purchasePo.skippedDuplicate') }}
          </p>
        </div>

        <div v-if="grandTotalLines.length" class="grand-total">
          <strong>{{ t('purchasePo.grandTotal') }}</strong>
          <span
            v-for="item in grandTotalLines"
            :key="item.currency || '_'"
            class="grand-total-item"
          >
            <span v-if="item.currency" class="muted">{{ item.currency }}</span>
            {{ formatMoney(item.amount) }}
          </span>
        </div>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  arrivalTranslationApi,
  orderRichFileApi,
  orderRichMediaApi,
  purchasePoExtractBackfillApi,
  purchasePoExtractDeleteApi,
  purchasePoExtractListApi,
  purchaseSamplePriceGetApi,
  purchaseSamplePriceSaveApi,
} from '@/api'
import EmptyState from '@/components/EmptyState.vue'

const RichTextEditor = defineAsyncComponent(() => import('@/components/RichTextEditor.vue'))

const LINE_TEXT_FIELDS = ['product', 'description', 'attr_text', 'supplier_pn']
const DOC_TEXT_FIELDS = ['supplier_name']

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})

const { t, locale } = useI18n()
const loading = ref(false)
const backfilling = ref(false)
const sampleSaving = ref(false)
const sampleEditing = ref(false)
const sampleDraft = ref('')
const sampleImageHtml = ref('')
const sampleEditorRef = ref(null)
const translating = ref(false)
const showTranslation = ref(false)
const translations = ref({})
const extracts = ref([])
const visibleExtracts = computed(() =>
  extracts.value.filter((doc) => doc.status !== 'failed'),
)
const deletingId = ref(null)
let pollTimer = null

const grandTotalLines = computed(() => {
  const byCurrency = {}
  for (const doc of visibleExtracts.value) {
    const currency = doc.currency || ''
    for (const line of doc.lines || []) {
      const amount = Number(line.amount)
      if (!Number.isFinite(amount)) continue
      byCurrency[currency] = (byCurrency[currency] || 0) + amount
    }
  }
  return Object.entries(byCurrency).map(([currency, amount]) => ({ currency, amount }))
})

function formatQty(value) {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  if (!Number.isFinite(num)) return '—'
  return String(Math.round(num))
}

function formatMoney(value) {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  if (!Number.isFinite(num)) return '—'
  return num.toFixed(2)
}

function docAmountSummary({ columns }, doc) {
  const sums = columns.map((col, index) => {
    if (index === 0) return t('purchasePo.docTotal')
    if (col.property === 'amount') {
      let total = 0
      for (const line of doc.lines || []) {
        const amount = Number(line.amount)
        if (Number.isFinite(amount)) total += amount
      }
      const prefix = doc.currency ? `${doc.currency} ` : ''
      return prefix + formatMoney(total)
    }
    return ''
  })
  return sums
}

function statusLabel(status) {
  return t(`purchasePo.status.${status || 'pending'}`)
}

function statusType(status) {
  if (status === 'done') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'skipped_duplicate') return 'info'
  if (status === 'processing') return 'warning'
  return ''
}

function hasPending(list) {
  return (list || []).some((row) => row.status === 'pending' || row.status === 'processing')
}

function stopPoll() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

function startPollIfNeeded() {
  stopPoll()
  if (!hasPending(extracts.value)) return
  pollTimer = setInterval(() => {
    loadExtracts({ silent: true })
  }, 3000)
}

function lineFieldKey(doc, row, field) {
  return `doc:${doc.id}:line:${row.id || row.line_no}:${field}`
}

function docFieldKey(doc, field) {
  return `doc:${doc.id}:${field}`
}

function translatedLineText(doc, row, field) {
  if (!showTranslation.value) return ''
  return translations.value[lineFieldKey(doc, row, field)] || ''
}

function translatedDocText(doc, field) {
  if (!showTranslation.value) return ''
  return translations.value[docFieldKey(doc, field)] || ''
}

function translationFields() {
  const fields = {}
  for (const doc of visibleExtracts.value) {
    for (const field of DOC_TEXT_FIELDS) {
      const text = String(doc[field] || '').trim()
      if (text) fields[docFieldKey(doc, field)] = text
    }
    for (const row of doc.lines || []) {
      for (const field of LINE_TEXT_FIELDS) {
        const text = String(row[field] || '').trim()
        if (text) fields[lineFieldKey(doc, row, field)] = text
      }
    }
  }
  return fields
}

async function toggleTranslation() {
  if (showTranslation.value) {
    showTranslation.value = false
    return
  }
  const fields = translationFields()
  if (!Object.keys(fields).length) return
  if (Object.keys(translations.value).length) {
    showTranslation.value = true
    return
  }
  translating.value = true
  try {
    const res = await arrivalTranslationApi(locale.value, fields)
    translations.value = res.data?.fields || {}
    showTranslation.value = true
  } catch (e) {
    if (e?.code === 'GEMINI_NOT_CONFIGURED') {
      ElMessage.error(t('order.translationNotConfigured'))
    } else {
      ElMessage.error(t('order.translationFailed'))
    }
  } finally {
    translating.value = false
  }
}

function startSampleEdit() {
  sampleDraft.value = sampleImageHtml.value || ''
  sampleEditing.value = true
}

function cancelSampleEdit() {
  sampleEditing.value = false
  sampleDraft.value = ''
}

async function uploadSampleImage(file) {
  return orderRichMediaApi(props.orderId, file)
}

async function uploadSampleFile(file) {
  return orderRichFileApi(props.orderId, file)
}

async function loadSample({ silent = false } = {}) {
  if (!props.orderId) return
  try {
    const res = await purchaseSamplePriceGetApi(props.orderId)
    sampleImageHtml.value = res.data?.image_html || ''
    if (!silent) {
      sampleEditing.value = false
      sampleDraft.value = ''
    }
  } catch (e) {
    if (!silent) ElMessage.error(e?.message || t('purchasePo.loadFailed'))
  }
}

async function saveSample() {
  if (!props.orderId || sampleSaving.value) return
  sampleSaving.value = true
  try {
    const html = sampleEditorRef.value?.getHtml?.() ?? sampleDraft.value
    const res = await purchaseSamplePriceSaveApi(props.orderId, { image_html: html })
    sampleImageHtml.value = res.data?.image_html ?? html
    sampleEditing.value = false
    sampleDraft.value = ''
    ElMessage.success(t('purchasePo.sampleSaved'))
  } catch (e) {
    ElMessage.error(e?.message || t('purchasePo.sampleSaveFailed'))
  } finally {
    sampleSaving.value = false
  }
}

async function loadExtracts({ silent = false } = {}) {
  if (!props.orderId) return
  try {
    const res = await purchasePoExtractListApi(props.orderId)
    extracts.value = res.data || []
    if (!silent) {
      translations.value = {}
      showTranslation.value = false
    }
    startPollIfNeeded()
  } catch (e) {
    if (!silent) ElMessage.error(e?.message || t('purchasePo.loadFailed'))
  }
}

async function loadAll({ silent = false } = {}) {
  if (!props.orderId) return
  if (!silent) loading.value = true
  try {
    await Promise.all([loadSample({ silent: true }), loadExtracts({ silent: true })])
    if (!silent) {
      translations.value = {}
      showTranslation.value = false
      sampleEditing.value = false
      sampleDraft.value = ''
    }
  } catch (e) {
    if (!silent) ElMessage.error(e?.message || t('purchasePo.loadFailed'))
  } finally {
    if (!silent) loading.value = false
  }
}

async function removeFailedExtract(doc) {
  if (!doc?.id || doc.status !== 'failed' || deletingId.value) return
  try {
    await ElMessageBox.confirm(t('purchasePo.deleteConfirm'), {
      type: 'warning',
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  deletingId.value = doc.id
  try {
    await purchasePoExtractDeleteApi(props.orderId, doc.id)
    extracts.value = extracts.value.filter((row) => row.id !== doc.id)
    ElMessage.success(t('purchasePo.deleteSuccess'))
  } catch (e) {
    ElMessage.error(e?.message || t('purchasePo.deleteError'))
  } finally {
    deletingId.value = null
  }
}

async function backfill() {
  if (!props.orderId || backfilling.value) return
  backfilling.value = true
  try {
    const res = await purchasePoExtractBackfillApi(props.orderId)
    const data = res.data || {}
    const queued = Number(data.queued || 0)
    const skipped = Number(data.skipped || 0)
    const failedReset = Number(data.failed_reset || 0)
    if (queued > 0) {
      ElMessage.success(
        t('purchasePo.backfillQueued', {
          queued,
          skipped,
          failed_reset: failedReset,
        }),
      )
    } else {
      ElMessage.info(t('purchasePo.backfillNone'))
    }
    await loadExtracts({ silent: true })
  } catch (e) {
    ElMessage.error(e?.message || t('purchasePo.backfillFailed'))
  } finally {
    backfilling.value = false
  }
}

function reload() {
  return loadAll({ silent: true })
}

defineExpose({ reload })

let loadDelayTimer = null

function cancelLoadDelay() {
  if (loadDelayTimer == null) return
  window.clearTimeout(loadDelayTimer)
  loadDelayTimer = null
}

function scheduleLoadAll() {
  cancelLoadDelay()
  loadDelayTimer = window.setTimeout(() => {
    loadDelayTimer = null
    loadAll()
  }, 1500)
}

watch(
  () => props.orderId,
  () => {
    stopPoll()
    cancelLoadDelay()
    extracts.value = []
    sampleImageHtml.value = ''
    translations.value = {}
    showTranslation.value = false
    sampleEditing.value = false
    sampleDraft.value = ''
    if (!props.orderId) return
    scheduleLoadAll()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  cancelLoadDelay()
  stopPoll()
})
</script>

<style scoped>
.po-extract-panel {
  margin-bottom: 16px;
  padding: 12px 14px;
  border: 1px solid var(--erp-border);
  border-radius: 10px;
  background: #fafbfc;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.panel-actions,
.section-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.panel-head h3,
.section-head h4 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}
.section-head h4 {
  font-size: 14px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.hint {
  margin: 6px 0 10px;
  font-size: 12px;
}
.po-section {
  margin-top: 4px;
}
.cost-section {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--erp-border);
}
.rich-readonly {
  line-height: 1.6;
  color: var(--erp-ink);
  word-break: break-word;
}
.rich-readonly :deep(img) {
  max-width: 100%;
  height: auto;
  border-radius: 6px;
}
.po-doc {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--erp-border);
}
.po-doc:first-of-type {
  border-top: none;
  padding-top: 0;
}
.po-doc-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.po-doc-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.po-doc-side {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  flex-shrink: 0;
}
.po-doc-meta {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  font-size: 12px;
  max-width: 280px;
}
.doc-close {
  font-size: 20px;
  line-height: 1;
  padding: 0 4px;
  min-height: auto;
}
.po-table {
  width: 100%;
}
.error-line {
  margin: 0 0 8px;
  color: var(--el-color-danger);
  font-size: 12px;
}
.skip-hint {
  margin: 0;
  font-size: 12px;
}
.grand-total {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
  margin-top: 14px;
  padding-top: 10px;
  border-top: 1px solid var(--erp-border);
  font-size: 14px;
}
.grand-total-item {
  font-variant-numeric: tabular-nums;
}
.translated {
  margin-top: 2px;
  color: var(--el-color-primary);
  font-size: 12px;
  line-height: 1.35;
}
.muted {
  color: var(--el-text-color-secondary);
}
</style>
