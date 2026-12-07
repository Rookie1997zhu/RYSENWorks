<template>
  <AppPage tab>
    <PageState v-if="isCustomerUser" :title="t('arrival.accessDenied')" />

    <template v-else>
      <view v-if="freshCount > 0" class="banner" @click="refreshFresh">
        <text class="banner-text">{{ t('arrival.freshBanner', { count: freshCount }) }}</text>
        <text class="banner-action">{{ t('arrival.freshRefresh') }}</text>
      </view>

      <view class="head-row">
        <AppButton
          v-if="canImport"
          variant="primary"
          size="mini"
          :loading="previewing"
          @click="pickFile"
        >{{ t('arrival.import') }}</AppButton>
        <text v-if="latestText" class="latest">{{ latestText }}</text>
      </view>

      <view class="tabs-row">
        <view class="tab" :class="{ active: viewMode === 'lines' }" @click="setView('lines')">
          {{ t('arrival.viewLines') }}
        </view>
        <view class="tab" :class="{ active: viewMode === 'orders' }" @click="setView('orders')">
          {{ t('arrival.viewOrders') }}
        </view>
      </view>

      <view class="tools-row">
        <view class="tools-search">
          <SearchField
            v-model="listSearch"
            :placeholder="t('arrival.searchPlaceholder')"
            :confirm-text="t('common.search')"
            @confirm="onSearchConfirm"
          />
        </view>
        <AppButton variant="secondary" size="mini" @click="statusFilterVisible = true">
          {{ t('common.filter') }}
        </AppButton>
      </view>

      <view class="filter-meta">
        <text class="bucket-label">{{ bucketLabel(bucket) }}</text>
        <view class="toggle" @click="toggleChanged">
          <text class="toggle-box" :class="{ on: changedOnly }">{{ changedOnly ? '✓' : '' }}</text>
          <text>{{ t('arrival.changedOnly') }}</text>
        </view>
      </view>

      <view v-if="removedTotal > 0" class="card removed" @click="removedOpen = !removedOpen">
        <text>{{ t('arrival.removedTitle', { count: removedTotal }) }}</text>
      </view>
      <view v-if="removedOpen && removedTotal > 0" class="card">
        <view v-for="group in removedGroups" :key="group.import_id" class="removed-group">
          <text v-if="group.removed_truncated" class="muted">{{ t('arrival.removedTruncated') }}</text>
          <view v-for="(item, index) in group.rows" :key="`${group.import_id}-${index}`" class="removed-line">
            <text>{{ item.customer_order_no || '—' }} · {{ item.part_name || '—' }}</text>
            <text class="muted">{{ arrivalCellText(item, 'order_qty') }} / {{ arrivalCellText(item, 'delivered_qty') }}</text>
          </view>
        </view>
      </view>

      <view v-if="loading && !currentRows.length" class="empty">{{ t('common.loading') }}</view>
      <PageState v-else-if="!currentRows.length" :title="t('arrival.empty')" />

      <template v-else-if="viewMode === 'lines'">
        <view v-for="row in rows" :key="row.id" class="card" :class="{ changed: row.is_changed }">
          <ArrivalLine
            :row="row"
            :show-prices="showPrices"
            :can-adjust="canAdjust"
            :adjusting="isAdjusting(row.id)"
            @adjust="adjustDeliveredQty"
          />
        </view>
      </template>

      <template v-else>
        <view v-for="row in orders" :key="row.customer_order_no || 'blank'" class="card">
          <ArrivalSummary
            :row="row"
            :can-complete="canMarkComplete(row)"
            :progress-text="t('arrival.progress', { complete: row.complete, total: row.total })"
            :partial-text="t('arrival.partialCount', { count: row.partial })"
            :pending-text="t('arrival.pendingCount', { count: row.pending })"
            :unlinked-label="t('arrival.unlinked')"
            :complete-label="t('arrival.markComplete')"
            @toggle="toggleOrder(row)"
            @open-order="openOrder(row)"
            @mark-complete="markComplete(row)"
          />
          <view v-if="expandedKey === (row.customer_order_no || '')">
            <view v-if="orderLinesLoading === (row.customer_order_no || '')" class="muted pad">{{ t('common.loading') }}</view>
            <view
              v-for="line in expandedLines(row)"
              :key="line.id"
              class="nested"
              :class="{ changed: line.is_changed }"
            >
              <ArrivalLine
                :row="line"
                :show-prices="showPrices"
                :can-adjust="canAdjust"
                :adjusting="isAdjusting(line.id)"
                @adjust="adjustDeliveredQty"
              />
            </view>
            <text v-if="expandedCapped(row)" class="muted pad">{{ t('arrival.linesCapped') }}</text>
          </view>
        </view>
      </template>

      <view v-if="loadingMore" class="footer">{{ t('common.loadingMore') }}</view>
      <view v-else-if="currentRows.length && !hasMore" class="footer">{{ t('common.noMore') }}</view>

      <ImportPreview
        :visible="previewVisible"
        :preview="preview"
        :committing="committing"
        :title="t('arrival.previewTitle')"
        :sheet-line="t('arrival.previewSheet', { sheet: preview.sheet_name, count: preview.row_count })"
        :counts-line="t('arrival.previewCounts', preview)"
        :sheet-switch-line="t('arrival.sheetSwitch', { from: preview.previous_sheet_name, to: preview.sheet_name })"
        :problem-line="t('arrival.problemCount', { count: preview.problem_count })"
        :overwrite-hint="t('arrival.overwriteConfirm')"
        :cancel-label="t('common.cancel')"
        :confirm-label="t('arrival.confirmOverwrite')"
        :example-text-fn="exampleText"
        @close="previewVisible = false"
        @confirm="confirmImport"
      />

      <FilterSheet
        :visible="statusFilterVisible"
        :title="t('arrival.status')"
        :options="bucketFilterOptions"
        :model-value="bucket"
        :cancel-text="t('common.cancel')"
        @update:model-value="onBucketFilter"
        @close="statusFilterVisible = false"
      />
    </template>
  </AppPage>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { onLoad, onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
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
} from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import FilterSheet from '../../components/app/FilterSheet.vue'
import PageState from '../../components/app/PageState.vue'
import SearchField from '../../components/app/SearchField.vue'
import ArrivalSummary from '../../components/arrivals/ArrivalSummary.vue'
import ImportPreview from '../../components/arrivals/ImportPreview.vue'
import { setNavTitle } from '../../i18n/index.js'
import { pickSingleAndroidFile } from '../../services/androidFiles.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { arrivalUnreadCount, refreshArrivalUnread } from '../../utils/arrivalUnread.js'
import {
  arrivalCellText,
  formatArrivalChangeValue,
} from '../../utils/formatArrivalAmount.js'
import { can, isCustomer } from '../../utils/permissions.js'
import ArrivalLine from './ArrivalLine.vue'

const VIEW_KEY = 'arrival:view'
const PAGE_SIZE = 20
const FIELD_LABELS = {
  customer_order_no: 'arrival.customerOrderNo',
  po_no: 'arrival.poNo',
  part_name: 'arrival.partName',
  specification: 'arrival.specification',
  unit_price: 'arrival.unitPrice',
  total_price: 'arrival.totalPrice',
  order_qty: 'arrival.orderQty',
  delivered_qty: 'arrival.deliveredQty',
  delay_qty: 'arrival.delayQty',
  plan_date: 'arrival.planDate',
  supplier: 'arrival.supplier',
}

const { t, te } = useI18n()
const isCustomerUser = computed(() => isCustomer(getUser()))
const canImport = computed(() => can(getUser(), 'arrival.import'))
const canAdjust = computed(() => can(getUser(), 'arrival.adjust'))
const showPrices = computed(() => canImport.value)
const adjustingIds = ref([])

const viewMode = ref('lines')
const bucket = ref('open')
const bucketOptions = ['open', 'complete', 'unlinked']
const statusFilterVisible = ref(false)
const listSearch = ref('')
const searchQuery = ref('')
const changedOnly = ref(false)
const bucketFilterOptions = computed(() =>
  bucketOptions.map((item) => ({ value: item, label: bucketLabel(item) })),
)

function onBucketFilter(value) {
  if (!value || value === bucket.value) return
  setBucket(value)
}
const rows = ref([])
const orders = ref([])
const loading = ref(false)
const loadingMore = ref(false)
const page = ref(1)
const totalPages = ref(1)
const highlightAfter = ref(0)
const latest = ref(null)
const removedGroups = ref([])
const removedOpen = ref(false)
const freshCount = ref(0)
const pageReady = ref(false)
const suppressFresh = ref(false)
const previewVisible = ref(false)
const preview = ref({})
const previewing = ref(false)
const committing = ref(false)
const expandedKey = ref('')
const orderLines = ref({})
const orderLinesLoading = ref('')

const currentRows = computed(() => (viewMode.value === 'orders' ? orders.value : rows.value))
const hasMore = computed(() => page.value < totalPages.value)
const removedTotal = computed(() =>
  removedGroups.value.reduce((sum, group) => sum + (group.removed_count || (group.rows || []).length || 0), 0),
)
const latestText = computed(() => {
  const item = latest.value
  if (!item) return ''
  const time = String(item.created_at || '').replace('T', ' ').slice(0, 16)
  return t('arrival.latest', { name: item.actor_name || '-', time, sheet: item.sheet_name || '' })
})

watch(arrivalUnreadCount, (count) => {
  if (!pageReady.value || suppressFresh.value) return
  freshCount.value = count > 0 ? count : 0
})

function failMessage(err) {
  const code = err && err.code
  if (code && te(`errors.${code}`)) return t(`errors.${code}`)
  return (err && err.message) || t('common.loadFailed')
}

function isAdjusting(id) {
  return adjustingIds.value.includes(id)
}

function applyDeliveredUpdate(row, data) {
  if (!row || !data) return
  Object.assign(row, {
    delivered_qty: data.delivered_qty,
    status: data.status,
    delay_qty: data.delay_qty,
    is_changed: data.is_changed,
    change_kind: data.change_kind,
    previous_values: data.previous_values || {},
  })
}

function adjustDeliveredQty(row, mode) {
  if (!canAdjust.value || !row?.id || isAdjusting(row.id)) return
  const title = mode === 'decrease' ? t('arrival.qtyDecrease') : t('arrival.qtyIncrease')
  uni.showModal({
    title,
    editable: true,
    placeholderText: t('arrival.qtyAdjustPrompt'),
    success: async (res) => {
      if (!res.confirm) return
      const amount = Number.parseInt(String(res.content || '').trim(), 10)
      if (!Number.isInteger(amount) || amount < 1) {
        uni.showToast({ title: t('arrival.qtyAdjustInvalid'), icon: 'none' })
        return
      }
      const delta = mode === 'decrease' ? -amount : amount
      adjustingIds.value = adjustingIds.value.concat(row.id)
      try {
        const apiRes = await arrivalRowAdjustDeliveredApi(row.id, delta)
        const data = apiRes.data || {}
        applyDeliveredUpdate(row, data)
        const nestedLists = Object.values(orderLines.value || {})
        nestedLists.forEach((list) => {
          const hit = (list || []).find((item) => item.id === row.id)
          if (hit) applyDeliveredUpdate(hit, data)
        })
        await refreshArrivalUnread()
        uni.showToast({ title: t('arrival.qtyAdjustSuccess'), icon: 'none' })
      } catch (err) {
        uni.showToast({ title: failMessage(err), icon: 'none' })
      } finally {
        adjustingIds.value = adjustingIds.value.filter((id) => id !== row.id)
      }
    },
  })
}

function canMarkComplete(row) {
  if (bucket.value !== 'unlinked' || row?.order_id) return false
  return Number(row.partial || 0) + Number(row.pending || 0) === 0 && Number(row.total || 0) > 0
}

function markComplete(row) {
  uni.showModal({
    title: t('arrival.markComplete'),
    content: t('arrival.markCompleteConfirm'),
    success: async (res) => {
      if (!res.confirm) return
      try {
        await arrivalManualCompleteApi(row.customer_order_no)
        uni.showToast({ title: t('arrival.markCompleteDone'), icon: 'none' })
        await reload()
      } catch (err) {
        uni.showToast({ title: failMessage(err), icon: 'none' })
      }
    },
  })
}

function bucketLabel(item) {
  if (item === 'complete') return t('arrival.bucketComplete')
  if (item === 'unlinked') return t('arrival.bucketUnlinked')
  return t('arrival.bucketOpen')
}

function exampleText(example) {
  if (example.change_kind === 'added') return t('arrival.added')
  if (example.change_kind === 'removed') return t('arrival.previewRemoved')
  const parts = Object.entries(example.changes || {}).map(([field, pair]) => {
    const label = FIELD_LABELS[field] ? t(FIELD_LABELS[field]) : field
    return `${label} ${formatArrivalChangeValue(field, pair?.[0])} → ${formatArrivalChangeValue(field, pair?.[1])}`
  })
  return parts.join('，') || t('arrival.updated')
}

function setView(mode) {
  if (viewMode.value === mode) return
  viewMode.value = mode
  try {
    uni.setStorageSync(VIEW_KEY, mode)
  } catch {
    /* ignore */
  }
  reload()
}

function setBucket(next) {
  if (bucket.value === next) return
  bucket.value = next
  reload()
}

function onSearchConfirm() {
  searchQuery.value = listSearch.value.trim()
  reload()
}

function toggleChanged() {
  changedOnly.value = !changedOnly.value
  reload()
}

async function loadLines(pageNum, append) {
  const params = {
    search: searchQuery.value,
    bucket: bucket.value,
    changed_after: highlightAfter.value,
    page: pageNum,
    page_size: PAGE_SIZE,
  }
  if (changedOnly.value) params.changed = '1'
  const res = await arrivalListApi(params)
  const data = res.data || {}
  const items = data.items || []
  rows.value = append ? rows.value.concat(items) : items
  const pagination = data.pagination || {}
  totalPages.value = pagination.total_pages || 1
  page.value = pagination.page || pageNum
}

async function loadOrders(pageNum, append) {
  const params = {
    search: searchQuery.value,
    bucket: bucket.value,
    changed_after: highlightAfter.value,
    page: pageNum,
    page_size: PAGE_SIZE,
  }
  if (changedOnly.value) params.changed = '1'
  const res = await arrivalOrdersApi(params)
  const data = res.data || {}
  const items = data.items || []
  orders.value = append ? orders.value.concat(items) : items
  const pagination = data.pagination || {}
  totalPages.value = pagination.total_pages || 1
  page.value = pagination.page || pageNum
}

async function loadRemoved() {
  try {
    const res = await arrivalRemovedApi({ changed_after: highlightAfter.value })
    removedGroups.value = res.data?.items || []
  } catch {
    removedGroups.value = []
  }
}

async function loadLatest() {
  try {
    const res = await arrivalHistoryApi()
    const list = Array.isArray(res.data) ? res.data : []
    latest.value = list[0] || null
  } catch {
    latest.value = null
  }
}

async function fetchPage(pageNum, append) {
  if (viewMode.value === 'orders') await loadOrders(pageNum, append)
  else await loadLines(pageNum, append)
  if (!append) {
    expandedKey.value = ''
    orderLines.value = {}
    await loadRemoved()
  }
}

async function reload() {
  loading.value = true
  try {
    await fetchPage(1, false)
  } catch (err) {
    uni.showToast({ title: failMessage(err), icon: 'none' })
  } finally {
    loading.value = false
    uni.stopPullDownRefresh()
  }
}

async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  loadingMore.value = true
  try {
    await fetchPage(page.value + 1, true)
  } catch (err) {
    uni.showToast({ title: failMessage(err), icon: 'none' })
  } finally {
    loadingMore.value = false
  }
}

async function toggleOrder(row) {
  const key = row.customer_order_no || ''
  if (expandedKey.value === key) {
    expandedKey.value = ''
    return
  }
  expandedKey.value = key
  if (orderLines.value[key]) return
  orderLinesLoading.value = key
  try {
    const res = await arrivalListApi({
      order_no: key,
      page_size: 100,
      changed_after: highlightAfter.value,
    })
    orderLines.value = {
      ...orderLines.value,
      [key]: {
        items: res.data?.items || [],
        total: res.data?.pagination?.count || 0,
      },
    }
  } catch (err) {
    uni.showToast({ title: failMessage(err), icon: 'none' })
  } finally {
    orderLinesLoading.value = ''
  }
}

function expandedLines(row) {
  const pack = orderLines.value[row.customer_order_no || '']
  return pack?.items || []
}

function expandedCapped(row) {
  const pack = orderLines.value[row.customer_order_no || '']
  if (!pack) return false
  return (pack.total || 0) > (pack.items || []).length
}

function openOrder(row) {
  if (!row?.order_id) return
  uni.navigateTo({ url: `/pages/order-detail/index?id=${row.order_id}` })
}

async function pickFile() {
  try {
    const file = await pickSingleAndroidFile({ kind: 'file', extension: ['xlsx'] })
    if (!file?.path) return
    const name = file.name || file.path
    if (!String(name).toLowerCase().endsWith('.xlsx')) {
      uni.showToast({ title: t('arrival.xlsxOnly'), icon: 'none' })
      return
    }
    previewing.value = true
    try {
      const uploaded = await arrivalPreviewApi(file.path)
      preview.value = uploaded.data || {}
      previewVisible.value = true
    } catch (err) {
      uni.showToast({ title: failMessage(err), icon: 'none' })
    } finally {
      previewing.value = false
    }
  } catch (err) {
    if (err?.code === 'CANCELLED') return
    uni.showToast({
      title: err?.code === 'PICK_UNSUPPORTED' || err?.code === 'PICK_FAILED'
        ? t('attachments.chooseFileFailed')
        : failMessage(err),
      icon: 'none',
    })
  }
}

function confirmImport() {
  uni.showModal({
    title: t('arrival.confirmOverwrite'),
    content: t('arrival.overwriteConfirm'),
    success: async (res) => {
      if (!res.confirm) return
      committing.value = true
      suppressFresh.value = true
      try {
        await arrivalCommitApi(preview.value.preview_token)
        previewVisible.value = false
        uni.showToast({ title: t('arrival.imported'), icon: 'none' })
        highlightAfter.value = 0
        freshCount.value = 0
        const unread = await arrivalUnreadApi()
        highlightAfter.value = unread.data?.seen_import_id || 0
        await reload()
        await loadLatest()
        await arrivalReadApi()
        await refreshArrivalUnread()
      } catch (err) {
        uni.showToast({ title: failMessage(err), icon: 'none' })
      } finally {
        committing.value = false
        suppressFresh.value = false
      }
    },
  })
}

async function refreshFresh() {
  suppressFresh.value = true
  try {
    const unread = await arrivalUnreadApi()
    highlightAfter.value = unread.data?.seen_import_id || 0
    freshCount.value = 0
    await reload()
    await loadLatest()
    await arrivalReadApi()
    await refreshArrivalUnread()
  } catch (err) {
    uni.showToast({ title: failMessage(err), icon: 'none' })
  } finally {
    suppressFresh.value = false
  }
}

onLoad((query) => {
  const view = query?.view
  if (view === 'orders' || view === 'lines') {
    viewMode.value = view
  } else {
    try {
      const saved = uni.getStorageSync(VIEW_KEY)
      if (saved === 'orders' || saved === 'lines') viewMode.value = saved
    } catch {
      /* ignore */
    }
  }
  if (query?.search) {
    listSearch.value = decodeURIComponent(query.search)
    searchQuery.value = listSearch.value.trim()
  }
})

function consumePendingOpen() {
  let pending = null
  try {
    pending = uni.getStorageSync('arrival:pendingOpen')
    if (pending) uni.removeStorageSync('arrival:pendingOpen')
  } catch {
    pending = null
  }
  if (!pending || typeof pending !== 'object') return
  if (pending.view === 'orders' || pending.view === 'lines') {
    viewMode.value = pending.view
    try {
      uni.setStorageSync(VIEW_KEY, pending.view)
    } catch {
      /* ignore */
    }
  }
  if (typeof pending.search === 'string') {
    listSearch.value = pending.search
    searchQuery.value = pending.search.trim()
  }
}

onShow(async () => {
  consumePendingOpen()
  setNavTitle('nav.arrivals')
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (isCustomerUser.value) return
  try {
    const unread = await arrivalUnreadApi()
    highlightAfter.value = unread.data?.seen_import_id || 0
  } catch {
    highlightAfter.value = 0
  }
  await Promise.all([reload(), loadLatest()])
  try {
    await arrivalReadApi()
  } catch {
    /* 已读失败不影响查看 */
  }
  await refreshArrivalUnread()
  pageReady.value = true
})

onPullDownRefresh(() => {
  if (!isCustomerUser.value) reload()
  else uni.stopPullDownRefresh()
})

onReachBottom(() => {
  if (!isCustomerUser.value) loadMore()
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.banner {
  display: flex;
  justify-content: space-between;
  gap: $rw-space-md;
  background: $rw-warn-bg;
  color: $rw-warn;
  border-radius: $rw-radius-control;
  padding: $rw-space-lg;
  margin-bottom: $rw-space-md;
}
.banner-text { flex: 1; font-size: $rw-font-aux; }
.banner-action { font-size: $rw-font-aux; font-weight: 600; }
.head-row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: $rw-space-xs;
  margin-bottom: $rw-space-sm;
}
.latest { font-size: $rw-font-chip; color: $rw-muted; }
.tabs-row {
  display: flex;
  background: $rw-paper;
  border-radius: $rw-radius-control;
  overflow: hidden;
  margin-bottom: $rw-space-sm;
}
.tab {
  flex: 1;
  text-align: center;
  padding: 22rpx 0;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.tab.active {
  color: $rw-brand;
  font-weight: 600;
  border-bottom: 4rpx solid $rw-accent;
}
.tools-row {
  display: flex;
  align-items: flex-start;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-sm;
}
.tools-search {
  flex: 1;
  min-width: 0;
}
.tools-search :deep(.search-field) {
  margin-bottom: 0;
}
.filter-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-md;
}
.bucket-label {
  font-size: $rw-font-aux;
  color: $rw-muted;
  font-weight: 600;
}
.toggle {
  display: flex;
  align-items: center;
  gap: $rw-space-sm;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.toggle-box {
  width: 32rpx;
  height: 32rpx;
  line-height: 32rpx;
  text-align: center;
  border: 1px solid $rw-line;
  border-radius: 6rpx;
  font-size: 22rpx;
  color: #fff;
}
.toggle-box.on {
  background: $rw-brand;
  border-color: $rw-brand;
}
.card {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
  margin-bottom: $rw-space-md;
}
.card.changed,
.nested.changed {
  background: $rw-success-bg;
}
.muted { color: $rw-muted; font-size: $rw-font-chip; }
.pad { display: block; padding: 8rpx 0; }
.nested {
  margin-top: $rw-space-sm;
  padding-top: $rw-space-sm;
  border-top: 1px solid $rw-line;
}
.removed-line {
  display: flex;
  justify-content: space-between;
  gap: $rw-space-sm;
  padding: 8rpx 0;
  font-size: $rw-font-chip;
}
.empty,
.footer {
  text-align: center;
  padding: 40rpx;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
</style>
