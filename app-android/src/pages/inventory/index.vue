<template>
  <AppPage tab>
    <PageState v-if="isCustomerUser" :title="t('inventory.accessDenied')" />

    <template v-else>
      <view v-if="!canOperate" class="readonly-tip">{{ t('inventory.readonlyHint') }}</view>

      <view class="tools-row">
        <view class="tools-search">
          <SearchField
            v-model="searchInput"
            :placeholder="t('inventory.search')"
            :confirm-text="t('common.search')"
            @confirm="onSearchConfirm"
          />
        </view>
        <AppButton v-if="canOperate" variant="text" size="mini" @click="openCreate">
          {{ t('common.create') }}
        </AppButton>
      </view>

      <SkeletonList v-if="loading && !items.length" />
      <PageState v-else-if="!items.length" :title="t('inventory.empty')" />

      <view
        v-for="item in items"
        :key="item.id"
        class="card"
        @click="openDetail(item)"
      >
        <BusinessRow
          :title="item.product_detail?.name || '-'"
          :meta="rowMeta(item)"
          :value="item.quantity ?? 0"
          :unit="(item.quantity || 0) <= 0 ? t('inventory.zeroStock') : ''"
        >
          <template #leading>
            <image
              v-if="item.image_url"
              class="thumb"
              :src="item.image_url"
              mode="aspectFill"
            />
            <view v-else class="thumb placeholder" />
          </template>
        </BusinessRow>
      </view>

      <view v-if="loadingMore" class="footer">{{ t('common.loadingMore') }}</view>
      <view v-else-if="!hasMore && items.length" class="footer">{{ t('common.noMore') }}</view>
    </template>
  </AppPage>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { inventoryListApi } from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import BusinessRow from '../../components/app/BusinessRow.vue'
import PageState from '../../components/app/PageState.vue'
import SearchField from '../../components/app/SearchField.vue'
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

function rowMeta(item) {
  const code = item.product_detail?.code || '-'
  const model = item.model_no || '-'
  const shelf = item.shelf_location || '-'
  return `${code} · ${model} · ${t('inventory.shelf')} ${shelf}`
}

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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.readonly-tip {
  background: $rw-warn-bg;
  color: $rw-warn;
  font-size: $rw-font-chip;
  padding: $rw-space-lg;
  border-radius: $rw-radius-control;
  margin-bottom: $rw-space-md;
  line-height: 1.5;
}
.tools-row {
  display: flex;
  align-items: flex-start;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-md;
}
.tools-search {
  flex: 1;
  min-width: 0;
}
.tools-search :deep(.search-field) {
  margin-bottom: 0;
}
.card {
  margin-bottom: $rw-space-md;
  border-radius: $rw-radius-card;
  overflow: hidden;
  background: $rw-paper;
}
.card :deep(.row) {
  padding: $rw-space-md $rw-space-lg;
}
.thumb {
  width: 96rpx;
  height: 96rpx;
  border-radius: $rw-radius-control;
  background: $rw-secondary-bg;
  display: block;
}
.thumb.placeholder {
  background: $rw-secondary-bg;
}
.footer {
  text-align: center;
  padding: 32rpx;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
</style>
