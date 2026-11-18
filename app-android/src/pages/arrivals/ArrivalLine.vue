<template>
  <view>
    <view class="line-top">
      <text class="no">{{ row.customer_order_no || '—' }}</text>
      <text v-if="row.change_kind === 'added'" class="tag">{{ t('arrival.added') }}</text>
      <text v-else-if="row.change_kind === 'updated'" class="tag">{{ t('arrival.updated') }}</text>
      <text class="status" :class="row.status">{{ statusLabel(row.status) }}</text>
    </view>
    <text class="name">{{ row.part_name || '—' }}</text>
    <text v-if="row.specification" class="spec">{{ row.specification }}</text>
    <view class="pair">
      <view>
        <text class="label">{{ t('arrival.orderQty') }}</text>
        <text>{{ arrivalCellText(row, 'order_qty') }}</text>
        <text v-if="arrivalOldText(row, 'order_qty')" class="old">{{ arrivalOldText(row, 'order_qty') }}</text>
      </view>
      <view class="delivered-block">
        <text class="label">{{ t('arrival.deliveredQty') }}</text>
        <view class="delivered-row">
          <text>{{ arrivalCellText(row, 'delivered_qty') }}</text>
          <view v-if="canAdjust" class="adjust-btns">
            <button
              class="adj"
              size="mini"
              :disabled="adjusting"
              @click.stop="$emit('adjust', row, 'decrease')"
            >
              −
            </button>
            <button
              class="adj"
              size="mini"
              :disabled="adjusting"
              @click.stop="$emit('adjust', row, 'increase')"
            >
              +
            </button>
          </view>
        </view>
        <text v-if="arrivalOldText(row, 'delivered_qty')" class="old">{{ arrivalOldText(row, 'delivered_qty') }}</text>
      </view>
    </view>
    <view class="meta">
      <text>{{ row.plan_date || '—' }}</text>
      <text>{{ row.supplier || '—' }}</text>
    </view>
    <view v-if="showPrices && hasPrice" class="pair">
      <view>
        <text class="label">{{ t('arrival.unitPrice') }}</text>
        <text>{{ arrivalCellText(row, 'unit_price') }}</text>
      </view>
      <view>
        <text class="label">{{ t('arrival.totalPrice') }}</text>
        <text>{{ arrivalCellText(row, 'total_price') }}</text>
        <text v-if="arrivalOldText(row, 'total_price')" class="old">{{ arrivalOldText(row, 'total_price') }}</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { arrivalCellText, arrivalOldText } from '../../utils/formatArrivalAmount.js'

const props = defineProps({
  row: { type: Object, required: true },
  showPrices: { type: Boolean, default: false },
  canAdjust: { type: Boolean, default: false },
  adjusting: { type: Boolean, default: false },
})

defineEmits(['adjust'])

const { t } = useI18n()
const hasPrice = computed(() => Object.prototype.hasOwnProperty.call(props.row || {}, 'unit_price')
  || Object.prototype.hasOwnProperty.call(props.row || {}, 'total_price'))

function statusLabel(value) {
  if (value === 'complete') return t('arrival.statusComplete')
  if (value === 'partial') return t('arrival.statusPartial')
  return t('arrival.statusPending')
}
</script>

<style scoped>
.line-top { display: flex; align-items: center; gap: 8rpx; }
.no { font-size: 26rpx; font-weight: 600; color: #1a3a4a; }
.name { display: block; margin-top: 6rpx; font-size: 28rpx; }
.spec, .meta, .label { display: block; font-size: 24rpx; color: #7a8a94; }
.meta { display: flex; justify-content: space-between; margin-top: 8rpx; }
.pair { display: flex; gap: 24rpx; margin-top: 8rpx; font-size: 26rpx; }
.delivered-block { flex: 1; }
.delivered-row {
  display: flex;
  align-items: center;
  gap: 12rpx;
  flex-wrap: wrap;
}
.adjust-btns {
  display: flex;
  gap: 8rpx;
}
.adj {
  min-width: 56rpx !important;
  padding: 0 12rpx !important;
  line-height: 1.6 !important;
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.tag {
  font-size: 20rpx;
  color: #1a6f4a;
  background: #e5f6ec;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.status { margin-left: auto; font-size: 22rpx; color: #5a6f7a; }
.status.complete { color: #1a7a45; }
.status.partial { color: #a15c07; }
.old {
  display: block;
  color: #98a;
  font-size: 22rpx;
  text-decoration: line-through;
}
</style>
