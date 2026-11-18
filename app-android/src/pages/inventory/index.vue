<template>
  <view class="page">
    <view v-if="isCustomerUser" class="access-denied">
      <text>{{ t('inventory.accessDenied') }}</text>
    </view>

    <template v-else>
    <view v-if="!canOperate" class="readonly-tip">{{ t('inventory.readonlyHint') }}</view>

    <view class="search-row">
      <input
        class="search-input"
        v-model="searchInput"
        :placeholder="t('inventory.search')"
        confirm-type="search"
        @confirm="onSearchConfirm"
      />
      <button class="search-btn" size="mini" @click="onSearchConfirm">{{ t('common.search') }}</button>
      <button
        v-if="canOperate"
        class="search-btn create-btn"
        size="mini"
        @click="openCreate"
      >
        {{ t('common.create') }}
      </button>
    </view>

    <SkeletonList v-if="loading && !items.length" />
    <view v-else-if="!items.length" class="empty">{{ t('inventory.empty') }}</view>

    <view
      v-for="item in items"
      :key="item.id"
      class="card"
      @click="openDetail(item)"
    >
      <image
        v-if="item.image_url"
        class="thumb"
        :src="item.image_url"
        mode="aspectFill"
      />
      <view v-else class="thumb placeholder" />
      <view class="info">
        <text class="code">{{ item.product_detail?.code || '-' }}</text>
        <text class="name">{{ item.product_detail?.name || '-' }}</text>
        <view class="meta">
          <text>{{ t('inventory.modelNo') }}: {{ item.model_no || '-' }}</text>
          <text class="qty" :class="{ zero: (item.quantity || 0) <= 0 }">
            {{ t('inventory.quantity') }}: {{ item.quantity ?? 0 }}
          </text>
        </view>
        <view class="meta">
          <text>{{ t('inventory.shelf') }}: {{ item.shelf_location || '-' }}</text>
        </view>
        <text class="supplier">{{ t('inventory.supplier') }}: {{ item.supplier_name || '-' }}</text>
      </view>
    </view>

    <view v-if="loadingMore" class="footer">{{ t('common.loadingMore') }}</view>
    <view v-else-if="!hasMore && items.length" class="footer">{{ t('common.noMore') }}</view>
    </template>
  </view>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { inventoryListApi } from '../../api/index.js'
import SkeletonList from '../../components/SkeletonList.vue'
import { setNavTitle, syncTabBarLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { canOperateInventory, isCustomer } from '../../utils/permissions.js'

const { t } = useI18n()

const items = ref([])
const loading = ref(false)
const loadingMore = ref(false)
const page = ref(1)
const totalPages = ref(1)
const searchInput = ref('')
const searchQuery = ref('')
let searchTimer = null

const canOperate = computed(() => canOperateInventory(getUser()))
const isCustomerUser = computed(() => isCustomer(getUser()))
const hasMore = computed(() => page.value < totalPages.value)

function openDetail(item) {
  const productId = item.product || item.product_detail?.id
  uni.navigateTo({
    url: `/pages/inventory-detail/index?id=${item.id}&productId=${productId || ''}`,
  })
}

function openCreate() {
  uni.navigateTo({ url: '/pages/inventory-form/index?mode=create' })
}

function onSearchConfirm() {
  searchQuery.value = searchInput.value.trim()
  reload(true)
}

watch(searchInput, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    const next = searchInput.value.trim()
    if (next === searchQuery.value) return
    searchQuery.value = next
    reload(true)
  }, 300)
})

async function fetchPage(pageNum, append) {
  const params = {
    page: pageNum,
    page_size: 20,
  }
  const search = searchQuery.value.trim()
  if (search) params.search = search

  const res = await inventoryListApi(params)
  const data = res.data || {}
  const rows = data.items || []
  const pagination = data.pagination || {}
  totalPages.value = pagination.total_pages || 1
  page.value = pagination.page || pageNum
  items.value = append ? items.value.concat(rows) : rows
}

async function reload(reset = true) {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (isCustomerUser.value) {
    items.value = []
    loading.value = false
    uni.stopPullDownRefresh()
    return
  }
  if (reset) {
    page.value = 1
    totalPages.value = 1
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
  setNavTitle('nav.inventory')
  syncTabBarLocale()
  reload(true)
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
.access-denied {
  text-align: center;
  padding: 80rpx 32rpx;
  color: #889;
  font-size: 28rpx;
}
.readonly-tip {
  background: #fff7e6;
  color: #8a6d3b;
  font-size: 24rpx;
  padding: 20rpx 24rpx;
  border-radius: 12rpx;
  margin-bottom: 16rpx;
  line-height: 1.5;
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
.create-btn {
  background: #2a6f7a !important;
}
.card {
  display: flex;
  gap: 20rpx;
  background: #fff;
  border-radius: 14rpx;
  padding: 24rpx;
  margin-bottom: 20rpx;
}
.thumb {
  width: 120rpx;
  height: 120rpx;
  border-radius: 12rpx;
  flex-shrink: 0;
  background: #eef2f5;
}
.thumb.placeholder {
  background: #eef2f5;
}
.info {
  flex: 1;
  min-width: 0;
}
.code {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.name {
  display: block;
  margin-top: 8rpx;
  font-size: 28rpx;
  color: #222;
}
.meta {
  display: flex;
  justify-content: space-between;
  gap: 12rpx;
  margin-top: 10rpx;
  font-size: 24rpx;
  color: #7a8a94;
}
.qty.zero {
  color: #c45c4a;
  font-weight: 600;
}
.supplier {
  display: block;
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #889;
}
.empty,
.footer {
  text-align: center;
  padding: 32rpx;
  color: #889;
  font-size: 26rpx;
}
</style>
