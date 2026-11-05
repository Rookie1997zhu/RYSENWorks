<template>
  <div class="page">
    <h2 class="page-title">{{ t('console.archiveQuotes.title') }}</h2>
    <p class="muted">{{ t('console.archiveQuotes.hint') }}</p>

    <div class="toolbar">
      <el-radio-group v-model="viewMode" size="default" @change="onViewModeChange">
        <el-radio-button value="flat">{{ t('console.archiveQuotes.viewFlat') }}</el-radio-button>
        <el-radio-button value="by_order">{{ t('console.archiveQuotes.viewByOrder') }}</el-radio-button>
      </el-radio-group>
      <el-input
        v-model="filters.q"
        clearable
        :placeholder="t('console.archiveQuotes.search')"
        style="width: 200px"
        @keyup.enter="load"
      />
      <el-select v-model="filters.review_status" clearable :placeholder="t('console.archiveQuotes.reviewStatus')" style="width: 130px" @change="load">
        <el-option label="pending" value="pending" />
        <el-option label="approved" value="approved" />
        <el-option label="rejected" value="rejected" />
      </el-select>
      <el-select v-model="filters.extract_confidence" clearable :placeholder="t('console.archiveQuotes.confidence')" style="width: 120px" @change="load">
        <el-option label="high" value="high" />
        <el-option label="medium" value="medium" />
        <el-option label="low" value="low" />
      </el-select>
      <el-select v-model="filters.currency" clearable :placeholder="t('console.archiveQuotes.currency')" style="width: 110px" @change="load">
        <el-option label="KRW" value="KRW" />
        <el-option label="CNY" value="CNY" />
        <el-option label="UNKNOWN" value="UNKNOWN" />
      </el-select>
      <el-select v-model="filters.line_type" clearable :placeholder="t('console.archiveQuotes.lineType')" style="width: 140px" @change="load">
        <el-option :label="t('console.archiveQuotes.lineTypeProduct')" value="product" />
        <el-option :label="t('console.archiveQuotes.lineTypeProduction')" value="production" />
        <el-option :label="t('console.archiveQuotes.lineTypeMold')" value="mold" />
        <el-option :label="t('console.archiveQuotes.lineTypeSample')" value="sample" />
        <el-option :label="t('console.archiveQuotes.lineTypeJig')" value="jig" />
        <el-option :label="t('console.archiveQuotes.lineTypeRework')" value="rework" />
        <el-option :label="t('console.archiveQuotes.lineTypeOtherFee')" value="other_fee" />
      </el-select>
      <el-select v-model="filters.quality" clearable :placeholder="t('console.archiveQuotes.quality')" style="width: 140px" @change="load">
        <el-option :label="t('console.archiveQuotes.qualityOk')" value="ok" />
        <el-option :label="t('console.archiveQuotes.qualityJunk')" value="junk" />
      </el-select>
      <el-button type="primary" @click="load">{{ t('console.archiveQuotes.search') }}</el-button>
      <el-button type="success" :disabled="!selectedIds.length" :loading="bulkLoading" @click="bulkApprove">
        {{ t('console.archiveQuotes.bulkApprove') }}
      </el-button>
      <el-button type="danger" :disabled="!selectedIds.length" :loading="bulkLoading" @click="bulkReject">
        {{ t('console.archiveQuotes.bulkReject') }}
      </el-button>
      <span v-if="selectedIds.length" class="muted sel">{{ t('console.archiveQuotes.selected', { n: selectedIds.length }) }}</span>
      <span v-if="viewMode === 'by_order'" class="muted sel">{{ t('console.archiveQuotes.viewByOrderHint') }}</span>
    </div>

    <template v-if="viewMode === 'flat'">
      <el-table
        v-loading="loading"
        :data="items"
        stripe
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="42" />
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="order_code" :label="t('console.archive.orderCode')" min-width="150" show-overflow-tooltip />
        <el-table-column :label="t('console.archiveQuotes.image')" width="72">
          <template #default="{ row }">
            <el-image
              v-if="row.image_url"
              :src="row.image_url"
              :preview-src-list="[row.image_url]"
              fit="cover"
              class="quote-thumb"
              preview-teleported
            />
            <span v-else class="muted thumb-empty">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="product_name" :label="t('console.archive.productName')" min-width="140" show-overflow-tooltip />
        <el-table-column :label="t('console.archiveQuotes.lineType')" width="100">
          <template #default="{ row }">
            <span>{{ lineTypeLabel(row.line_type) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="fee_label" :label="t('console.archiveQuotes.feeLabel')" min-width="100" show-overflow-tooltip />
        <el-table-column prop="spec_summary" :label="t('console.archive.spec')" min-width="120" show-overflow-tooltip />
        <el-table-column prop="qty" :label="t('console.archive.qty')" width="80" />
        <el-table-column prop="currency" :label="t('console.archive.currency')" width="80" />
        <el-table-column prop="unit_price" :label="t('console.archive.unitPrice')" width="100" />
        <el-table-column prop="line_amount" :label="t('console.archiveQuotes.lineAmount')" width="110" />
        <el-table-column prop="extract_confidence" :label="t('console.archiveQuotes.confidence')" width="90" />
        <el-table-column prop="review_status" :label="t('console.archiveQuotes.reviewStatus')" width="100" />
        <el-table-column :label="t('common.actions')" width="200" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" @click="openEdit(row)">{{ t('console.archiveQuotes.edit') }}</el-button>
            <el-button text type="success" :disabled="row.review_status === 'approved'" @click="approveOne(row)">
              {{ t('console.archive.approve') }}
            </el-button>
            <el-button text type="danger" :disabled="row.review_status === 'rejected'" @click="rejectOne(row)">
              {{ t('console.archive.reject') }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <p v-if="!loading && items.length === 0" class="muted empty">{{ t('console.archiveQuotes.empty') }}</p>
    </template>

    <div v-else v-loading="loading" class="order-groups">
      <div v-for="group in orderGroups" :key="group.historical_order_id" class="order-group">
        <div class="order-group-head">
          <div class="order-group-title">
            <strong>{{ group.order_code || '—' }}</strong>
            <span v-if="group.order_product_name" class="muted order-product">{{ group.order_product_name }}</span>
            <span class="muted">{{ t('console.archiveQuotes.quoteCount', { n: group.quote_count }) }}</span>
          </div>
          <div class="order-group-totals">
            <span class="muted">{{ t('console.archiveQuotes.orderTotal') }}</span>
            <span
              v-for="tot in group.totals || []"
              :key="tot.currency"
              class="total-chip"
            >
              {{ tot.currency }} {{ tot.amount }}
            </span>
            <span v-if="!(group.totals || []).length" class="muted">—</span>
          </div>
        </div>
        <el-table
          :data="group.quotes || []"
          stripe
          @selection-change="(rows) => onGroupSelectionChange(group.historical_order_id, rows)"
        >
          <el-table-column type="selection" width="42" />
          <el-table-column prop="id" label="ID" width="70" />
          <el-table-column :label="t('console.archiveQuotes.image')" width="72">
            <template #default="{ row }">
              <el-image
                v-if="row.image_url"
                :src="row.image_url"
                :preview-src-list="[row.image_url]"
                fit="cover"
                class="quote-thumb"
                preview-teleported
              />
              <span v-else class="muted thumb-empty">—</span>
            </template>
          </el-table-column>
          <el-table-column prop="product_name" :label="t('console.archive.productName')" min-width="140" show-overflow-tooltip />
          <el-table-column :label="t('console.archiveQuotes.lineType')" width="100">
            <template #default="{ row }">
              <span>{{ lineTypeLabel(row.line_type) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="fee_label" :label="t('console.archiveQuotes.feeLabel')" min-width="100" show-overflow-tooltip />
          <el-table-column prop="spec_summary" :label="t('console.archive.spec')" min-width="120" show-overflow-tooltip />
          <el-table-column prop="qty" :label="t('console.archive.qty')" width="80" />
          <el-table-column prop="currency" :label="t('console.archive.currency')" width="80" />
          <el-table-column prop="unit_price" :label="t('console.archive.unitPrice')" width="100" />
          <el-table-column prop="line_amount" :label="t('console.archiveQuotes.lineAmount')" width="110" />
          <el-table-column prop="extract_confidence" :label="t('console.archiveQuotes.confidence')" width="90" />
          <el-table-column prop="review_status" :label="t('console.archiveQuotes.reviewStatus')" width="100" />
          <el-table-column :label="t('common.actions')" width="200" fixed="right">
            <template #default="{ row }">
              <el-button text type="primary" @click="openEdit(row)">{{ t('console.archiveQuotes.edit') }}</el-button>
              <el-button text type="success" :disabled="row.review_status === 'approved'" @click="approveOne(row)">
                {{ t('console.archive.approve') }}
              </el-button>
              <el-button text type="danger" :disabled="row.review_status === 'rejected'" @click="rejectOne(row)">
                {{ t('console.archive.reject') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <p v-if="!loading && orderGroups.length === 0" class="muted empty">{{ t('console.archiveQuotes.emptyOrders') }}</p>
    </div>

    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        layout="total, prev, pager, next"
        :total="total"
        @current-change="load"
        @size-change="load"
      />
    </div>

    <el-dialog v-model="editOpen" :title="t('console.archive.editQuote')" width="520px">
      <el-form label-width="110px">
        <el-form-item :label="t('console.archive.productName')">
          <el-input v-model="editForm.product_name" />
        </el-form-item>
        <el-form-item :label="t('console.archiveQuotes.lineType')">
          <el-select v-model="editForm.line_type" clearable style="width: 100%">
            <el-option :label="t('console.archiveQuotes.lineTypeProduct')" value="product" />
            <el-option :label="t('console.archiveQuotes.lineTypeProduction')" value="production" />
            <el-option :label="t('console.archiveQuotes.lineTypeMold')" value="mold" />
            <el-option :label="t('console.archiveQuotes.lineTypeSample')" value="sample" />
            <el-option :label="t('console.archiveQuotes.lineTypeJig')" value="jig" />
            <el-option :label="t('console.archiveQuotes.lineTypeRework')" value="rework" />
            <el-option :label="t('console.archiveQuotes.lineTypeOtherFee')" value="other_fee" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('console.archiveQuotes.feeLabel')">
          <el-input v-model="editForm.fee_label" />
        </el-form-item>
        <el-form-item :label="t('console.archive.spec')">
          <el-input v-model="editForm.spec_summary" />
        </el-form-item>
        <el-form-item :label="t('console.archive.qty')">
          <el-input v-model="editForm.qty" />
        </el-form-item>
        <el-form-item :label="t('console.archive.currency')">
          <el-select v-model="editForm.currency" style="width: 100%">
            <el-option label="KRW" value="KRW" />
            <el-option label="CNY" value="CNY" />
            <el-option label="UNKNOWN" value="UNKNOWN" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('console.archive.unitPrice')">
          <el-input v-model="editForm.unit_price" />
        </el-form-item>
        <el-form-item :label="t('console.archive.quoteDate')">
          <el-input v-model="editForm.quote_date" placeholder="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item :label="t('console.archiveQuotes.extractConfidence')">
          <el-select v-model="editForm.extract_confidence" style="width: 100%">
            <el-option label="high" value="high" />
            <el-option label="medium" value="medium" />
            <el-option label="low" value="low" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('console.archiveQuotes.notes')">
          <el-input v-model="editForm.review_notes" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editOpen = false">{{ t('console.archiveQuotes.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="saveQuote">{{ t('console.archive.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  archiveHistoricalQuoteApproveApi,
  archiveHistoricalQuoteBulkApproveApi,
  archiveHistoricalQuoteBulkRejectApi,
  archiveHistoricalQuoteListApi,
  archiveHistoricalQuoteRejectApi,
  archiveHistoricalQuoteUpdateApi,
} from '@/api'

const { t } = useI18n()
const loading = ref(false)
const bulkLoading = ref(false)
const saving = ref(false)
const viewMode = ref('flat')
const items = ref([])
const orderGroups = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const selectedByGroup = ref({})
const selected = ref([])
const selectedIds = computed(() => {
  if (viewMode.value === 'by_order') {
    const ids = []
    for (const rows of Object.values(selectedByGroup.value)) {
      for (const row of rows || []) ids.push(row.id)
    }
    return ids
  }
  return selected.value.map((row) => row.id)
})
const filters = reactive({
  q: '',
  review_status: '',
  extract_confidence: '',
  currency: '',
  line_type: '',
  quality: 'junk',
})
const editOpen = ref(false)
const editForm = reactive({
  id: null,
  product_name: '',
  fee_label: '',
  line_type: '',
  spec_summary: '',
  qty: '',
  currency: 'KRW',
  unit_price: '',
  quote_date: '',
  extract_confidence: 'medium',
  review_notes: '',
})

function lineTypeLabel(value) {
  const key = {
    product: 'lineTypeProduct',
    production: 'lineTypeProduction',
    mold: 'lineTypeMold',
    sample: 'lineTypeSample',
    jig: 'lineTypeJig',
    rework: 'lineTypeRework',
    other_fee: 'lineTypeOtherFee',
  }[value]
  return key ? t(`console.archiveQuotes.${key}`) : (value || '—')
}

function onSelectionChange(rows) {
  selected.value = rows
}

function onGroupSelectionChange(orderId, rows) {
  selectedByGroup.value = {
    ...selectedByGroup.value,
    [orderId]: rows,
  }
}

function onViewModeChange() {
  page.value = 1
  selected.value = []
  selectedByGroup.value = {}
  load()
}

async function load() {
  loading.value = true
  try {
    const res = await archiveHistoricalQuoteListApi({
      page: page.value,
      page_size: pageSize.value,
      view: viewMode.value === 'by_order' ? 'by_order' : undefined,
      q: filters.q || undefined,
      review_status: filters.review_status || undefined,
      extract_confidence: filters.extract_confidence || undefined,
      currency: filters.currency || undefined,
      line_type: filters.line_type || undefined,
      quality: filters.quality || undefined,
    })
    const payload = res.data || {}
    total.value = payload.pagination?.count || 0
    if (viewMode.value === 'by_order') {
      orderGroups.value = payload.items || []
      items.value = []
      selectedByGroup.value = {}
    } else {
      items.value = payload.items || []
      orderGroups.value = []
      selected.value = []
    }
  } catch (err) {
    ElMessage.error(err?.message || 'error')
  } finally {
    loading.value = false
  }
}

function openEdit(row) {
  editForm.id = row.id
  editForm.product_name = row.product_name || ''
  editForm.fee_label = row.fee_label || ''
  editForm.line_type = row.line_type || ''
  editForm.spec_summary = row.spec_summary || ''
  editForm.qty = row.qty == null ? '' : String(row.qty)
  editForm.currency = row.currency || 'UNKNOWN'
  editForm.unit_price = row.unit_price == null ? '' : String(row.unit_price)
  editForm.quote_date = row.quote_date || ''
  editForm.extract_confidence = row.extract_confidence || 'low'
  editForm.review_notes = row.review_notes || ''
  editOpen.value = true
}

async function saveQuote() {
  if (!editForm.id) return
  saving.value = true
  try {
    await archiveHistoricalQuoteUpdateApi(editForm.id, {
      product_name: editForm.product_name,
      fee_label: editForm.fee_label || '',
      line_type: editForm.line_type || '',
      spec_summary: editForm.spec_summary,
      qty: editForm.qty || null,
      currency: editForm.currency,
      unit_price: editForm.unit_price || null,
      quote_date: editForm.quote_date || null,
      extract_confidence: editForm.extract_confidence,
      review_notes: editForm.review_notes || '',
    })
    ElMessage.success(t('console.archiveQuotes.saved'))
    editOpen.value = false
    await load()
  } catch (err) {
    ElMessage.error(err?.message || 'error')
  } finally {
    saving.value = false
  }
}

async function approveOne(row) {
  try {
    await archiveHistoricalQuoteApproveApi(row.id)
    ElMessage.success(t('console.archiveQuotes.approved'))
    await load()
  } catch (err) {
    ElMessage.error(err?.message || 'error')
  }
}

async function rejectOne(row) {
  try {
    await archiveHistoricalQuoteRejectApi(row.id)
    ElMessage.success(t('console.archiveQuotes.rejected'))
    await load()
  } catch (err) {
    ElMessage.error(err?.message || 'error')
  }
}

async function bulkApprove() {
  if (!selectedIds.value.length) return
  bulkLoading.value = true
  try {
    await archiveHistoricalQuoteBulkApproveApi({ ids: selectedIds.value.slice(0, 200) })
    ElMessage.success(t('console.archiveQuotes.approved'))
    await load()
  } catch (err) {
    ElMessage.error(err?.message || 'error')
  } finally {
    bulkLoading.value = false
  }
}

async function bulkReject() {
  if (!selectedIds.value.length) return
  bulkLoading.value = true
  try {
    await archiveHistoricalQuoteBulkRejectApi({ ids: selectedIds.value.slice(0, 200) })
    ElMessage.success(t('console.archiveQuotes.rejected'))
    await load()
  } catch (err) {
    ElMessage.error(err?.message || 'error')
  } finally {
    bulkLoading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.page {
  padding: 16px 20px 32px;
}
.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}
.muted {
  color: var(--erp-muted);
  margin: 8px 0 16px;
  max-width: 900px;
  line-height: 1.5;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
}
.sel {
  margin: 0;
}
.empty {
  margin-top: 16px;
}
.pager {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}
.quote-thumb {
  width: 40px;
  height: 40px;
  border-radius: 4px;
}
.thumb-empty {
  margin: 0;
}
.order-groups {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 80px;
}
.order-group {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  overflow: hidden;
  background: var(--el-bg-color);
}
.order-group-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 16px;
  align-items: baseline;
  padding: 10px 14px;
  background: var(--el-fill-color-light);
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.order-group-title {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  align-items: baseline;
}
.order-group-title .muted,
.order-group-totals .muted,
.order-product {
  margin: 0;
}
.order-group-totals {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.total-chip {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}
</style>
