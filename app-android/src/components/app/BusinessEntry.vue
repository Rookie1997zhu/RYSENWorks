<template>
  <view class="entry" hover-class="entry--pressed" @click="$emit('click', $event)">
    <view v-if="icon || $slots.icon" class="icon-wrap">
      <slot name="icon">
        <text class="icon-text">{{ icon }}</text>
      </slot>
    </view>
    <view class="body">
      <text class="name">{{ title }}</text>
      <text v-if="description" class="desc">{{ description }}</text>
      <text v-if="summary" class="summary">{{ summary }}</text>
    </view>
    <text class="chevron">›</text>
  </view>
</template>

<script setup>
defineProps({
  title: { type: String, required: true },
  description: { type: String, default: '' },
  summary: { type: String, default: '' },
  icon: { type: String, default: '' },
})
defineEmits(['click'])
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.entry {
  display: flex;
  align-items: center;
  gap: $rw-space-md;
  min-height: $rw-tap-min;
  padding: $rw-space-md $rw-space-lg;
  background: $rw-paper;
  border-radius: $rw-radius-card;
  box-sizing: border-box;
}
.entry--pressed {
  background: $rw-secondary-bg;
}
.icon-wrap {
  width: 64rpx;
  height: 64rpx;
  border-radius: $rw-radius-control;
  background: $rw-secondary-bg;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.icon-text {
  font-size: 28rpx;
  color: $rw-accent;
  font-weight: 700;
}
.body {
  flex: 1;
  min-width: 0;
}
.name {
  display: block;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-text;
  line-height: 1.35;
}
.desc,
.summary {
  display: block;
  margin-top: 4rpx;
  font-size: $rw-font-aux;
  color: $rw-muted;
  line-height: 1.4;
}
.summary {
  color: $rw-accent;
}
.chevron {
  color: $rw-muted;
  font-size: 36rpx;
  line-height: 1;
  flex-shrink: 0;
}
</style>
