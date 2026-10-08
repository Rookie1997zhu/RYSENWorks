<template>
  <div class="page">
    <div class="title-row">
      <h2 class="page-title">{{ t('arrival.title') }}</h2>
      <el-button v-if="canImport" type="primary" @click="pickFile">{{ t('arrival.import') }}</el-button>
    </div>
    <p v-if="latest" class="muted latest">
      {{ t('arrival.latest', { name: latest.actor_name || '—', sheet: latest.sheet_name, time: formatTime(latest.created_at) }) }}
    </p>

    <div class="panel">
      <div class="toolbar">
        <SearchCapsule
          v-model="listSearch"
          :placeholder="t('arrival.searchPlaceholder')"
          :button-label="t('common.search')"
          @search="onSearch"
        />
        <el-select v-model="status" style="width: 140px" @change="reload">
          <el-option :label="t('arrival.statusAll')" value="" />
          <el-option :label="t('arrival.statusOpen')" value="open" />
          <el-option :label="t('arrival.statusComplete')" value="complete" />
          <el-option :label="t('arrival.statusPartial')" value="partial" />
          <el-option :label="t('arrival.statusPending')" value="pending" />
        </el-select>
        <el-checkbox v-model="changedOnly" @change="reload">{{ t('arrival.changedOnly') }}</el-checkbox>
      </div>

      <div class="table-scroll">
        <el-table :data="rows" v-loading="loading" :row-class-name="rowClass" @sort-change="onSortChange">
          <el-table-column prop="customer_order_no" :label="t('arrival.customerOrderNo')" min-width="150" sortable="custom" />
          <el-table-column prop="po_no" :label="t('arrival.poNo')" width="110" sortable="custom" />
          <el-table-column prop="order_date" :label="t('arrival.orderDate')" width="120" sortable="custom" />
          <el-table-column prop="part_name" :label="t('arrival.partName')" min-width="140" sortable="custom" />
          <el-table-column prop="specification" :label="t('arrival.specification')" min-width="180" show-overflow-tooltip sortable="custom" />
          <el-table-column v-if="showPrices" prop="unit_price" :label="t('arrival.unitPrice')" width="100" sortable="custom" />
          <el-table-column v-if="showPrices" prop="total_price" :label="t('arrival.totalPrice')" width="110" sortable="custom" />
          <el-table-column prop="order_qty" :label="t('arrival.orderQty')" width="100" sortable="custom" />
          <el-table-column prop="delivered_qty" :label="t('arrival.deliveredQty')" width="100" sortable="custom" />
          <el-table-column prop="delay_qty" :label="t('arrival.delayQty')" width="100" sortable="custom" />
          <el-table-column prop="plan_date" :label="t('arrival.planDate')" width="130" sortable="custom" />
          <el-table-column prop="supplier" :label="t('arrival.supplier')" min-width="140" show-overflow-tooltip sortable="custom" />
          <el-table-column prop="status" :label="t('arrival.status')" width="110" sortable="custom">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <EmptyState v-if="!loading && !rows.length" :text="t('arrival.empty')" />
      <div v-if="pagination.total_pages > 1" class="pager">
        <el-pagination
          background
          layout="prev, pager, next"
          :current-page="page"
          :page-size="pageSize"
          :total="pagination.count"
          @current-change="onPage"
        />
      </div>
    </div>

    <input ref="fileRef" class="file-input" type="file" accept=".xlsx" @change="onFile" />

    <el-dialog v-model="previewVisible" :title="t('arrival.previewTitle')" width="520px">
      <p>{{ t('arrival.previewSheet', { sheet: preview.sheet_name, count: preview.row_count }) }}</p>
      <p>{{ t('arrival.previewCounts', preview) }}</p>
      <p v-if="preview.sheet_changed" class="sheet-warn">
        {{ t('arrival.sheetSwitch', { from: preview.previous_sheet_name || '—', to: preview.sheet_name }) }}
      </p>
      <p v-if="preview.problem_count" class="muted">{{ t('arrival.problemCount', { count: preview.problem_count }) }}</p>
      <template #footer>
        <el-button @click="previewVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="committing" @click="confirmImport">{{ t('arrival.confirmOverwrite') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  arrivalCommitApi,
  arrivalHistoryApi,
  arrivalListApi,
  arrivalPreviewApi,
  arrivalReadApi,
  arrivalUnreadApi,
} from '@/api'
import { refreshArrivalUnread } from '@/composables/useArrivalUnread'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/formatDateTime'
import SearchCapsule from '@/components/SearchCapsule.vue'
import EmptyState from '@/components/EmptyState.vue'
import { toOrderingParam } from '@/composables/useListQuerySync'

const ARRIVAL_SORT_FIELDS = new Set([
  'customer_order_no',
  'po_no',
  'order_date',
  'part_name',
  'specification',
  'unit_price',
  'total_price',
  'order_qty',
  'delivered_qty',
  'delay_qty',
  'plan_date',
  'supplier',
  'status',
])

const { t, locale } = useI18n()
const auth = useAuthStore()
const canImport = computed(() => auth.can('arrival.import'))
const showPrices = computed(() => canImport.value)

const rows = ref([])
const loading = ref(false)
const listSearch = ref('')
const status = ref('')
const changedOnly = ref(false)
const page = ref(1)
const pageSize = 50
const pagination = ref({ count: 0, total_pages: 1 })
const latest = ref(null)
const fileRef = ref(null)
const previewVisible = ref(false)
const preview = ref({})
const committing = ref(false)
const highlightAfter = ref(0)
const sortProp = ref('')
const sortOrder = ref('')
let marked = false

function formatTime(value) {
  return formatDateTime(value, locale.value)
}

function statusLabel(value) {
  if (value === 'complete') return t('arrival.statusComplete')
  if (value === 'partial') return t('arrival.statusPartial')
  return t('arrival.statusPending')
}

function statusType(value) {
  if (value === 'complete') return 'success'
  if (value === 'partial') return 'warning'
  return 'info'
}

function rowClass({ row }) {
  return row.is_changed ? 'arrival-changed' : ''
}

async function load() {
  loading.value = true
  try {
    const params = {
      search: listSearch.value.trim(),
      status: status.value,
      changed: changedOnly.value ? '1' : '',
      changed_after: highlightAfter.value,
      page: page.value,
      page_size: pageSize,
    }
    const ordering = toOrderingParam(sortProp.value, sortOrder.value, ARRIVAL_SORT_FIELDS)
    if (ordering) params.ordering = ordering
    const res = await arrivalListApi(params)
    rows.value = res.data.items || []
    pagination.value = res.data.pagination || { count: 0, total_pages: 1 }
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    loading.value = false
  }
}

async function loadLatest() {
  try {
    const res = await arrivalHistoryApi()
    latest.value = (res.data || [])[0] || null
  } catch {
    latest.value = null
  }
}

function reload() {
  page.value = 1
  load()
}

function onSearch() {
  reload()
}

function onSortChange({ prop, order }) {
  sortProp.value = prop || ''
  sortOrder.value = order || ''
  reload()
}

function onPage(next) {
  page.value = next
  load()
}

function pickFile() {
  fileRef.value?.click()
}

async function onFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  try {
    const res = await arrivalPreviewApi(file)
    preview.value = res.data
    previewVisible.value = true
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

async function confirmImport() {
  try {
    await ElMessageBox.confirm(t('arrival.overwriteConfirm'), t('arrival.confirmOverwrite'))
  } catch {
    return
  }
  committing.value = true
  try {
    await arrivalCommitApi(preview.value.preview_token)
    previewVisible.value = false
    ElMessage.success(t('arrival.imported'))
    highlightAfter.value = 0
    marked = false
    await refreshArrivalUnread()
    const unread = await arrivalUnreadApi()
    highlightAfter.value = unread.data?.seen_import_id || 0
    await load()
    await loadLatest()
    await arrivalReadApi()
    marked = true
    await refreshArrivalUnread()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(e?.message || t('common.error'))
  } finally {
    committing.value = false
  }
}

onMounted(async () => {
  try {
    const unread = await arrivalUnreadApi()
    highlightAfter.value = unread.data?.seen_import_id || 0
  } catch {
    highlightAfter.value = 0
  }
  await Promise.all([load(), loadLatest()])
  if (!marked) {
    try {
      await arrivalReadApi()
      marked = true
    } catch {
      /* 已读失败不影响查看 */
    }
    await refreshArrivalUnread()
  }
})
</script>

<style scoped>
.title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.latest {
  margin: -8px 0 12px;
  font-size: 13px;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.file-input {
  display: none;
}
.sheet-warn {
  color: var(--el-color-warning);
}
:deep(.arrival-changed) {
  background: var(--erp-accent-soft);
}
</style>
