<template>
  <view class="field">
    <text v-if="label" class="label">{{ label }}</text>
    <slot />
    <text v-if="error" class="error">{{ error }}</text>
  </view>
</template>

<script setup>
defineProps({
  label: { type: String, default: '' },
  error: { type: String, default: '' },
})
</script>

<style scoped>
.field {
  margin-bottom: 24rpx;
}
.label {
  display: block;
  margin-bottom: 10rpx;
  font-size: 24rpx;
  font-weight: 600;
  color: #5a6f7a;
}
.error {
  display: block;
  margin-top: 8rpx;
  font-size: 22rpx;
  color: #b91c1c;
}
</style>
