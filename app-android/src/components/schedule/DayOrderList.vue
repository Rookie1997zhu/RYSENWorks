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
      <text class="order-name">{{ order.name || unnamedLabel }}</text>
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

<style scoped>
.day-panel {
  margin-top: 20rpx;
  background: #fff;
  border-radius: 14rpx;
  padding: 24rpx;
}
.day-title {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 12rpx;
}
.holiday-banner {
  padding: 12rpx 16rpx;
  border-radius: 10rpx;
  margin-bottom: 12rpx;
}
.holiday-banner.off {
  background: #fef3c7;
}
.holiday-banner.workday {
  background: #fee2e2;
}
.holiday-banner-type {
  display: block;
  font-size: 22rpx;
  color: #7a8a94;
}
.holiday-banner-name {
  font-size: 26rpx;
  color: #334;
}
.leave-row {
  padding: 16rpx 0;
  border-bottom: 1px solid #eef2f4;
}
.leave-kind {
  display: block;
  font-size: 20rpx;
  color: #126b62;
  margin-bottom: 4rpx;
}
.leave-title {
  font-size: 26rpx;
  color: #334;
}
.order-row {
  padding: 18rpx 0;
  border-bottom: 1px solid #eef2f4;
}
.order-top {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  align-items: center;
}
.order-no {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.kind {
  font-size: 20rpx;
  color: #889;
}
.stage-tag {
  font-size: 20rpx;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.order-name {
  display: block;
  margin-top: 6rpx;
  font-size: 26rpx;
}
.order-date {
  display: block;
  margin-top: 4rpx;
  font-size: 24rpx;
  color: #7a8a94;
}
.empty {
  text-align: center;
  padding: 32rpx;
  color: #889;
  font-size: 26rpx;
}
</style>
