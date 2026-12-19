<template>
  <view class="week">
    <view class="week-head">
      <text class="range">{{ weekRangeLabel }}</text>
      <AppButton variant="secondary" size="mini" @click="$emit('today')">{{ todayLabel }}</AppButton>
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
import AppButton from '../app/AppButton.vue'

defineProps({
  days: { type: Array, default: () => [] },
  selectedDate: { type: String, default: '' },
  weekRangeLabel: { type: String, default: '' },
  todayLabel: { type: String, default: '' },
})
defineEmits(['select', 'today'])
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.week {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
  margin-bottom: $rw-space-md;
}
.week-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: $rw-space-md;
}
.range {
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-brand;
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
  border-radius: $rw-radius-control;
  background: $rw-bg;
}
.day-chip.today {
  border: 1px solid $rw-accent;
}
.day-chip.active {
  background: $rw-accent;
}
.day-chip.active .wd,
.day-chip.active .num {
  color: #fff;
}
.wd {
  font-size: 20rpx;
  color: $rw-muted;
}
.num {
  margin-top: 4rpx;
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-brand;
}
</style>
