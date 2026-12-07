<template>
  <view class="block">
    <view class="head">
      <text class="title">{{ t('arrival.blockTitle') }}</text>
      <text class="link" @click="openArrivals">{{ t('arrival.viewAll') }}</text>
    </view>
    <view v-if="loading" class="muted">{{ t('common.loading') }}</view>
    <view v-else-if="!status" class="muted">{{ t('arrival.noneForOrder') }}</view>
    <view v-else>
      <view class="bar">
        <view class="bar-fill" :style="barStyle"></view>
      </view>
      <text class="progress">{{ progressText }}</text>
      <view v-if="previewLines.length" class="preview">
        <text class="preview-title">{{ t('arrival.recentChanges') }}</text>
        <view v-for="row in previewLines" :key="row.id" class="line" :class="{ changed: row.is_changed }">
          <text class="name">{{ row.part_name || '—' }}</text>
          <view class="qty-line">
            <text>{{ t('arrival.orderQty') }} {{ cell(row, 'order_qty') }}</text>
            <text>{{ t('arrival.deliveredQty') }} {{ cell(row, 'delivered_qty') }}</text>
          </view>
          <text class="muted">{{ statusLabel(row.status) }}</text>
        </view>
      </view>
      <text v-if="linesTotal > previewLines.length" class="more-hint">
        {{ t('arrival.moreLines', { count: linesTotal }) }}
      </text>
    </view>
  </view>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { arrivalListApi, arrivalOrderStatusApi } from '../api/index.js'
import { arrivalCellText } from '../utils/formatArrivalAmount.js'

const PREVIEW_LIMIT = 3

const props = defineProps({
  orderNo: { type: String, default: '' },
})

const { t } = useI18n()
const loading = ref(false)
const status = ref(null)
const previewLines = ref([])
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

function statusLabel(value) {
  if (value === 'complete') return t('arrival.statusComplete')
  if (value === 'partial') return t('arrival.statusPartial')
  return t('arrival.statusPending')
}

function pickPreview(items) {
  const list = Array.isArray(items) ? items : []
  const changed = list.filter((row) => row.is_changed)
  const pool = changed.length ? changed : list
  return pool.slice(0, PREVIEW_LIMIT)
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
  previewLines.value = []
  linesTotal.value = 0
  if (!orderNo) return
  loading.value = true
  try {
    const statusRes = await arrivalOrderStatusApi(orderNo)
    status.value = statusRes.data?.items?.[orderNo] || null

    // 仅取少量行做「关键变化」预览；总数以 status / pagination 为准，禁止用已加载行冒充全量
    const listRes = await arrivalListApi({
      order_no: orderNo,
      page_size: PREVIEW_LIMIT * 4,
      page: 1,
    })
    const items = listRes.data?.items || []
    const count = Number(listRes.data?.pagination?.count)
    linesTotal.value = Number.isFinite(count)
      ? count
      : (status.value?.total != null ? Number(status.value.total) : items.length)
    previewLines.value = pickPreview(items)
  } catch {
    status.value = null
    previewLines.value = []
    linesTotal.value = 0
  } finally {
    loading.value = false
  }
}

watch(() => props.orderNo, load, { immediate: true })

defineExpose({ openArrivals, reload: load })
</script>

<style lang="scss" scoped>
@import '../styles/tokens.scss';

.block {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
  margin-top: $rw-space-md;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: $rw-space-sm;
}
.title {
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.link {
  font-size: $rw-font-aux;
  color: $rw-accent;
  font-weight: 600;
}
.bar {
  height: 8rpx;
  background: $rw-secondary-bg;
  border-radius: 8rpx;
  margin-top: $rw-space-md;
  overflow: hidden;
}
.bar-fill {
  height: 8rpx;
  background: $rw-success;
}
.progress {
  display: block;
  margin: 8rpx 0 12rpx;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.preview-title {
  display: block;
  font-size: $rw-font-chip;
  color: $rw-muted;
  margin-bottom: 4rpx;
}
.qty-line {
  display: flex;
  gap: $rw-space-sm;
  margin-top: 4rpx;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.line {
  padding: 12rpx 0;
  border-top: 1px solid $rw-line;
}
.line.changed {
  background: $rw-success-bg;
}
.name {
  display: block;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.muted {
  display: block;
  font-size: $rw-font-chip;
  color: $rw-muted;
  margin-top: 4rpx;
}
.more-hint {
  display: block;
  margin-top: $rw-space-sm;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
</style>
