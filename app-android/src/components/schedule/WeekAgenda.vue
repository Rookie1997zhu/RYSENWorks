<template>
  <view class="week">
    <view class="week-head">
      <text class="range">{{ weekRangeLabel }}</text>
      <button size="mini" class="today" @click="$emit('today')">{{ todayLabel }}</button>
    </view>
    <scroll-view scroll-x class="days" enable-flex>
      <view
        v-for="day in days"
        :key="day.date"
        class="day-chip"
        :class="{ active: day.date === selectedDate, today: day.isToday }"
        @click="$emit('select', day.date)"
      >
        <text class="wd">{{ day.weekday }}</text>
        <text class="num">{{ day.day }}</text>
      </view>
    </scroll-view>
  </view>
</template>

<script setup>
defineProps({
  days: { type: Array, default: () => [] },
  selectedDate: { type: String, default: '' },
  weekRangeLabel: { type: String, default: '' },
  todayLabel: { type: String, default: '' },
})
defineEmits(['select', 'today'])
</script>

<style scoped>
.week {
  background: #fff;
  border-radius: 14rpx;
  padding: 20rpx;
  margin-bottom: 16rpx;
}
.week-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16rpx;
}
.range {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.today {
  background: #e6f4f2 !important;
  color: #126b62 !important;
}
.days {
  white-space: nowrap;
}
.day-chip {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  width: 88rpx;
  padding: 12rpx 0;
  margin-right: 8rpx;
  border-radius: 12rpx;
  background: #f4f6f8;
}
.day-chip.today {
  border: 1px solid #126b62;
}
.day-chip.active {
  background: #126b62;
}
.day-chip.active .wd,
.day-chip.active .num {
  color: #fff;
}
.wd {
  font-size: 20rpx;
  color: #889;
}
.num {
  margin-top: 4rpx;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
</style>
