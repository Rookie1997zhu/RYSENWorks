<template>
  <AppPage>
    <view class="search-bar">
      <input
        v-model="searchInput"
        class="search-input"
        :placeholder="t('customers.search')"
        confirm-type="search"
        @confirm="onSearchConfirm"
      />
    </view>

    <view v-if="bootError" class="pad">
      <PageState
        :title="t('common.loadFailed')"
        :message="bootError"
        :retry-label="t('common.retry')"
        @retry="reload"
      />
    </view>

    <template v-else>
      <view v-if="loading && !items.length" class="empty">{{ t('common.loading') }}</view>
      <PageState
        v-else-if="!items.length"
        :title="t('customers.empty')"
        :message="t('customers.listHint')"
      />
      <view
        v-for="item in items"
        :key="item.id"
        class="card"
        @click="openDetail(item)"
      >
        <view class="top">
          <text class="name">{{ displayName(item) }}</text>
          <text class="count">{{ t('customers.endCustomerCount', { count: endCount(item) }) }}</text>
        </view>
        <text class="meta">{{ item.contact || '—' }} · {{ item.phone || '—' }}</text>
      </view>
      <view v-if="loadingMore" class="footer">{{ t('common.loadingMore') }}</view>
      <view v-else-if="items.length && !hasMore" class="footer">{{ t('common.noMore') }}</view>
    </template>
  </AppPage>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { onLoad, onPullDownRefresh, onReachBottom } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { customerListApi } from '../../api/index.js'
import AppPage from '../../components/app/AppPage.vue'
import PageState from '../../components/app/PageState.vue'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { setCustomerCache } from '../../utils/customerCache.js'
import { isCustomer } from '../../utils/permissions.js'

const { t } = useI18n()
const PAGE_SIZE = 20

const searchInput = ref('')
const searchQuery = ref('')
const items = ref([])
const page = ref(1)
const totalPages = ref(1)
const loading = ref(false)
const loadingMore = ref(false)
const bootError = ref('')
let searchTimer = null

const hasMore = computed(() => page.value < totalPages.value)

function displayName(item) {
  return item?.display_name || item?.name || item?.name_en || item?.name_ko || '—'
}

function endCount(item) {
  return Array.isArray(item?.end_customers) ? item.end_customers.length : 0
}

function guardAccess() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return false
  }
  if (isCustomer(getUser())) {
    uni.showToast({ title: t('common.noPermission'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
    return false
  }
  return true
}

function openDetail(item) {
  setCustomerCache(item)
  uni.navigateTo({ url: `/pages/customer-detail/index?id=${item.id}` })
}

async function fetchPage(pageNum, append) {
  const params = { page: pageNum, page_size: PAGE_SIZE }
  const search = searchQuery.value.trim()
  if (search) params.search = search
  const res = await customerListApi(params)
  const data = res.data || {}
  const rows = data.items || []
  const pagination = data.pagination || {}
  totalPages.value = pagination.total_pages || 1
  page.value = pagination.page || pageNum
  items.value = append ? items.value.concat(rows) : rows
}

async function reload() {
  if (!guardAccess()) return
  loading.value = true
  bootError.value = ''
  page.value = 1
  totalPages.value = 1
  try {
    await fetchPage(1, false)
  } catch (err) {
    bootError.value = err?.message || t('common.loadFailed')
  } finally {
    loading.value = false
    try {
      uni.stopPullDownRefresh()
    } catch {
      /* ignore */
    }
  }
}

async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  loadingMore.value = true
  try {
    await fetchPage(page.value + 1, true)
  } catch (err) {
    uni.showToast({ title: err?.message || t('common.loadFailed'), icon: 'none' })
  } finally {
    loadingMore.value = false
  }
}

function onSearchConfirm() {
  searchQuery.value = searchInput.value.trim()
  reload()
}

watch(searchInput, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    const next = searchInput.value.trim()
    if (next === searchQuery.value) return
    searchQuery.value = next
    reload()
  }, 300)
})

onLoad(() => {
  setNavTitle('customers.title')
  reload()
})

onPullDownRefresh(() => {
  reload()
})

onReachBottom(() => {
  loadMore()
})
</script>

<style scoped>
.search-bar {
  padding: 20rpx 20rpx 0;
}
.search-input {
  height: 76rpx;
  line-height: 76rpx;
  padding: 0 24rpx;
  background: #fff;
  border-radius: 12rpx;
  font-size: 28rpx;
  color: #1a3a4a;
}
.pad {
  padding: 24rpx;
}
.card {
  margin: 16rpx 20rpx 0;
  padding: 24rpx;
  background: #fff;
  border-radius: 12rpx;
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16rpx;
}
.name {
  flex: 1;
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.count {
  font-size: 22rpx;
  color: #126b62;
  flex-shrink: 0;
}
.meta {
  display: block;
  margin-top: 10rpx;
  font-size: 24rpx;
  color: #889;
}
.empty,
.footer {
  text-align: center;
  padding: 28rpx;
  color: #889;
  font-size: 26rpx;
}
</style>
