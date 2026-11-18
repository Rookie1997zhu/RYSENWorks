<template>
  <AppPage>
    <view v-if="loading && !customer" class="empty">{{ t('common.loading') }}</view>
    <view v-else-if="loadError" class="pad">
      <PageState
        :title="t('common.loadFailed')"
        :message="loadError"
        :retry-label="t('common.retry')"
        @retry="load"
      />
    </view>
    <template v-else-if="customer">
      <view class="card">
        <text class="title">{{ displayName(customer) }}</text>
        <view class="row"><text class="label">{{ t('customers.nameKo') }}</text><text class="value">{{ customer.name_ko || '—' }}</text></view>
        <view class="row"><text class="label">{{ t('customers.nameEn') }}</text><text class="value">{{ customer.name_en || '—' }}</text></view>
        <view class="row"><text class="label">{{ t('customers.contact') }}</text><text class="value">{{ customer.contact || '—' }}</text></view>
        <view class="row"><text class="label">{{ t('customers.phone') }}</text><text class="value">{{ customer.phone || '—' }}</text></view>
        <view class="row"><text class="label">{{ t('customers.postalCode') }}</text><text class="value">{{ customer.postal_code || '—' }}</text></view>
        <view class="row block">
          <text class="label">{{ t('customers.addressKo') }}</text>
          <text class="value">{{ customer.address_ko || customer.address || '—' }}</text>
        </view>
        <view class="row block">
          <text class="label">{{ t('customers.addressEn') }}</text>
          <text class="value">{{ customer.address_en || '—' }}</text>
        </view>
      </view>

      <view class="section">
        <text class="section-title">{{ t('customers.endCustomers') }}</text>
        <PageState
          v-if="!endCustomers.length"
          :title="t('customers.endCustomerEmpty')"
        />
        <view v-for="ec in endCustomers" :key="ec.id || ec.name" class="card ec">
          <text class="ec-name">{{ displayName(ec) }}</text>
          <text class="meta">{{ ec.contact || '—' }} · {{ ec.phone || '—' }}</text>
          <text class="meta">{{ ec.address_ko || ec.address_en || ec.address || '—' }}</text>
          <text v-if="ec.postal_code" class="meta">{{ t('customers.postalCode') }}: {{ ec.postal_code }}</text>
        </view>
      </view>
    </template>
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { customerListApi } from '../../api/index.js'
import AppPage from '../../components/app/AppPage.vue'
import PageState from '../../components/app/PageState.vue'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { getCustomerCache } from '../../utils/customerCache.js'
import { isCustomer } from '../../utils/permissions.js'

const { t } = useI18n()

const customerId = ref(0)
const customer = ref(null)
const loading = ref(false)
const loadError = ref('')

const endCustomers = computed(() =>
  Array.isArray(customer.value?.end_customers) ? customer.value.end_customers : [],
)

function displayName(item) {
  return item?.display_name || item?.name || item?.name_en || item?.name_ko || '—'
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

async function fetchById(id) {
  const cached = getCustomerCache(id)
  if (cached) return cached

  const res = await customerListApi({ page: 1, page_size: 50, search: String(id) })
  const rows = res.data?.items || []
  const hit = rows.find((row) => Number(row.id) === Number(id))
  if (hit) return hit

  // 回退：多页扫描前几页（只读浏览兜底，避免无 retrieve）
  let page = 1
  let totalPages = 1
  while (page <= totalPages && page <= 5) {
    const pageRes = await customerListApi({ page, page_size: 50 })
    const data = pageRes.data || {}
    const items = data.items || []
    const found = items.find((row) => Number(row.id) === Number(id))
    if (found) return found
    totalPages = data.pagination?.total_pages || 1
    page += 1
  }
  return null
}

async function load() {
  if (!guardAccess()) return
  if (!customerId.value) {
    loadError.value = t('common.loadFailed')
    return
  }
  loading.value = true
  loadError.value = ''
  try {
    const data = await fetchById(customerId.value)
    if (!data) {
      loadError.value = t('customers.notFound')
      customer.value = null
      return
    }
    customer.value = data
    setNavTitle('customers.detailTitle')
  } catch (err) {
    loadError.value = err?.message || t('common.loadFailed')
  } finally {
    loading.value = false
  }
}

onLoad((query) => {
  customerId.value = Number(query.id) || 0
  setNavTitle('customers.detailTitle')
  load()
})
</script>

<style scoped>
.pad {
  padding: 24rpx;
}
.card {
  margin: 20rpx;
  padding: 24rpx;
  background: #fff;
  border-radius: 12rpx;
}
.title {
  display: block;
  font-size: 32rpx;
  font-weight: 700;
  color: #1a3a4a;
  margin-bottom: 16rpx;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 20rpx;
  padding: 18rpx 0;
  border-bottom: 1px solid #eef2f5;
}
.row.block {
  flex-direction: column;
}
.row:last-child {
  border-bottom: none;
}
.label {
  font-size: 24rpx;
  color: #7a8a94;
  flex-shrink: 0;
}
.value {
  font-size: 26rpx;
  color: #1a3a4a;
  text-align: right;
  word-break: break-all;
}
.row.block .value {
  text-align: left;
  margin-top: 8rpx;
}
.section {
  padding: 0 0 24rpx;
}
.section-title {
  display: block;
  margin: 8rpx 20rpx 0;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.ec-name {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.meta {
  display: block;
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #889;
}
.empty {
  text-align: center;
  padding: 48rpx;
  color: #889;
}
</style>
