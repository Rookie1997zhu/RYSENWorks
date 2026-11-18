<template>
  <view class="summary" @click="$emit('toggle')">
    <view class="title-row">
      <text class="order-no" :class="{ link: row.order_id }" @click.stop="$emit('open-order')">
        {{ row.customer_order_no || '—' }}
      </text>
      <text v-if="!row.order_id" class="tag muted">{{ unlinkedLabel }}</text>
      <ChangeBadge v-if="row.changed > 0" kind="updated" :count="row.changed" />
      <button
        v-if="canComplete"
        class="complete-btn"
        size="mini"
        @click.stop="$emit('mark-complete')"
      >
        {{ completeLabel }}
      </button>
    </view>
    <text class="progress">{{ progressText }}</text>
    <text class="meta">
      {{ partialText }} · {{ pendingText }} · {{ row.latest_plan_date || '—' }}
    </text>
  </view>
</template>

<script setup>
import { computed } from 'vue'
import ChangeBadge from './ChangeBadge.vue'

const props = defineProps({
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

<style scoped>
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
  font-size: 30rpx;
  font-weight: 700;
  color: #1a3a4a;
}
.order-no.link {
  color: #126b62;
}
.tag.muted {
  font-size: 22rpx;
  color: #889;
  background: #eef2f4;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.progress {
  display: block;
  margin-top: 10rpx;
  font-size: 26rpx;
  color: #222;
}
.meta {
  display: block;
  margin-top: 6rpx;
  font-size: 24rpx;
  color: #7a8a94;
}
.complete-btn {
  background: #e6f4f2 !important;
  color: #126b62 !important;
}
</style>
