<template>
  <div class="page">
    <div class="title-row">
      <div class="title-text">
        <h1>{{ t('arrival.title') }}</h1>
        <p class="muted">
          <template v-if="latest">
            {{ t('arrival.latest', { name: latest.actor_name || '—', sheet: latest.sheet_name, time: formatTime(latest.created_at) }) }}
          </template>
          <template v-else>{{ t('pageSub.arrivals') }}</template>
        </p>
      </div>
      <el-button v-if="canImport" type="primary" @click="pickFile">{{ t('arrival.import') }}</el-button>
    </div>

    <div class="stat-grid">
      <div v-for="card in statCards" :key="card.key" class="stat-card">
        <span class="muted">{{ card.label }}</span>
        <b>{{ card.value }}</b>
        <small class="muted">{{ card.hint }}</small>
      </div>
    </div>

    <el-alert v-if="freshCount > 0" type="info" show-icon :closable="false" class="fresh-banner">
      <template #title>
        <span>{{ t('arrival.freshBanner', { count: freshCount }) }}</span>
        <el-button link type="primary" @click="refreshFresh">{{ t('arrival.freshRefresh') }}</el-button>
      </template>
    </el-alert>

    <div class="panel arrival-panel">
      <div class="tab-bar">
        <el-radio-group v-model="bucket" class="pill-tabs" @change="reload">
          <el-radio-button value="open">{{ t('arrival.bucketOpen') }}</el-radio-button>
          <el-radio-button value="complete">{{ t('arrival.bucketComplete') }}</el-radio-button>
          <el-radio-button value="unlinked">{{ t('arrival.bucketUnlinked') }}</el-radio-button>
        </el-radio-group>
        <el-radio-group v-model="viewMode" class="pill-tabs" @change="onViewChange">
          <el-radio-button value="lines">{{ t('arrival.viewLines') }}</el-radio-button>
          <el-radio-button value="orders">{{ t('arrival.viewOrders') }}</el-radio-button>
        </el-radio-group>
      </div>
      <div class="toolbar">
        <SearchCapsule
          v-model="listSearch"
          :placeholder="t('arrival.searchPlaceholder')"
          :button-label="t('common.search')"
          @search="onSearch"
        />
        <el-checkbox v-if="viewMode === 'lines'" v-model="changedOnly" @change="reload">{{ t('arrival.changedOnly') }}</el-checkbox>
      </div>

      <el-collapse v-if="removedTotal > 0" v-model="removedOpen" class="removed-box">
        <el-collapse-item name="removed" :title="t('arrival.removedTitle', { count: removedTotal })">
          <div v-for="group in removedGroups" :key="group.import_id" class="removed-group">
            <p class="muted">{{ formatTime(group.created_at) }}</p>
            <p v-if="group.removed_truncated" class="muted">{{ t('arrival.removedTruncated') }}</p>
            <div v-for="(item, index) in group.rows" :key="`${group.import_id}-${index}`" class="removed-line">
              {{ item.customer_order_no || '—' }} · {{ item.part_name || '—' }} · {{ formatArrivalQty(item.order_qty) || '—' }} / {{ formatArrivalQty(item.delivered_qty) || '—' }}
            </div>
          </div>
        </el-collapse-item>
      </el-collapse>

      <div v-if="viewMode === 'lines'" class="table-scroll">
        <el-table ref="lineTableRef" :data="rows" v-loading="loading" :row-class-name="rowClass" @sort-change="onSortChange">
          <el-table-column min-width="190">
            <template #header>
              <button type="button" class="sort-head" @click.stop="toggleSort('part_name')">
                {{ t('arrival.partName') }} {{ sortMark('part_name') }}
              </button>
              <span class="sort-sep">/</span>
              <button type="button" class="sort-head" @click.stop="toggleSort('specification')">
                {{ t('arrival.specification') }} {{ sortMark('specification') }}
              </button>
            </template>
            <template #default="{ row }">
              <strong class="part-name">{{ row.part_name || '—' }}</strong>
              <small class="part-spec muted">{{ row.specification || '—' }}</small>
            </template>
          </el-table-column>
          <el-table-column prop="customer_order_no" :label="t('arrival.customerOrderNo')" min-width="180" sortable="custom">
            <template #default="{ row }">
              <span>{{ row.customer_order_no || '—' }}</span>
              <el-tag v-if="row.is_changed && row.change_kind === 'added'" size="small" class="kind-tag">{{ t('arrival.added') }}</el-tag>
              <el-tag v-else-if="row.is_changed && row.change_kind === 'updated'" size="small" type="warning" class="kind-tag">{{ t('arrival.updated') }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="po_no" :label="t('arrival.poNo')" width="110" sortable="custom" />
          <el-table-column prop="order_date" :label="t('arrival.orderDate')" width="120" sortable="custom">
            <template #default="{ row }"><ArrivalValueCell :row="row" field="order_date" /></template>
          </el-table-column>
          <el-table-column prop="order_qty" :label="t('arrival.orderQty')" width="100" sortable="custom">
            <template #default="{ row }"><ArrivalValueCell :row="row" field="order_qty" /></template>
          </el-table-column>
          <el-table-column prop="delivered_qty" :label="t('arrival.deliveredQty')" width="200" sortable="custom">
            <template #default="{ row }">
              <div class="delivered-cell">
                <ArrivalValueCell :row="row" field="delivered_qty" />
                <template v-if="canAdjust">
                  <el-button
                    link
                    type="primary"
                    size="small"
                    :disabled="isDeliveredSaving(row.id)"
                    @click="adjustDeliveredQty(row, 'increase')"
                  >
                    {{ t('arrival.qtyIncrease') }}
                  </el-button>
                  <el-button
                    link
                    type="primary"
                    size="small"
                    :disabled="isDeliveredSaving(row.id)"
                    @click="adjustDeliveredQty(row, 'decrease')"
                  >
                    {{ t('arrival.qtyDecrease') }}
                  </el-button>
                </template>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="delay_qty" :label="t('arrival.delayQty')" width="100" sortable="custom">
            <template #default="{ row }"><ArrivalValueCell :row="row" field="delay_qty" /></template>
          </el-table-column>
          <el-table-column prop="plan_date" :label="t('arrival.planDate')" width="140" sortable="custom">
            <template #default="{ row }"><ArrivalValueCell :row="row" field="plan_date" /></template>
          </el-table-column>
          <el-table-column prop="supplier" :label="t('arrival.supplier')" min-width="140" sortable="custom">
            <template #default="{ row }"><ArrivalValueCell :row="row" field="supplier" /></template>
          </el-table-column>
          <el-table-column v-if="showPrices" prop="unit_price" :label="t('arrival.unitPrice')" width="100" sortable="custom">
            <template #default="{ row }">{{ formatArrivalAmount(row.unit_price) || '—' }}</template>
          </el-table-column>
          <el-table-column v-if="showPrices" prop="total_price" :label="t('arrival.totalPrice')" width="110" sortable="custom">
            <template #default="{ row }"><ArrivalValueCell :row="row" field="total_price" /></template>
          </el-table-column>
          <el-table-column prop="status" :label="t('arrival.status')" width="110" sortable="custom">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div v-else class="table-scroll">
        <el-table :data="orders" v-loading="loading" row-key="customer_order_no" @expand-change="onOrderExpand" @sort-change="onOrderSort">
          <el-table-column type="expand">
            <template #default="{ row }">
              <div v-loading="row.linesLoading" class="expand-lines">
                <el-table :data="row.lines || []" :row-class-name="rowClass" size="small">
                  <el-table-column :label="t('arrival.customerOrderNo')" min-width="160">
                    <template #default="{ row: line }">
                      <span>{{ line.customer_order_no || '—' }}</span>
                      <el-tag v-if="line.is_changed && line.change_kind === 'added'" size="small" class="kind-tag">{{ t('arrival.added') }}</el-tag>
                      <el-tag v-else-if="line.is_changed && line.change_kind === 'updated'" size="small" type="warning" class="kind-tag">{{ t('arrival.updated') }}</el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column :label="`${t('arrival.partName')} / ${t('arrival.specification')}`" min-width="190">
                    <template #default="{ row: line }">
                      <strong class="part-name">{{ line.part_name || '—' }}</strong>
                      <small class="part-spec muted">{{ line.specification || '—' }}</small>
                    </template>
                  </el-table-column>
                  <el-table-column :label="t('arrival.orderQty')" width="100">
                    <template #default="{ row: line }"><ArrivalValueCell :row="line" field="order_qty" /></template>
                  </el-table-column>
                  <el-table-column :label="t('arrival.deliveredQty')" width="200">
                    <template #default="{ row: line }">
                      <div class="delivered-cell">
                        <ArrivalValueCell :row="line" field="delivered_qty" />
                        <template v-if="canAdjust">
                          <el-button
                            link
                            type="primary"
                            size="small"
                            :disabled="isDeliveredSaving(line.id)"
                            @click="adjustDeliveredQty(line, 'increase')"
                          >
                            {{ t('arrival.qtyIncrease') }}
                          </el-button>
                          <el-button
                            link
                            type="primary"
                            size="small"
                            :disabled="isDeliveredSaving(line.id)"
                            @click="adjustDeliveredQty(line, 'decrease')"
                          >
                            {{ t('arrival.qtyDecrease') }}
                          </el-button>
                        </template>
                      </div>
                    </template>
                  </el-table-column>
                  <el-table-column :label="t('arrival.planDate')" width="130">
                    <template #default="{ row: line }"><ArrivalValueCell :row="line" field="plan_date" /></template>
                  </el-table-column>
                  <el-table-column prop="supplier" :label="t('arrival.supplier')" min-width="120" show-overflow-tooltip />
                  <el-table-column :label="t('arrival.status')" width="100">
                    <template #default="{ row: line }">
                      <el-tag :type="statusType(line.status)" size="small">{{ statusLabel(line.status) }}</el-tag>
                    </template>
                  </el-table-column>
                </el-table>
                <p v-if="row.linesTotal > (row.lines || []).length" class="muted">{{ t('arrival.linesCapped') }}</p>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="customer_order_no" :label="t('arrival.customerOrderNo')" min-width="300" sortable="custom">
            <template #default="{ row }">
              <router-link
                v-if="row.order_id"
                class="order-link"
                :to="{ name: 'orders', query: { order: String(row.order_id), stage: 'order' } }"
              >
                {{ row.customer_order_no || '—' }}
              </router-link>
              <template v-else>
                <span>{{ row.customer_order_no || '—' }}</span>
                <el-tag size="small" type="info" class="kind-tag">{{ t('arrival.unlinked') }}</el-tag>
                <el-button
                  v-if="canMarkComplete(row)"
                  class="mark-complete-btn"
                  size="small"
                  type="primary"
                  plain
                  :loading="markingOrderNo === row.customer_order_no"
                  @click="markComplete(row)"
                >
                  {{ t('arrival.markComplete') }}
                </el-button>
              </template>
            </template>
          </el-table-column>
          <el-table-column :label="t('arrival.progressLabel')" min-width="220">
            <template #default="{ row }">
              <div class="progress-line">
                <el-progress :percentage="progressPercent(row)" :stroke-width="8" :show-text="false" />
                <span>{{ t('arrival.progress', { complete: row.complete, total: row.total }) }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('arrival.statusPartial')" width="110">
            <template #default="{ row }">{{ t('arrival.partialCount', { count: row.partial }) }}</template>
          </el-table-column>
          <el-table-column :label="t('arrival.statusPending')" width="110">
            <template #default="{ row }">{{ t('arrival.pendingCount', { count: row.pending }) }}</template>
          </el-table-column>
          <el-table-column prop="latest_plan_date" :label="t('arrival.latestPlanDate')" width="160" sortable="custom">
            <template #default="{ row }">{{ row.latest_plan_date || '—' }}</template>
          </el-table-column>
          <el-table-column width="120">
            <template #default="{ row }">
              <el-tag v-if="row.changed" size="small" type="warning">{{ t('arrival.changedBadge', { count: row.changed }) }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <EmptyState v-if="!loading && !currentRows.length" :text="t('arrival.empty')" />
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

    <el-dialog v-model="previewVisible" :title="t('arrival.previewTitle')" width="640px">
      <p>{{ t('arrival.previewSheet', { sheet: preview.sheet_name, count: preview.row_count }) }}</p>
      <p>{{ t('arrival.previewCounts', preview) }}</p>
      <p v-if="preview.preserved_delivered_count" class="muted">
        {{ t('arrival.preservedDelivered', { count: preview.preserved_delivered_count }) }}
      </p>
      <p v-if="preview.sheet_changed" class="sheet-warn">
        {{ t('arrival.sheetSwitch', { from: preview.previous_sheet_name || '—', to: preview.sheet_name }) }}
      </p>
      <p v-if="preview.problem_count" class="muted">{{ t('arrival.problemCount', { count: preview.problem_count }) }}</p>
      <ul v-if="preview.examples?.length" class="examples">
        <li v-for="(example, index) in preview.examples" :key="index">
          {{ example.customer_order_no || '—' }} · {{ example.part_name || '—' }}：{{ exampleText(example) }}
        </li>
      </ul>
      <template #footer>
        <el-button @click="previewVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="committing" @click="confirmImport">{{ t('arrival.confirmOverwrite') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  arrivalCommitApi,
  arrivalHistoryApi,
  arrivalListApi,
  arrivalManualCompleteApi,
  arrivalOrdersApi,
  arrivalPreviewApi,
  arrivalReadApi,
  arrivalRemovedApi,
  arrivalRowAdjustDeliveredApi,
  arrivalUnreadApi,
} from '@/api'
import { refreshArrivalUnread, useArrivalUnread } from '@/composables/useArrivalUnread'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/formatDateTime'
import { formatArrivalAmount, formatArrivalChangeValue, formatArrivalQty } from '@/utils/formatArrivalAmount'
import SearchCapsule from '@/components/SearchCapsule.vue'
import EmptyState from '@/components/EmptyState.vue'
import ArrivalValueCell from '@/components/ArrivalValueCell.vue'
import { toOrderingParam } from '@/composables/useListQuerySync'

const VIEW_KEY = 'erp.arrival.view'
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
const ORDER_SORT_FIELDS = new Set(['customer_order_no', 'latest_plan_date'])
const FIELD_LABELS = {
  order_date: 'arrival.orderDate',
  total_price: 'arrival.totalPrice',
  order_qty: 'arrival.orderQty',
  delivered_qty: 'arrival.deliveredQty',
  delay_qty: 'arrival.delayQty',
  plan_date: 'arrival.planDate',
  supplier: 'arrival.supplier',
}

const route = useRoute()
const { t, locale } = useI18n()
const auth = useAuthStore()
const { unreadCount } = useArrivalUnread()
const canImport = computed(() => auth.can('arrival.import'))
const canAdjust = computed(() => auth.can('arrival.adjust'))
const showPrices = computed(() => canImport.value)
const deliveredSavingIds = ref(new Set())

const rows = ref([])
const summary = ref(null)
const lineTableRef = ref(null)
const orders = ref([])
const loading = ref(false)
const listSearch = ref(typeof route.query.search === 'string' ? route.query.search : '')
const bucket = ref('open')
const markingOrderNo = ref('')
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
const orderSortProp = ref('')
const orderSortOrder = ref('')
const viewMode = ref(
  route.query.view === 'orders' || route.query.view === 'lines'
    ? route.query.view
    : localStorage.getItem(VIEW_KEY) === 'orders'
      ? 'orders'
      : 'lines',
)
if (route.query.view === 'orders' || route.query.view === 'lines') {
  localStorage.setItem(VIEW_KEY, route.query.view)
}
const freshCount = ref(0)
const pageReady = ref(false)
const suppressFresh = ref(false)
const removedGroups = ref([])
const removedOpen = ref([])
let marked = false

const currentRows = computed(() => (viewMode.value === 'orders' ? orders.value : rows.value))
const removedTotal = computed(() =>
  removedGroups.value.reduce((sum, group) => sum + (group.removed_count || (group.rows || []).length || 0), 0),
)

const statCards = computed(() =>
  [
    ['total', 'statTotal'],
    ['shortage', 'statShortage'],
    ['complete', 'statComplete'],
    ['pending', 'statPending'],
  ].map(([key, label]) => ({
    key,
    label: t(`arrival.${label}`),
    hint: t(`arrival.${label}Hint`),
    value: summary.value ? summary.value[key] : '—',
  })),
)

function sortMark(prop) {
  if (sortProp.value !== prop) return '↕'
  return sortOrder.value === 'ascending' ? '▲' : '▼'
}

// 名称和规格合在一列，两种排序分别切换：升序 → 降序 → 不排序
function toggleSort(prop) {
  let next = 'ascending'
  if (sortProp.value === prop) next = sortOrder.value === 'ascending' ? 'descending' : null
  lineTableRef.value?.clearSort()
  onSortChange({ prop: next ? prop : '', order: next })
}

// 按订单视图的列表接口不带统计，单独取一次
async function loadSummary() {
  try {
    const res = await arrivalListApi({ page_size: 1 })
    summary.value = res.data.summary || null
  } catch {
    summary.value = null
  }
}

watch(unreadCount, (count) => {
  if (!pageReady.value || suppressFresh.value) return
  freshCount.value = count > 0 ? count : 0
})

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

function progressPercent(row) {
  if (!row.total) return 0
  return Math.round((row.complete / row.total) * 100)
}

function exampleText(example) {
  if (example.change_kind === 'added') return t('arrival.added')
  if (example.change_kind === 'removed') return t('arrival.previewRemoved')
  const parts = Object.entries(example.changes || {}).map(([field, pair]) => {
    const label = FIELD_LABELS[field] ? t(FIELD_LABELS[field]) : field
    const before = formatArrivalChangeValue(field, pair?.[0])
    const after = formatArrivalChangeValue(field, pair?.[1])
    return `${label} ${before} → ${after}`
  })
  return parts.join('，') || t('arrival.updated')
}

async function loadLines() {
  const params = {
    search: listSearch.value.trim(),
    bucket: bucket.value,
    changed: changedOnly.value ? '1' : '',
    changed_after: highlightAfter.value,
    page: page.value,
    page_size: pageSize,
  }
  const ordering = toOrderingParam(sortProp.value, sortOrder.value, ARRIVAL_SORT_FIELDS)
  if (ordering) params.ordering = ordering
  const res = await arrivalListApi(params)
  rows.value = res.data.items || []
  summary.value = res.data.summary || null
  pagination.value = res.data.pagination || { count: 0, total_pages: 1 }
}

async function loadOrders() {
  const params = {
    search: listSearch.value.trim(),
    bucket: bucket.value,
    changed_after: highlightAfter.value,
    page: page.value,
    page_size: pageSize,
  }
  const ordering = toOrderingParam(orderSortProp.value, orderSortOrder.value, ORDER_SORT_FIELDS)
  if (ordering) params.ordering = ordering
  const res = await arrivalOrdersApi(params)
  orders.value = res.data.items || []
  pagination.value = res.data.pagination || { count: 0, total_pages: 1 }
}

async function loadRemoved() {
  try {
    const res = await arrivalRemovedApi({ changed_after: highlightAfter.value })
    removedGroups.value = res.data.items || []
  } catch {
    removedGroups.value = []
  }
}

async function load() {
  loading.value = true
  try {
    if (viewMode.value === 'orders') await Promise.all([loadOrders(), loadSummary()])
    else await loadLines()
    await loadRemoved()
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

function canMarkComplete(row) {
  if (bucket.value !== 'unlinked' || row?.order_id) return false
  return Number(row.partial || 0) + Number(row.pending || 0) === 0 && Number(row.total || 0) > 0
}

async function markComplete(row) {
  try {
    await ElMessageBox.confirm(t('arrival.markCompleteConfirm'), t('arrival.markComplete'))
  } catch {
    return
  }
  markingOrderNo.value = row.customer_order_no
  try {
    await arrivalManualCompleteApi(row.customer_order_no)
    ElMessage.success(t('arrival.markCompleteDone'))
    reload()
  } catch (error) {
    ElMessage.error(error?.message || t('common.error'))
  } finally {
    markingOrderNo.value = ''
  }
}

function reload() {
  page.value = 1
  load()
}

function onSearch() {
  reload()
}

function isDeliveredSaving(id) {
  return deliveredSavingIds.value.has(id)
}

function applyDeliveredUpdate(data) {
  if (!data?.id) return
  const patch = {
    delivered_qty: data.delivered_qty,
    status: data.status,
    delay_qty: data.delay_qty,
    is_changed: data.is_changed,
    change_kind: data.change_kind,
    previous_values: data.previous_values || {},
  }
  const main = rows.value.find((item) => item.id === data.id)
  if (main) Object.assign(main, patch)
  for (const order of orders.value) {
    const line = (order.lines || []).find((item) => item.id === data.id)
    if (line) Object.assign(line, patch)
  }
}

function parsePositiveInt(raw) {
  const text = String(raw ?? '').trim()
  if (!/^[1-9]\d*$/.test(text)) return null
  const value = Number(text)
  return Number.isSafeInteger(value) ? value : null
}

async function adjustDeliveredQty(row, mode) {
  if (!canAdjust.value || !row?.id || deliveredSavingIds.value.has(row.id)) return
  const title = mode === 'decrease' ? t('arrival.qtyDecrease') : t('arrival.qtyIncrease')
  let amount
  try {
    const { value } = await ElMessageBox.prompt(t('arrival.qtyAdjustPrompt'), title, {
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
      inputPattern: /^[1-9]\d*$/,
      inputErrorMessage: t('arrival.qtyAdjustInvalid'),
    })
    amount = parsePositiveInt(value)
  } catch {
    return
  }
  if (amount == null) {
    ElMessage.error(t('arrival.qtyAdjustInvalid'))
    return
  }
  const delta = mode === 'decrease' ? -amount : amount
  const nextSaving = new Set(deliveredSavingIds.value)
  nextSaving.add(row.id)
  deliveredSavingIds.value = nextSaving
  try {
    const res = await arrivalRowAdjustDeliveredApi(row.id, delta)
    const data = res.data || {}
    applyDeliveredUpdate(data)
    Object.assign(row, {
      delivered_qty: data.delivered_qty,
      status: data.status,
      delay_qty: data.delay_qty,
      is_changed: data.is_changed,
      change_kind: data.change_kind,
      previous_values: data.previous_values || {},
    })
    await Promise.all([refreshArrivalUnread(), loadSummary()])
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    const done = new Set(deliveredSavingIds.value)
    done.delete(row.id)
    deliveredSavingIds.value = done
  }
}

function onViewChange(mode) {
  localStorage.setItem(VIEW_KEY, mode)
  reload()
}

function onSortChange({ prop, order }) {
  sortProp.value = prop || ''
  sortOrder.value = order || ''
  reload()
}

function onOrderSort({ prop, order }) {
  orderSortProp.value = prop || ''
  orderSortOrder.value = order || ''
  reload()
}

function onPage(next) {
  page.value = next
  load()
}

async function onOrderExpand(row, expandedRows) {
  const opened = expandedRows.some((item) => item.customer_order_no === row.customer_order_no)
  if (!opened || row.linesLoaded) return
  row.linesLoading = true
  try {
    const res = await arrivalListApi({
      order_no: row.customer_order_no || '',
      page_size: 100,
      changed_after: highlightAfter.value,
    })
    row.lines = res.data.items || []
    row.linesTotal = res.data.pagination?.count || row.lines.length
    row.linesLoaded = true
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    row.linesLoading = false
  }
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
  suppressFresh.value = true
  try {
    await arrivalCommitApi(preview.value.preview_token)
    previewVisible.value = false
    ElMessage.success(t('arrival.imported'))
    highlightAfter.value = 0
    marked = false
    freshCount.value = 0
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
    suppressFresh.value = false
  }
}

async function refreshFresh() {
  suppressFresh.value = true
  try {
    const unread = await arrivalUnreadApi()
    highlightAfter.value = unread.data?.seen_import_id || 0
    freshCount.value = 0
    await load()
    await loadLatest()
    await arrivalReadApi()
    marked = true
    await refreshArrivalUnread()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    suppressFresh.value = false
  }
}

watch(
  () => [route.query.view, route.query.search],
  ([view, search]) => {
    let changed = false
    if ((view === 'orders' || view === 'lines') && viewMode.value !== view) {
      viewMode.value = view
      localStorage.setItem(VIEW_KEY, view)
      changed = true
    }
    if (typeof search === 'string' && search !== listSearch.value) {
      listSearch.value = search
      changed = true
    }
    if (changed && pageReady.value) reload()
  },
)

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
  pageReady.value = true
})
</script>

<style scoped>
.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}
.title-text h1 {
  margin: 0 0 7px;
  font-size: 27px;
  font-weight: 800;
  letter-spacing: -0.5px;
}
.title-text p {
  margin: 0;
  font-size: 13px;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}
.stat-card {
  padding: 15px 18px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  background: var(--erp-panel);
  box-shadow: var(--erp-shadow-panel);
  font-size: 13px;
}
.stat-card b {
  display: block;
  margin: 8px 0 6px;
  font-size: 32px;
  font-weight: 800;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.stat-card small {
  font-size: 12px;
}
.tab-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--erp-border);
}
.pill-tabs {
  flex-wrap: wrap;
  gap: 4px;
}
.pill-tabs :deep(.el-radio-button__inner) {
  border: 0;
  border-radius: 7px;
  box-shadow: none;
  background: transparent;
  color: var(--erp-muted);
  font-weight: 700;
}
.pill-tabs :deep(.el-radio-button.is-active .el-radio-button__inner) {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  box-shadow: none;
}
.sort-head {
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.sort-sep {
  margin: 0 6px;
}
.part-name,
.part-spec {
  display: block;
}
.part-spec {
  margin-top: 2px;
  font-size: 12px;
}
.fresh-banner {
  margin-bottom: 12px;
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
.kind-tag {
  margin-left: 6px;
}
.mark-complete-btn {
  margin-left: 8px;
  vertical-align: middle;
}
.order-link {
  color: var(--el-color-primary);
  text-decoration: none;
}
.removed-box {
  margin-bottom: 12px;
}
.removed-line {
  font-size: 13px;
  line-height: 1.6;
}
.expand-lines {
  padding: 8px 12px 8px 48px;
}
.delivered-cell {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}
.progress-line {
  display: flex;
  align-items: center;
  gap: 8px;
}
.progress-line :deep(.el-progress) {
  flex: 1;
}
.examples {
  margin: 8px 0 0;
  padding-left: 18px;
  font-size: 13px;
}
:deep(.arrival-changed) {
  background: var(--erp-accent-soft);
}
</style>
