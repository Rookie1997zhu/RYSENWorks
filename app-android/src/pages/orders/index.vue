<template>
  <AppPage tab>
    <view v-if="canCreateOrder" class="create-row">
      <AppButton variant="text" size="mini" @click="openCreate">{{ t('common.create') }}</AppButton>
    </view>

    <view class="tools-row">
      <view class="tools-search">
        <SearchField
          v-model="listSearch"
          :placeholder="t('orders.searchPlaceholder')"
          :confirm-text="t('common.search')"
          @confirm="onSearchConfirm"
        />
      </view>
      <AppButton variant="secondary" size="mini" @click="filterVisible = true">
        {{ t('common.filter') }}
      </AppButton>
    </view>

    <view class="segment-row">
      <view class="tabs-row">
        <view
          class="tab"
          :class="{ active: segmentKey === 'active' }"
          @click="switchSegment('active')"
        >
          {{ t('orders.tabActive') }}
        </view>
        <view
          class="tab"
          :class="{ active: segmentKey === 'done' }"
          @click="switchSegment('done')"
        >
          {{ t('orders.tabDone') }}
        </view>
      </view>
      <view class="segment-meta">
        <text class="result">{{ t('orders.resultCount', { count: resultCount }) }}</text>
        <AppButton
          v-if="hasActiveFilters"
          variant="text"
          size="mini"
          @click="clearFilters"
        >{{ t('common.clear') }}</AppButton>
      </view>
    </view>

    <SkeletonList v-if="loading && !orders.length" />
    <PageState
      v-else-if="!orders.length"
      :title="t('orders.empty')"
    />

    <OrderListItem
      v-for="item in orders"
      :key="item.id"
      :title="item.name || t('orders.unnamed')"
      :order-no="item.order_no || '-'"
      :customer="customerName(item)"
      :delivery="item.delivery_date || t('orders.noDelivery')"
      :stage-label="stageLabel(item.current_stage)"
      :cover-url="item.cover_image_url || ''"
      :cover-failed="!!coverFailedIds[item.id]"
      :no-cover-label="t('orders.noCover')"
      :unread-label="unreadLabel(item.unread_count)"
      :arrival-label="arrivalBadgeText(item)"
      :arrival-tone="arrivalBadge(item)?.kind === 'ready' ? 'success' : 'warn'"
      @click="openDetail(item)"
      @cover-error="onCoverError(item.id)"
    />

    <view v-if="loadingMore" class="footer">{{ t('common.loadingMore') }}</view>
    <view v-else-if="!hasMore && orders.length" class="footer">{{ t('common.noMore') }}</view>

    <FilterSheet
      :visible="filterVisible"
      :title="t('orders.filterTitle')"
      :options="filterOptions"
      :model-value="listStage"
      :cancel-text="t('common.cancel')"
      @update:model-value="onFilterStage"
      @close="filterVisible = false"
    />
  </AppPage>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { onNavigationBarButtonTap, onPageScroll, onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { arrivalOrderStatusApi, notificationUnreadCountApi, orderListApi } from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import FilterSheet from '../../components/app/FilterSheet.vue'
import PageState from '../../components/app/PageState.vue'
import SearchField from '../../components/app/SearchField.vue'
import OrderListItem from '../../components/orders/OrderListItem.vue'
import SkeletonList from '../../components/SkeletonList.vue'
import { consumeOrdersListDirty, useListState } from '../../composables/useListState.js'
import { useNativeTitleBar } from '../../composables/useNativeTitleBar.js'
import { syncTabBarLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { syncNotifyTabBadge } from '../../utils/tabBar.js'
import { canManageOrders, isCustomer } from '../../utils/permissions.js'
import { STAGE_PROGRESS_KEYS } from '../../utils/richHtml.js'

const CACHE_KEY_PREFIX = 'cache:orders:page1'
const CACHE_TTL_MS = 5 * 60 * 1000
const SCROLL_KEY = 'orders:list'
const DEFAULT_STAGE = 'active'

const { t } = useI18n()
const { setTitle } = useNativeTitleBar()
const listState = useListState(SCROLL_KEY)

const orders = ref([])
const listStage = ref(DEFAULT_STAGE)
const listSearch = ref('')
const searchQuery = ref('')
const filterVisible = ref(false)
const loading = ref(false)
const loadingMore = ref(false)
const page = ref(1)
const totalPages = ref(1)
const totalCount = ref(0)
const coverFailedIds = ref({})
const arrivalStatusMap = ref({})
const bootstrapped = ref(false)
let searchTimer = null
let restoringScroll = false

const hasMore = computed(() => page.value < totalPages.value)
const canCreateOrder = computed(() => canManageOrders(getUser()))
const resultCount = computed(() => totalCount.value || orders.value.length)
const hasActiveFilters = computed(
  () => !!searchQuery.value.trim() || listStage.value !== DEFAULT_STAGE,
)
const segmentKey = computed(() => (listStage.value === 'done' ? 'done' : 'active'))

const filterOptions = computed(() => {
  const opts = [
    { value: 'active', label: t('orders.filterActiveAll') },
  ]
  STAGE_PROGRESS_KEYS.filter((k) => k !== 'done').forEach((key) => {
    opts.push({ value: key, label: t(`stages.${key}`) })
  })
  opts.push({ value: 'done', label: t('orders.tabDone') })
  return opts
})

function cacheKey() {
  const search = searchQuery.value.trim() || '_'
  return `${CACHE_KEY_PREFIX}:${listStage.value}:${search}`
}

function stageLabel(stage) {
  if (!stage) return '-'
  return t(`stages.${stage}`)
}

function customerName(item) {
  return item.customer_detail?.name || item.customer_name || '-'
}

function unreadLabel(count) {
  const n = Number(count) || 0
  if (n <= 0) return ''
  return n > 99 ? '99+' : String(n)
}

function arrivalBadge(item) {
  const status = arrivalStatusMap.value[item.order_no]
  if (!status) return null
  const missing = Number(status.partial || 0) + Number(status.pending || 0)
  if (missing === 0) return { kind: 'ready', count: 0 }
  return { kind: 'short', count: missing }
}

function arrivalBadgeText(item) {
  const badge = arrivalBadge(item)
  if (!badge) return ''
  if (badge.kind === 'ready') return t('arrival.ready')
  return t('arrival.short', { count: badge.count })
}

async function loadArrivalStatus(items, reset) {
  if (isCustomer(getUser())) {
    arrivalStatusMap.value = {}
    return
  }
  const nos = [...new Set(items.map((row) => row.order_no).filter(Boolean))]
  if (reset) arrivalStatusMap.value = {}
  if (!nos.length) return
  try {
    const res = await arrivalOrderStatusApi(nos.slice(0, 100).join(','))
    const next = res.data?.items || {}
    arrivalStatusMap.value = reset ? next : { ...arrivalStatusMap.value, ...next }
  } catch {
    /* 来料状态失败时不打断订单列表 */
  }
}

function onCoverError(id) {
  if (id == null) return
  coverFailedIds.value = { ...coverFailedIds.value, [id]: true }
}

function openDetail(item) {
  listState.saveScroll(listState.scrollTop.value)
  uni.navigateTo({ url: `/pages/order-detail/index?id=${item.id}` })
}

function openCreate() {
  uni.navigateTo({ url: '/pages/order-form/index?mode=create' })
}

function canUseCache() {
  return listStage.value === DEFAULT_STAGE && !searchQuery.value.trim()
}

function readCache() {
  if (!canUseCache()) return null
  try {
    const raw = uni.getStorageSync(cacheKey())
    if (!raw || !raw.savedAt || !Array.isArray(raw.items)) return null
    if (Date.now() - raw.savedAt > CACHE_TTL_MS) return null
    return raw
  } catch {
    return null
  }
}

function writeCache(items, count) {
  if (!canUseCache()) return
  try {
    uni.setStorageSync(cacheKey(), { savedAt: Date.now(), items, count })
  } catch {
    /* ignore */
  }
}

async function loadNotifyUnread() {
  try {
    const res = await notificationUnreadCountApi()
    syncNotifyTabBadge(res.data?.unread || 0)
  } catch {
    syncNotifyTabBadge(0)
  }
}

function onSearchConfirm() {
  searchQuery.value = listSearch.value.trim()
  listState.markDirty()
  reload(true)
}

function switchSegment(seg) {
  const next = seg === 'done' ? 'done' : 'active'
  if (listStage.value === next) return
  listStage.value = next
  listState.markDirty()
  reload(true)
}

function onFilterStage(value) {
  if (value == null || value === listStage.value) return
  listStage.value = value
  listState.markDirty()
  reload(true)
}

function clearFilters() {
  listSearch.value = ''
  searchQuery.value = ''
  listStage.value = DEFAULT_STAGE
  listState.markDirty()
  reload(true)
}

watch(listSearch, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    const next = listSearch.value.trim()
    if (next === searchQuery.value) return
    searchQuery.value = next
    listState.markDirty()
    reload(true)
  }, 300)
})

async function fetchPage(pageNum, append) {
  const params = {
    page: pageNum,
    page_size: 20,
    stage: listStage.value,
  }
  const search = searchQuery.value.trim()
  if (search) params.search = search

  const res = await orderListApi(params)
  const data = res.data || {}
  const rows = data.items || []
  const pagination = data.pagination || {}
  totalPages.value = pagination.total_pages || 1
  page.value = pagination.page || pageNum
  totalCount.value = Number(pagination.count) || (append ? totalCount.value : rows.length)
  orders.value = append ? orders.value.concat(rows) : rows
  if (!append) {
    coverFailedIds.value = {}
  }
  if (pageNum === 1 && !append) {
    writeCache(rows, totalCount.value)
  }
  await loadArrivalStatus(rows, !append)
}

async function reload(reset = true) {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (reset) {
    page.value = 1
    totalPages.value = 1
    const cached = readCache()
    if (cached && cached.items?.length) {
      orders.value = cached.items
      totalCount.value = cached.count || cached.items.length
    }
  }
  loading.value = true
  try {
    await fetchPage(1, false)
    listState.markClean()
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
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
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loadingMore.value = false
  }
}

function restoreScrollSoon() {
  const top = listState.restoreScroll()
  if (!top) return
  restoringScroll = true
  setTimeout(() => {
    uni.pageScrollTo({ scrollTop: top, duration: 0 })
    restoringScroll = false
  }, 50)
}

onShow(async () => {
  setTitle('nav.orders')
  syncTabBarLocale()
  loadNotifyUnread()

  const externalDirty = consumeOrdersListDirty()
  const needFullReload = !bootstrapped.value || listState.dirty.value || externalDirty

  if (needFullReload) {
    await reload(true)
    bootstrapped.value = true
  } else {
    restoreScrollSoon()
  }
})

onPullDownRefresh(() => {
  listState.markDirty()
  reload(true)
})

onReachBottom(() => {
  loadMore()
})

onPageScroll((e) => {
  if (restoringScroll) return
  listState.saveScroll(e.scrollTop)
})

onNavigationBarButtonTap(() => {
  uni.navigateTo({ url: '/pages/notifications/index' })
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.create-row {
  display: flex;
  justify-content: flex-end;
  margin-bottom: $rw-space-sm;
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
.segment-row {
  display: flex;
  flex-direction: column;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-md;
}
.tabs-row {
  display: flex;
  background: $rw-paper;
  border-radius: $rw-radius-control;
  overflow: hidden;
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
.segment-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $rw-space-sm;
  padding: 0 4rpx;
}
.result {
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.footer {
  text-align: center;
  padding: 40rpx;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
</style>
