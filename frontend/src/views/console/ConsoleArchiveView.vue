<template>
  <div class="page">
    <div class="title-row">
      <h2 class="page-title">{{ t('console.archive.title') }}</h2>
      <el-button :loading="bulkLoading" @click="bulkExtractBatch1">{{ t('console.archive.bulkExtractBatch1') }}</el-button>
    </div>
    <p class="muted hint">{{ t('console.archive.hint') }}</p>

    <div class="panel">
      <div class="toolbar">
        <el-input
          v-model="filters.q"
          clearable
          :placeholder="t('console.archive.searchPlaceholder')"
          style="width: 240px"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-input
          v-model="filters.customer_folder"
          clearable
          :placeholder="t('console.archive.customerFolder')"
          style="width: 180px"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-input
          v-model="filters.year"
          clearable
          :placeholder="t('console.archive.year')"
          style="width: 100px"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-select v-model="filters.category" clearable :placeholder="t('console.archive.category')" style="width: 150px" @change="reload">
          <el-option v-for="item in categoryOptions" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="filters.confidence" clearable :placeholder="t('console.archive.confidence')" style="width: 120px" @change="reload">
          <el-option label="high" value="high" />
          <el-option label="low" value="low" />
        </el-select>
        <el-select v-model="filters.batch_id" clearable :placeholder="t('console.archive.batch')" style="width: 120px" @change="reload">
          <el-option v-for="item in batchOptions" :key="item" :label="item" :value="item" />
        </el-select>
        <el-button type="primary" @click="reload">{{ t('common.search') }}</el-button>
      </div>

      <div class="table-scroll">
        <el-table :data="items" v-loading="loading" empty-text=" ">
          <el-table-column prop="customer_folder" :label="t('console.archive.customerFolder')" min-width="160" show-overflow-tooltip />
          <el-table-column prop="year" :label="t('console.archive.year')" width="80" />
          <el-table-column prop="order_code" :label="t('console.archive.orderCode')" min-width="160" show-overflow-tooltip />
          <el-table-column prop="category" :label="t('console.archive.category')" width="120" />
          <el-table-column prop="confidence" :label="t('console.archive.confidence')" width="90" />
          <el-table-column prop="batch_id" :label="t('console.archive.batch')" width="90" />
          <el-table-column prop="parse_status" :label="t('console.archive.parseStatus')" width="120" />
          <el-table-column prop="file_count" :label="t('console.archive.fileCount')" width="90" />
          <el-table-column prop="quote_count" :label="t('console.archive.quoteCount')" width="90" />
          <el-table-column :label="t('common.actions')" width="200" fixed="right">
            <template #default="{ row }">
              <el-button text type="primary" @click="openDetail(row)">{{ t('console.archive.openDetail') }}</el-button>
              <el-button
                text
                type="primary"
                :disabled="!row.primary_quote_file_id"
                :loading="previewingId === row.primary_quote_file_id"
                @click="previewFile(row.primary_quote_file_id)"
              >
                {{ t('console.archive.preview') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        <p v-if="!loading && items.length === 0" class="muted empty">{{ t('console.archive.empty') }}</p>
      </div>

      <div class="pager">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :total="total"
          :page-size="pageSize"
          :current-page="page"
          @current-change="onPageChange"
        />
      </div>
    </div>

    <el-drawer v-model="detailOpen" size="720px" :title="t('console.archive.detailTitle')">
      <template v-if="detail">
        <p class="muted">
          {{ detail.customer_folder }} / {{ detail.year || '—' }} / {{ detail.order_code }}
          · {{ detail.parse_status || '—' }}
          · {{ detail.customer_matched ? t('console.archive.matched') : t('console.archive.unmatched') }}
        </p>
        <p v-if="detail.notes" class="notes">{{ detail.notes }}</p>

        <div class="sub-row">
          <h3 class="sub">{{ t('console.archive.files') }}</h3>
        </div>
        <el-table :data="detail.files || []" size="small">
          <el-table-column :label="t('console.archive.role')" width="110">
            <template #default="{ row }">{{ roleLabel(row.role) }}</template>
          </el-table-column>
          <el-table-column prop="parse_status" :label="t('console.archive.parseStatus')" width="110" />
          <el-table-column prop="upload_status" :label="t('console.archive.uploadStatus')" width="100" />
          <el-table-column prop="original_path" :label="t('console.archive.path')" min-width="180" show-overflow-tooltip />
          <el-table-column width="160" fixed="right">
            <template #default="{ row }">
              <el-button text type="primary" :disabled="row.upload_status !== 'uploaded'" @click="previewFile(row.id)">
                {{ t('console.archive.preview') }}
              </el-button>
              <el-button
                v-if="row.role === 'primary_quote'"
                text
                type="primary"
                :loading="extractingId === row.id"
                @click="extractFile(row.id)"
              >
                {{ t('console.archive.reparse') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <div class="sub-row">
          <h3 class="sub">{{ t('console.archive.quotes') }}</h3>
        </div>
        <el-table :data="detail.quotes || []" size="small">
          <el-table-column prop="product_name" :label="t('console.archive.productName')" min-width="120" show-overflow-tooltip />
          <el-table-column prop="spec_summary" :label="t('console.archive.spec')" min-width="120" show-overflow-tooltip />
          <el-table-column prop="qty" :label="t('console.archive.qty')" width="80" />
          <el-table-column prop="currency" :label="t('console.archive.currency')" width="80" />
          <el-table-column prop="unit_price" :label="t('console.archive.unitPrice')" width="90" />
          <el-table-column prop="quote_date" :label="t('console.archive.quoteDate')" width="110" />
          <el-table-column prop="extract_confidence" :label="t('console.archive.extractConfidence')" width="100" />
          <el-table-column prop="review_status" :label="t('console.archive.reviewStatus')" width="100" />
          <el-table-column width="200" fixed="right">
            <template #default="{ row }">
              <el-button text type="primary" @click="openEdit(row)">{{ t('console.archive.editQuote') }}</el-button>
              <el-button text type="success" :disabled="row.review_status === 'approved'" @click="approveQuote(row)">
                {{ t('console.archive.approve') }}
              </el-button>
              <el-button text type="danger" :disabled="row.review_status === 'rejected'" @click="rejectQuote(row)">
                {{ t('console.archive.reject') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </template>
    </el-drawer>

    <el-dialog v-model="editOpen" :title="t('console.archive.editQuote')" width="520px">
      <el-form label-width="90px">
        <el-form-item :label="t('console.archive.productName')">
          <el-input v-model="editForm.product_name" />
        </el-form-item>
        <el-form-item :label="t('console.archive.spec')">
          <el-input v-model="editForm.spec_summary" />
        </el-form-item>
        <el-form-item :label="t('console.archive.qty')">
          <el-input v-model="editForm.qty" />
        </el-form-item>
        <el-form-item :label="t('console.archive.currency')">
          <el-select v-model="editForm.currency" style="width: 100%">
            <el-option label="CNY" value="CNY" />
            <el-option label="KRW" value="KRW" />
            <el-option label="UNKNOWN" value="UNKNOWN" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('console.archive.unitPrice')">
          <el-input v-model="editForm.unit_price" />
        </el-form-item>
        <el-form-item :label="t('console.archive.quoteDate')">
          <el-input v-model="editForm.quote_date" placeholder="YYYY-MM-DD" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editOpen = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="saveQuote">{{ t('console.archive.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  archiveFileExtractApi,
  archiveFilePreviewApi,
  archiveHistoricalOrderDetailApi,
  archiveHistoricalOrderExtractApi,
  archiveHistoricalOrderListApi,
  archiveHistoricalQuoteApproveApi,
  archiveHistoricalQuoteRejectApi,
  archiveHistoricalQuoteUpdateApi,
} from '@/api'

const { t } = useI18n()

const categoryOptions = ['normal_bom', 'pvc_outsource', 'pcb', 'sample', 'mold', 'unknown']
const batchOptions = ['batch1', 'batch2', 'batch3', 'batch4']

const filters = reactive({
  q: '',
  customer_folder: '',
  year: '',
  category: '',
  confidence: '',
  batch_id: '',
})

const loading = ref(false)
const bulkLoading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const previewingId = ref(null)
const extractingId = ref(null)
const detailOpen = ref(false)
const detail = ref(null)
const editOpen = ref(false)
const saving = ref(false)
const editForm = reactive({
  id: null,
  product_name: '',
  spec_summary: '',
  qty: '',
  currency: 'UNKNOWN',
  unit_price: '',
  quote_date: '',
})

function buildParams() {
  return {
    page: page.value,
    page_size: pageSize,
    q: filters.q.trim() || undefined,
    customer_folder: filters.customer_folder.trim() || undefined,
    year: filters.year.trim() || undefined,
    category: filters.category || undefined,
    confidence: filters.confidence || undefined,
    batch_id: filters.batch_id || undefined,
  }
}

async function load() {
  loading.value = true
  try {
    const res = await archiveHistoricalOrderListApi(buildParams())
    items.value = res.data.items || []
    total.value = res.data.pagination?.count || 0
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function onPageChange(next) {
  page.value = next
  load()
}

async function refreshDetail() {
  if (!detail.value?.id) return
  const res = await archiveHistoricalOrderDetailApi(detail.value.id)
  detail.value = res.data
}

async function openDetail(row) {
  detailOpen.value = true
  detail.value = null
  const res = await archiveHistoricalOrderDetailApi(row.id)
  detail.value = res.data
}

async function previewFile(fileId) {
  if (!fileId) return
  previewingId.value = fileId
  try {
    const res = await archiveFilePreviewApi(fileId)
    const url = res.data?.url
    if (!url) {
      ElMessage.error(t('console.archive.previewFailed'))
      return
    }
    window.open(url, '_blank', 'noopener')
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || t('console.archive.previewFailed'))
  } finally {
    previewingId.value = null
  }
}

async function extractFile(fileId) {
  extractingId.value = fileId
  try {
    await archiveFileExtractApi(fileId)
    ElMessage.success(t('console.archive.extractQueued'))
    await refreshDetail()
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || t('console.archive.extractFailed'))
  } finally {
    extractingId.value = null
  }
}

async function bulkExtractBatch1() {
  bulkLoading.value = true
  try {
    const res = await archiveHistoricalOrderExtractApi({
      batch_id: 'batch1',
      confidence: 'high',
      limit: 50,
    })
    ElMessage.success(t('console.archive.bulkExtractDone', { count: res.data?.enqueued || 0 }))
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || t('console.archive.extractFailed'))
  } finally {
    bulkLoading.value = false
  }
}

function openEdit(row) {
  editForm.id = row.id
  editForm.product_name = row.product_name || ''
  editForm.spec_summary = row.spec_summary || ''
  editForm.qty = row.qty == null ? '' : String(row.qty)
  editForm.currency = row.currency || 'UNKNOWN'
  editForm.unit_price = row.unit_price == null ? '' : String(row.unit_price)
  editForm.quote_date = row.quote_date || ''
  editOpen.value = true
}

async function saveQuote() {
  if (!editForm.id) return
  saving.value = true
  try {
    await archiveHistoricalQuoteUpdateApi(editForm.id, {
      product_name: editForm.product_name,
      spec_summary: editForm.spec_summary,
      qty: editForm.qty || null,
      currency: editForm.currency,
      unit_price: editForm.unit_price || null,
      quote_date: editForm.quote_date || null,
    })
    editOpen.value = false
    await refreshDetail()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || t('console.archive.extractFailed'))
  } finally {
    saving.value = false
  }
}

async function approveQuote(row) {
  await archiveHistoricalQuoteApproveApi(row.id)
  await refreshDetail()
}

async function rejectQuote(row) {
  await archiveHistoricalQuoteRejectApi(row.id)
  await refreshDetail()
}

function roleLabel(role) {
  const key = `console.archive.role_${role}`
  const label = t(key)
  return label === key ? role : label
}

onMounted(load)
</script>

<style scoped>
.page {
  padding: 16px 20px 32px;
}
.title-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}
.hint {
  margin: 8px 0 16px;
}
.muted {
  color: var(--el-text-color-secondary);
}
.panel {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 12px;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
  align-items: center;
}
.table-scroll {
  overflow-x: auto;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.empty {
  padding: 16px 4px;
}
.sub-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 16px;
}
.sub {
  margin: 0 0 8px;
  font-size: 15px;
}
.notes {
  white-space: pre-wrap;
  margin: 8px 0 0;
}
</style>
