<template>
  <view class="summary" @click="$emit('toggle')">
    <view class="title-row">
      <text class="order-no" :class="{ link: row.order_id }" @click.stop="$emit('open-order')">
        {{ row.customer_order_no || '—' }}
      </text>
      <StatusChip v-if="!row.order_id" tone="neutral" :label="unlinkedLabel" />
      <ChangeBadge v-if="row.changed > 0" kind="updated" :count="row.changed" />
      <AppButton
        v-if="canComplete"
        variant="secondary"
        size="mini"
        @click.stop="$emit('mark-complete')"
      >
        {{ completeLabel }}
      </AppButton>
    </view>
    <text class="progress">{{ progressText }}</text>
    <text class="meta">
      {{ partialText }} · {{ pendingText }} · {{ row.latest_plan_date || '—' }}
    </text>
  </view>
</template>

<script setup>
import AppButton from '../app/AppButton.vue'
import StatusChip from '../app/StatusChip.vue'
import ChangeBadge from './ChangeBadge.vue'

defineProps({
  row: { type: Object, required: true },
  canComplete: { type: Boolean, default: false },
  progressText: { type: String, default: '' },
  partialText: { type: String, default: '' },
  pendingText: { type: String, default: '' },
  unlinkedLabel: { type: String, default: '' },
  completeLabel: { type: String, default: '' },
})
defineEmits(['toggle', 'open-order', 'mark-complete'])
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.summary {
  padding: 8rpx 0;
}
.title-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  align-items: center;
}
.order-no {
  font-size: $rw-font-body;
  font-weight: 700;
  color: $rw-brand;
}
.order-no.link {
  color: $rw-accent;
}
.progress {
  display: block;
  margin-top: 10rpx;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.meta {
  display: block;
  margin-top: 6rpx;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
</style>
