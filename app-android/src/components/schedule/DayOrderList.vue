<template>
  <view class="day-panel">
    <text class="day-title">{{ title }} · {{ selectedDate }}</text>
    <view v-if="holiday" class="holiday-banner" :class="holiday.day_type">
      <text class="holiday-banner-type">{{ holidayTypeLabel }}</text>
      <text class="holiday-banner-name">{{ holiday.name }}</text>
    </view>
    <view v-if="leaves.length" class="leave-list">
      <text class="day-title">{{ leavesTitle }}</text>
      <view
        v-for="item in leaves"
        :key="item.id"
        class="leave-row"
        :class="item.status"
        @click="$emit('open-leave', item)"
      >
        <text class="leave-kind">{{ leaveKindLabel }}</text>
        <text class="leave-title">{{ leaveTitleFn(item) }}</text>
      </view>
    </view>
    <view v-if="!orders.length" class="empty">{{ emptyLabel }}</view>
    <view
      v-for="order in orders"
      :key="order.id"
      class="order-row"
      @click="$emit('open-order', order)"
    >
      <text class="order-name">{{ order.name || unnamedLabel }}</text>
      <view class="order-top">
        <text class="order-no">{{ order.order_no }}</text>
        <text class="kind">{{ rangeKindLabel }}</text>
        <text
          class="stage-tag"
          :style="{ backgroundColor: stageBgFn(order.current_stage), color: stageColorFn(order.current_stage) }"
        >
          {{ stageLabelFn(order.current_stage) }}
        </text>
      </view>
      <text class="order-date">{{ deliveryLabel }}: {{ order.delivery_date || '-' }}
        <text v-if="order.delivery_date === selectedDate" class="kind"> · {{ deliveryKindLabel }}</text>
      </text>
    </view>
  </view>
</template>

<script setup>
defineProps({
  selectedDate: { type: String, required: true },
  title: { type: String, default: '' },
  emptyLabel: { type: String, default: '' },
  leavesTitle: { type: String, default: '' },
  leaveKindLabel: { type: String, default: '' },
  rangeKindLabel: { type: String, default: '' },
  deliveryKindLabel: { type: String, default: '' },
  deliveryLabel: { type: String, default: '' },
  unnamedLabel: { type: String, default: '' },
  holidayTypeLabel: { type: String, default: '' },
  holiday: { type: Object, default: null },
  leaves: { type: Array, default: () => [] },
  orders: { type: Array, default: () => [] },
  leaveTitleFn: { type: Function, required: true },
  stageLabelFn: { type: Function, required: true },
  stageColorFn: { type: Function, required: true },
  stageBgFn: { type: Function, required: true },
})
defineEmits(['open-order', 'open-leave'])
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.day-panel {
  margin-top: $rw-space-lg;
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
}
.day-title {
  display: block;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
  margin-bottom: $rw-space-sm;
}
.holiday-banner {
  padding: 12rpx 16rpx;
  border-radius: $rw-radius-control;
  margin-bottom: $rw-space-sm;
}
.holiday-banner.off {
  background: $rw-warn-bg;
}
.holiday-banner.workday {
  background: $rw-danger-bg;
}
.holiday-banner-type {
  display: block;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.holiday-banner-name {
  font-size: $rw-font-aux;
  color: $rw-text;
}
.leave-row {
  padding: 16rpx 0;
  border-bottom: 1px solid $rw-line;
}
.leave-kind {
  display: block;
  font-size: 20rpx;
  color: $rw-accent;
  margin-bottom: 4rpx;
}
.leave-title {
  font-size: $rw-font-aux;
  color: $rw-text;
}
.order-row {
  padding: 18rpx 0;
  border-bottom: 1px solid $rw-line;
}
.order-name {
  display: block;
  font-size: $rw-font-section;
  font-weight: 600;
  color: $rw-text;
  word-break: break-word;
}
.order-top {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  align-items: center;
  margin-top: 6rpx;
}
.order-no {
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-brand;
}
.kind {
  font-size: 20rpx;
  color: $rw-muted;
}
.stage-tag {
  font-size: 20rpx;
  padding: 2rpx 10rpx;
  border-radius: $rw-radius-chip;
}
.order-date {
  display: block;
  margin-top: 4rpx;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.empty {
  text-align: center;
  padding: 32rpx;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
</style>
