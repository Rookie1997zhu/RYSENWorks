<template>
  <view class="row" hover-class="row--pressed" @click="$emit('click', $event)">
    <view v-if="$slots.leading" class="leading">
      <slot name="leading" />
    </view>
    <view class="body">
      <text class="title">{{ title }}</text>
      <text v-if="meta" class="meta">{{ meta }}</text>
      <slot name="meta" />
    </view>
    <view v-if="value !== '' && value != null" class="value-wrap">
      <text class="value">{{ value }}</text>
      <text v-if="unit" class="unit">{{ unit }}</text>
    </view>
    <slot name="trailing" />
  </view>
</template>

<script setup>
defineProps({
  title: { type: String, required: true },
  meta: { type: String, default: '' },
  value: { type: [String, Number], default: '' },
  unit: { type: String, default: '' },
})
defineEmits(['click'])
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.row {
  display: flex;
  align-items: center;
  gap: $rw-space-md;
  min-height: $rw-tap-min;
  padding: $rw-space-md $rw-space-lg;
  background: $rw-paper;
  box-sizing: border-box;
}
.row--pressed {
  background: #f7fafb;
}
.leading {
  flex-shrink: 0;
}
.body {
  flex: 1;
  min-width: 0;
}
.title {
  display: block;
  font-size: $rw-font-section;
  font-weight: 600;
  color: $rw-text;
  line-height: 1.35;
  word-break: break-word;
}
.meta {
  display: block;
  margin-top: 6rpx;
  font-size: $rw-font-aux;
  color: $rw-muted;
  line-height: 1.4;
}
.value-wrap {
  display: flex;
  align-items: baseline;
  gap: 4rpx;
  flex-shrink: 0;
}
.value {
  font-size: $rw-font-section;
  font-weight: 700;
  color: $rw-brand;
}
.unit {
  font-size: $rw-font-chip;
  color: $rw-muted;
}
</style>
