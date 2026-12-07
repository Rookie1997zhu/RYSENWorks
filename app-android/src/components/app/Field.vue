<template>
  <view class="field">
    <view v-if="label" class="label-row">
      <text class="label">{{ label }}</text>
      <text v-if="required" class="req">*</text>
      <text v-else-if="optionalLabel" class="opt">{{ optionalLabel }}</text>
    </view>
    <view class="control" :class="{ 'control--error': !!error }">
      <slot />
      <view v-if="$slots.trailing" class="trailing">
        <slot name="trailing" />
      </view>
    </view>
    <text v-if="hint && !error" class="hint">{{ hint }}</text>
    <text v-if="error" class="error">{{ error }}</text>
  </view>
</template>

<script setup>
defineProps({
  label: { type: String, default: '' },
  hint: { type: String, default: '' },
  error: { type: String, default: '' },
  required: { type: Boolean, default: false },
  optionalLabel: { type: String, default: '' },
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.field {
  margin-bottom: $rw-space-lg;
}
.label-row {
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 6rpx;
  margin-bottom: 10rpx;
}
.label {
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-muted;
  line-height: 1.4;
  max-width: 100%;
}
.req {
  color: $rw-danger;
  font-size: $rw-font-aux;
}
.opt {
  color: $rw-muted;
  font-size: $rw-font-chip;
}
.control {
  display: flex;
  align-items: center;
  gap: $rw-space-sm;
  min-height: $rw-tap-min;
  padding: 0 20rpx;
  background: $rw-bg;
  border-radius: $rw-radius-control;
  border: 1px solid transparent;
  box-sizing: border-box;
}
.control--error {
  border-color: $rw-danger;
}
.control :deep(input),
.control :deep(textarea),
.control :deep(.uni-input-input) {
  flex: 1;
  width: 100%;
  min-height: 64rpx;
  font-size: $rw-font-body;
  color: $rw-text;
  background: transparent;
}
.trailing {
  flex-shrink: 0;
}
.hint {
  display: block;
  margin-top: 8rpx;
  font-size: $rw-font-chip;
  color: $rw-muted;
  line-height: 1.4;
}
.error {
  display: block;
  margin-top: 8rpx;
  font-size: $rw-font-chip;
  color: $rw-danger;
}
</style>
