<template>
  <view class="month">
    <view class="header">
      <AppButton variant="secondary" size="mini" @click="$emit('prev')">{{ prevLabel }}</AppButton>
      <text class="month-label">{{ monthLabel }}</text>
      <AppButton variant="secondary" size="mini" @click="$emit('next')">{{ nextLabel }}</AppButton>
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
import AppButton from '../app/AppButton.vue'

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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.month {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
}
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-sm;
}
.month-label {
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.weekdays {
  display: flex;
}
.weekday {
  flex: 1;
  text-align: center;
  font-size: $rw-font-chip;
  color: $rw-muted;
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
  border-radius: $rw-radius-chip;
}
.cell.outside {
  opacity: 0.4;
}
.cell.today {
  background: $rw-success-bg;
}
.cell.selected {
  outline: 2rpx solid $rw-accent;
}
.cell.holiday-off {
  background: $rw-warn-bg;
}
.day-num {
  font-size: $rw-font-chip;
  color: $rw-text;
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
  color: $rw-muted;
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
  color: $rw-muted;
}
</style>
