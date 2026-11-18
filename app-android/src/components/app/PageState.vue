<template>
  <view class="page-state">
    <text class="title">{{ title }}</text>
    <text v-if="message" class="message">{{ message }}</text>
    <button v-if="retryLabel" class="retry" @click="$emit('retry')">{{ retryLabel }}</button>
  </view>
</template>

<script setup>
defineProps({
  title: { type: String, required: true },
  message: { type: String, default: '' },
  retryLabel: { type: String, default: '' },
})
defineEmits(['retry'])
</script>

<style scoped>
.page-state {
  padding: 80rpx 40rpx;
  text-align: center;
  background: #fff;
  border-radius: 14rpx;
  border: 1px dashed #b8c5cc;
}
.title {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.message {
  display: block;
  margin-top: 12rpx;
  font-size: 26rpx;
  color: #5f6e77;
}
.retry {
  margin-top: 28rpx;
  background: #126b62 !important;
  color: #fff !important;
  border-radius: 12rpx !important;
}
</style>
