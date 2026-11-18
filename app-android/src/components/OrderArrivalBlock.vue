<template>
  <view class="block">
    <view class="head">
      <text class="title">{{ t('arrival.blockTitle') }}</text>
      <text class="link" @click="openArrivals">{{ t('arrival.viewInArrivals') }}</text>
    </view>
    <view v-if="loading" class="muted">{{ t('common.loading') }}</view>
    <view v-if="!loading && !status" class="muted">{{ t('arrival.noneForOrder') }}</view>
    <view v-if="!loading && status">
      <view class="bar">
        <view class="bar-fill" :style="barStyle"></view>
      </view>
      <text class="progress">{{ progressText }}</text>
      <view v-for="row in lines" :key="row.id" class="line" :class="{ changed: row.is_changed }">
        <text class="name">{{ row.part_name || '—' }}</text>
        <text v-if="row.specification" class="muted">{{ row.specification }}</text>
        <view class="qty-line">
          <text>{{ t('arrival.orderQty') }} {{ cell(row, 'order_qty') }}</text>
          <text v-if="oldText(row, 'order_qty')" class="old">{{ oldText(row, 'order_qty') }}</text>
        </view>
        <view class="qty-line">
          <text>{{ t('arrival.deliveredQty') }} {{ cell(row, 'delivered_qty') }}</text>
          <text v-if="oldText(row, 'delivered_qty')" class="old">{{ oldText(row, 'delivered_qty') }}</text>
        </view>
        <text class="muted">{{ row.plan_date || '—' }} · {{ row.supplier || '—' }} · {{ statusLabel(row.status) }}</text>
      </view>
      <text v-if="linesTotal > lines.length" class="muted">{{ t('arrival.linesCapped') }}</text>
    </view>
  </view>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { arrivalListApi, arrivalOrderStatusApi } from '../api/index.js'
import { arrivalCellText, arrivalOldText } from '../utils/formatArrivalAmount.js'

const props = defineProps({
  orderNo: { type: String, default: '' },
})

const { t } = useI18n()
const loading = ref(false)
const status = ref(null)
const lines = ref([])
const linesTotal = ref(0)

const progressPercent = computed(() => {
  if (!status.value?.total) return 0
  return Math.round((status.value.complete / status.value.total) * 100)
})

const barStyle = computed(() => `width: ${progressPercent.value}%;`)

const progressText = computed(() => {
  if (!status.value) return ''
  const item = status.value
  return [
    t('arrival.progress', { complete: item.complete, total: item.total }),
    t('arrival.partialCount', { count: item.partial }),
    t('arrival.pendingCount', { count: item.pending }),
  ].join(' · ')
})

function cell(row, field) {
  return arrivalCellText(row, field)
}

function oldText(row, field) {
  return arrivalOldText(row, field)
}

function statusLabel(value) {
  if (value === 'complete') return t('arrival.statusComplete')
  if (value === 'partial') return t('arrival.statusPartial')
  return t('arrival.statusPending')
}

function openArrivals() {
  try {
    uni.setStorageSync('arrival:pendingOpen', {
      view: 'orders',
      search: props.orderNo || '',
    })
  } catch {
    /* ignore */
  }
  uni.switchTab({ url: '/pages/arrivals/index' })
}

async function load() {
  const orderNo = (props.orderNo || '').trim()
  status.value = null
  lines.value = []
  linesTotal.value = 0
  if (!orderNo) return
  loading.value = true
  try {
    const [statusRes, listRes] = await Promise.all([
      arrivalOrderStatusApi(orderNo),
      arrivalListApi({ order_no: orderNo, page_size: 100 }),
    ])
    status.value = statusRes.data?.items?.[orderNo] || null
    lines.value = listRes.data?.items || []
    linesTotal.value = listRes.data?.pagination?.count || lines.value.length
  } catch {
    status.value = null
    lines.value = []
  } finally {
    loading.value = false
  }
}

watch(() => props.orderNo, load, { immediate: true })
</script>

<style scoped>
.block {
  background: #fff;
  border-radius: 14rpx;
  padding: 20rpx;
  margin-bottom: 20rpx;
}
.head { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; }
.title { font-size: 30rpx; font-weight: 600; color: #1a3a4a; }
.link { font-size: 24rpx; color: #1a6f8a; }
.bar { height: 8rpx; background: #e6eef2; border-radius: 8rpx; margin-top: 16rpx; overflow: hidden; }
.bar-fill { height: 8rpx; background: #1a7a45; }
.progress { display: block; margin: 8rpx 0 12rpx; font-size: 24rpx; color: #334; }
.qty-line { display: flex; gap: 12rpx; margin-top: 4rpx; font-size: 24rpx; color: #334; }
.line { padding: 12rpx 0; border-top: 1px solid #eef2f5; }
.line.changed { background: #f4faf6; }
.name { display: block; font-size: 26rpx; color: #222; }
.muted { display: block; font-size: 22rpx; color: #7a8a94; margin-top: 4rpx; }
.old { color: #98a; text-decoration: line-through; }
</style>
