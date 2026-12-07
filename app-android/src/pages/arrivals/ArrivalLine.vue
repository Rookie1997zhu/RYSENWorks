<template>
  <view class="line">
    <text class="name">{{ row.part_name || '—' }}</text>
    <view class="sub-row">
      <text class="no">{{ row.customer_order_no || '—' }}</text>
      <StatusChip :tone="statusTone(row.status)" :label="statusLabel(row.status)" />
    </view>
    <text v-if="row.specification" class="spec">{{ row.specification }}</text>
    <view class="tags" v-if="row.change_kind === 'added' || row.change_kind === 'updated'">
      <StatusChip
        :tone="row.change_kind === 'added' ? 'success' : 'warn'"
        :label="row.change_kind === 'added' ? t('arrival.added') : t('arrival.updated')"
      />
    </view>
    <view class="pair">
      <view class="qty-col">
        <text class="label">{{ t('arrival.orderQty') }}</text>
        <text class="qty">{{ arrivalCellText(row, 'order_qty') }}</text>
        <text v-if="changeText(row, 'order_qty')" class="change">{{ changeText(row, 'order_qty') }}</text>
      </view>
      <view class="qty-col delivered-block">
        <text class="label">{{ t('arrival.deliveredQty') }}</text>
        <view class="delivered-row">
          <text class="qty">{{ arrivalCellText(row, 'delivered_qty') }}</text>
          <view v-if="canAdjust" class="adjust-btns">
            <AppButton
              variant="secondary"
              size="mini"
              :disabled="adjusting"
              @click.stop="$emit('adjust', row, 'decrease')"
            >−</AppButton>
            <AppButton
              variant="secondary"
              size="mini"
              :disabled="adjusting"
              @click.stop="$emit('adjust', row, 'increase')"
            >+</AppButton>
          </view>
        </view>
        <text v-if="changeText(row, 'delivered_qty')" class="change">{{ changeText(row, 'delivered_qty') }}</text>
      </view>
    </view>
    <view class="meta">
      <text>{{ row.plan_date || '—' }}</text>
      <text>{{ row.supplier || '—' }}</text>
    </view>
    <view v-if="showPrices && hasPrice" class="pair">
      <view class="qty-col">
        <text class="label">{{ t('arrival.unitPrice') }}</text>
        <text class="qty">{{ arrivalCellText(row, 'unit_price') }}</text>
      </view>
      <view class="qty-col">
        <text class="label">{{ t('arrival.totalPrice') }}</text>
        <text class="qty">{{ arrivalCellText(row, 'total_price') }}</text>
        <text v-if="changeText(row, 'total_price')" class="change">{{ changeText(row, 'total_price') }}</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '../../components/app/AppButton.vue'
import StatusChip from '../../components/app/StatusChip.vue'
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

function statusTone(value) {
  if (value === 'complete') return 'success'
  if (value === 'partial') return 'warn'
  return 'neutral'
}

function changeText(row, field) {
  const oldVal = arrivalOldText(row, field)
  if (!oldVal) return ''
  return `${oldVal} → ${arrivalCellText(row, field)}`
}
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.line {
  min-width: 0;
}
.name {
  display: block;
  font-size: $rw-font-section;
  font-weight: 600;
  color: $rw-text;
  line-height: 1.35;
  word-break: break-word;
}
.sub-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $rw-space-sm;
  margin-top: $rw-space-xs;
}
.no {
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-brand;
}
.spec,
.meta,
.label {
  display: block;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.tags {
  margin-top: $rw-space-xs;
}
.meta {
  display: flex;
  justify-content: space-between;
  margin-top: $rw-space-sm;
}
.pair {
  display: flex;
  gap: $rw-space-lg;
  margin-top: $rw-space-sm;
}
.qty-col {
  flex: 1;
  min-width: 0;
}
.qty {
  display: block;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-text;
}
.change {
  display: block;
  margin-top: 4rpx;
  font-size: $rw-font-chip;
  color: $rw-warn;
  font-weight: 600;
}
.delivered-block {
  flex: 1;
}
.delivered-row {
  display: flex;
  align-items: center;
  gap: $rw-space-sm;
  flex-wrap: wrap;
}
.adjust-btns {
  display: flex;
  gap: $rw-space-xs;
}
</style>
