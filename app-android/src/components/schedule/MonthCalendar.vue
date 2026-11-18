<template>
  <view class="month">
    <view class="header">
      <button class="nav-btn" size="mini" @click="$emit('prev')">{{ prevLabel }}</button>
      <text class="month-label">{{ monthLabel }}</text>
      <button class="nav-btn" size="mini" @click="$emit('next')">{{ nextLabel }}</button>
    </view>
    <view class="weekdays">
      <text v-for="(wd, idx) in weekdays" :key="idx" class="weekday">{{ wd }}</text>
    </view>
    <view v-if="loading" class="empty">{{ loadingLabel }}</view>
    <view v-else class="grid">
      <view
        v-for="cell in cells"
        :key="cell.key"
        class="cell"
        :class="{
          outside: !cell.inMonth,
          today: cell.isToday,
          selected: cell.date === selectedDate,
          'holiday-off': cell.holiday?.day_type === 'off',
          'holiday-workday': cell.holiday?.day_type === 'workday',
        }"
        @click="$emit('select', cell.date)"
      >
        <text class="day-num">{{ cell.day }}</text>
        <view v-if="cell.leaveMarks.length" class="leave-marks">
          <view v-for="mark in cell.leaveMarks" :key="mark" class="leave-mark" :class="mark" />
        </view>
        <view v-if="cell.dots.length" class="dots">
          <view
            v-for="(dot, idx) in cell.dots.slice(0, 3)"
            :key="idx"
            class="dot"
            :style="{ backgroundColor: stageColorFn(dot) }"
          />
          <text v-if="cell.extraCount > 0" class="dot-more">+{{ cell.extraCount }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
defineProps({
  monthLabel: { type: String, default: '' },
  prevLabel: { type: String, default: '' },
  nextLabel: { type: String, default: '' },
  loadingLabel: { type: String, default: '' },
  weekdays: { type: Array, default: () => [] },
  cells: { type: Array, default: () => [] },
  selectedDate: { type: String, default: '' },
  loading: { type: Boolean, default: false },
  stageColorFn: { type: Function, required: true },
})
defineEmits(['prev', 'next', 'select'])
</script>

<style scoped>
.month {
  background: #fff;
  border-radius: 14rpx;
  padding: 20rpx;
}
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12rpx;
  margin-bottom: 12rpx;
}
.month-label {
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.nav-btn {
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.weekdays {
  display: flex;
}
.weekday {
  flex: 1;
  text-align: center;
  font-size: 22rpx;
  color: #889;
  padding: 8rpx 0;
}
.grid {
  display: flex;
  flex-wrap: wrap;
}
.cell {
  width: 14.28%;
  min-height: 100rpx;
  padding: 8rpx 4rpx;
  box-sizing: border-box;
  border-radius: 8rpx;
}
.cell.outside {
  opacity: 0.4;
}
.cell.today {
  background: #e6f4f2;
}
.cell.selected {
  outline: 2rpx solid #126b62;
}
.cell.holiday-off {
  background: #fef3c7;
}
.day-num {
  font-size: 24rpx;
  color: #334;
}
.dots {
  display: flex;
  flex-wrap: wrap;
  gap: 4rpx;
  margin-top: 6rpx;
}
.dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
}
.dot-more {
  font-size: 18rpx;
  color: #889;
}
.leave-marks {
  display: flex;
  gap: 4rpx;
  margin-top: 4rpx;
}
.leave-mark {
  width: 100%;
  height: 4rpx;
  border-radius: 2rpx;
}
.leave-mark.pending {
  background: #93c5fd;
}
.leave-mark.approved {
  background: #34d399;
}
.empty {
  text-align: center;
  padding: 40rpx;
  color: #889;
}
</style>
