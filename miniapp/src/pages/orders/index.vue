<template>
  <view class="page">
    <view class="toolbar">
      <text class="user">{{ userLabel }}</text>
      <view class="toolbar-actions">
        <text
          v-if="canCreateOrder"
          class="create-link"
          @click="openCreate"
        >{{ t('common.create') }}</text>
        <text class="lang" @click="onToggleLang">{{ locale === 'ko-KR' ? t('common.langZh') : t('common.langKo') }}</text>
      </view>
    </view>

    <view class="tabs-row">
      <view
        class="tab"
        :class="{ active: listTab === 'active' }"
        @click="switchTab('active')"
      >
        {{ t('orders.tabActive') }}
      </view>
      <view
        class="tab"
        :class="{ active: listTab === 'done' }"
        @click="switchTab('done')"
      >
        {{ t('orders.tabDone') }}
      </view>
    </view>

    <view class="search-row">
      <input
        class="search-input"
        v-model="listSearch"
        :placeholder="t('orders.searchPlaceholder')"
        confirm-type="search"
        @confirm="onSearchConfirm"
      />
      <button class="search-btn" size="mini" @click="onSearchConfirm">{{ t('common.search') }}</button>
    </view>

    <SkeletonList v-if="loading && !orders.length" />
    <view v-else-if="!orders.length" class="empty">{{ t('orders.empty') }}</view>

    <view
      v-for="item in orders"
      :key="item.id"
      class="row"
      @click="openDetail(item)"
    >
      <view class="row-body">
        <view class="cover-wrap">
          <image
            v-if="item.cover_image_url && !coverFailedIds[item.id]"
            class="cover-img"
            :src="item.cover_image_url"
            mode="aspectFill"
            @error="onCoverError(item.id)"
          />
          <view v-else class="cover-placeholder">
            <text>{{ t('orders.noCover') }}</text>
          </view>
        </view>
        <view class="row-info">
          <view class="row-top">
            <text class="order-no">{{ item.order_no || '-' }}</text>
            <view v-if="(item.unread_count || 0) > 0" class="badge">
              {{ unreadLabel(item.unread_count) }}
            </view>
          </view>
          <text class="name">{{ item.name || t('orders.unnamed') }}</text>
          <view class="meta">
            <text>{{ customerName(item) }}</text>
            <text>{{ item.delivery_date || t('orders.noDelivery') }}</text>
          </view>
          <view class="stage-row">
            <text class="stage">{{ stageLabel(item.current_stage) }}</text>
            <text
              v-if="arrivalBadge(item)"
              class="arrival-badge"
              :class="arrivalBadge(item).kind"
            >{{ arrivalBadgeText(item) }}</text>
          </view>
        </view>
      </view>
    </view>

    <view v-if="loadingMore" class="footer">{{ t('common.loadingMore') }}</view>
    <view v-else-if="!hasMore && orders.length" class="footer">{{ t('common.noMore') }}</view>
  </view>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { arrivalOrderStatusApi, notificationUnreadCountApi, orderListApi } from '../../api/index.js'
import SkeletonList from '../../components/SkeletonList.vue'
import { setNavTitle, syncTabBarLocale, toggleLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { syncNotifyTabBadge } from '../../utils/tabBar.js'
import { maybeAutoSubscribeOnOrders } from '../../utils/subscribe.js'
import { canManageOrders, isCustomer } from '../../utils/permissions.js'

const CACHE_KEY = 'cache:orders:page1'
const CACHE_TTL_MS = 5 * 60 * 1000

const { t, locale } = useI18n()

const orders = ref([])
const listTab = ref('active')
const listSearch = ref('')
const searchQuery = ref('')
const loading = ref(false)
const loadingMore = ref(false)
const page = ref(1)
const totalPages = ref(1)
const coverFailedIds = ref({})
const arrivalStatusMap = ref({})
let searchTimer = null

const userLabel = computed(() => {
  const u = getUser()
  if (!u) return ''
  const roleKey = u.role ? `roles.${u.role}` : ''
  const roleText = roleKey ? t(roleKey) : u.role || ''
  return `${u.username} · ${roleText}`
})

const hasMore = computed(() => page.value < totalPages.value)
const canCreateOrder = computed(() => canManageOrders(getUser()))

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
  uni.navigateTo({ url: `/pages/order-detail/index?id=${item.id}` })
}

function openCreate() {
  uni.navigateTo({ url: '/pages/order-form/index?mode=create' })
}

function canUseCache() {
  return listTab.value === 'active' && !searchQuery.value.trim()
}

function readCache() {
  if (!canUseCache()) return null
  try {
    const raw = uni.getStorageSync(CACHE_KEY)
    if (!raw || !raw.savedAt || !Array.isArray(raw.items)) return null
    if (Date.now() - raw.savedAt > CACHE_TTL_MS) return null
    return raw.items
  } catch {
    return null
  }
}

function writeCache(items) {
  if (!canUseCache()) return
  try {
    uni.setStorageSync(CACHE_KEY, { savedAt: Date.now(), items })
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

function onToggleLang() {
  toggleLocale()
  setNavTitle('nav.orders')
}

function onSearchConfirm() {
  searchQuery.value = listSearch.value.trim()
  reload(true)
}

function switchTab(tab) {
  if (listTab.value === tab) return
  listTab.value = tab
  reload(true)
}

watch(listSearch, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    const next = listSearch.value.trim()
    if (next === searchQuery.value) return
    searchQuery.value = next
    reload(true)
  }, 300)
})

async function fetchPage(pageNum, append) {
  const params = {
    page: pageNum,
    page_size: 20,
    stage: listTab.value,
  }
  const search = searchQuery.value.trim()
  if (search) params.search = search

  const res = await orderListApi(params)
  const data = res.data || {}
  const rows = data.items || []
  const pagination = data.pagination || {}
  totalPages.value = pagination.total_pages || 1
  page.value = pagination.page || pageNum
  orders.value = append ? orders.value.concat(rows) : rows
  if (!append) {
    coverFailedIds.value = {}
  }
  if (pageNum === 1 && !append) {
    writeCache(rows)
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
    if (cached && cached.length) {
      orders.value = cached
    }
  }
  loading.value = true
  try {
    await fetchPage(1, false)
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

onShow(() => {
  setNavTitle('nav.orders')
  syncTabBarLocale()
  reload(true)
  loadNotifyUnread()
  maybeAutoSubscribeOnOrders()
})

onPullDownRefresh(() => {
  reload(true)
})

onReachBottom(() => {
  loadMore()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx 28rpx calc(120rpx + env(safe-area-inset-bottom));
  background: #f4f6f8;
  box-sizing: border-box;
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20rpx;
}
.user {
  font-size: 26rpx;
  color: #5a6f7a;
}
.toolbar-actions {
  display: flex;
  gap: 24rpx;
  align-items: center;
}
.lang {
  font-size: 26rpx;
  color: #1a3a4a;
}
.create-link {
  font-size: 26rpx;
  color: #1a6f8a;
  font-weight: 600;
}
.tabs-row {
  display: flex;
  background: #fff;
  border-radius: 12rpx;
  overflow: hidden;
  margin-bottom: 16rpx;
}
.tab {
  flex: 1;
  text-align: center;
  padding: 22rpx 0;
  font-size: 28rpx;
  color: #667;
}
.tab.active {
  color: #1a3a4a;
  font-weight: 600;
  border-bottom: 4rpx solid #1a3a4a;
}
.search-row {
  display: flex;
  gap: 12rpx;
  align-items: center;
  margin-bottom: 20rpx;
}
.search-input {
  flex: 1;
  height: 72rpx;
  padding: 0 20rpx;
  background: #fff;
  border-radius: 12rpx;
  font-size: 26rpx;
}
.search-btn {
  background: #1a3a4a !important;
  color: #fff !important;
}
.row {
  background: #fff;
  border-radius: 14rpx;
  padding: 20rpx;
  margin-bottom: 20rpx;
}
.row-body {
  display: flex;
  gap: 20rpx;
  align-items: stretch;
}
.cover-wrap {
  width: 140rpx;
  height: 140rpx;
  flex-shrink: 0;
  border-radius: 12rpx;
  overflow: hidden;
  background: #eef3f6;
}
.cover-img {
  width: 140rpx;
  height: 140rpx;
  display: block;
}
.cover-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 8rpx;
  box-sizing: border-box;
  text-align: center;
  font-size: 20rpx;
  color: #889;
  line-height: 1.3;
}
.row-info {
  flex: 1;
  min-width: 0;
}
.row-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.order-no {
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.badge {
  min-width: 36rpx;
  padding: 0 10rpx;
  height: 36rpx;
  line-height: 36rpx;
  text-align: center;
  background: #c45c4a;
  color: #fff;
  border-radius: 18rpx;
  font-size: 22rpx;
}
.name {
  display: block;
  margin-top: 8rpx;
  font-size: 28rpx;
  color: #222;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.meta {
  display: flex;
  justify-content: space-between;
  gap: 12rpx;
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #7a8a94;
}
.stage-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
  margin-top: 12rpx;
}
.stage {
  display: inline-block;
  font-size: 24rpx;
  color: #2a6f7a;
  background: #e8f3f5;
  padding: 6rpx 16rpx;
  border-radius: 8rpx;
}
.arrival-badge {
  display: inline-block;
  font-size: 24rpx;
  padding: 6rpx 16rpx;
  border-radius: 8rpx;
}
.arrival-badge.ready {
  color: #1a7a45;
  background: #e5f6ec;
}
.arrival-badge.short {
  color: #a15c07;
  background: #fff3e0;
}
.empty,
.footer {
  text-align: center;
  padding: 40rpx;
  color: #889;
  font-size: 28rpx;
}
</style>
