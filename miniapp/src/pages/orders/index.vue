<template>
  <view class="page">
    <view class="toolbar">
      <text class="user">{{ userLabel }}</text>
      <view class="toolbar-actions">
        <text class="lang" @click="onToggleLang">{{ locale === 'ko-KR' ? t('common.langZh') : t('common.langKo') }}</text>
      </view>
    </view>

    <view class="tabs-row">
      <view
        class="tab"
        :class="{ active: listTab === 'active' }"
        @click="listTab = 'active'"
      >
        {{ t('orders.tabActive') }}
      </view>
      <view
        class="tab"
        :class="{ active: listTab === 'done' }"
        @click="listTab = 'done'"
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
        @confirm="onSearch"
      />
      <button class="search-btn" size="mini" @click="onSearch">{{ t('common.search') }}</button>
    </view>

    <view v-if="loading && !orders.length" class="empty">{{ t('common.loading') }}</view>
    <view v-else-if="!filteredOrders.length" class="empty">{{ t('orders.empty') }}</view>

    <view
      v-for="item in filteredOrders"
      :key="item.id"
      class="row"
      @click="openDetail(item)"
    >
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
      <text class="stage">{{ stageLabel(item.current_stage) }}</text>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onPullDownRefresh, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { orderListApi, notificationUnreadCountApi } from '../../api/index.js'
import { setNavTitle, syncTabBarLocale, toggleLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { syncNotifyTabBadge } from '../../utils/tabBar.js'

const { t, locale } = useI18n()

const orders = ref([])
const listTab = ref('active')
const listSearch = ref('')
const listSearchQuery = ref('')
const loading = ref(false)

const userLabel = computed(() => {
  const u = getUser()
  if (!u) return ''
  const roleKey = u.role ? `roles.${u.role}` : ''
  const roleText = roleKey ? t(roleKey) : u.role || ''
  return `${u.username} · ${roleText}`
})

const filteredOrders = computed(() => {
  let rows = orders.value
  if (listTab.value === 'done') {
    rows = rows.filter((o) => o.current_stage === 'done')
  } else {
    rows = rows.filter((o) => o.current_stage !== 'done')
  }
  const q = listSearchQuery.value.trim().toLowerCase()
  if (!q) return rows
  return rows.filter((o) => {
    const orderNo = (o.order_no || '').toLowerCase()
    const name = (o.name || '').toLowerCase()
    const customer = (o.customer_detail?.name || '').toLowerCase()
    const stage = stageLabel(o.current_stage).toLowerCase()
    return orderNo.includes(q) || name.includes(q) || customer.includes(q) || stage.includes(q)
  })
})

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

function openDetail(item) {
  uni.navigateTo({ url: `/pages/order-detail/index?id=${item.id}` })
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

function onSearch() {
  listSearchQuery.value = listSearch.value
}

async function reload() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  loading.value = true
  try {
    const res = await orderListApi({ page_size: 100 })
    const data = res.data || {}
    orders.value = data.items || (Array.isArray(data) ? data : [])
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
    uni.stopPullDownRefresh()
  }
}

onShow(() => {
  setNavTitle('nav.orders')
  syncTabBarLocale()
  reload()
  loadNotifyUnread()
})

onPullDownRefresh(() => {
  reload()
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
  padding: 28rpx;
  margin-bottom: 20rpx;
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
  margin-top: 12rpx;
  font-size: 28rpx;
  color: #222;
}
.meta {
  display: flex;
  justify-content: space-between;
  margin-top: 12rpx;
  font-size: 24rpx;
  color: #7a8a94;
}
.stage {
  display: inline-block;
  margin-top: 16rpx;
  font-size: 24rpx;
  color: #2a6f7a;
  background: #e8f3f5;
  padding: 6rpx 16rpx;
  border-radius: 8rpx;
}
.empty {
  text-align: center;
  padding: 40rpx;
  color: #889;
  font-size: 28rpx;
}
</style>
