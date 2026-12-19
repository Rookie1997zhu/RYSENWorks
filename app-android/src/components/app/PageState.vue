<template>
  <view class="page-state">
    <text class="title">{{ title }}</text>
    <text v-if="message" class="message">{{ message }}</text>
    <AppButton v-if="retryLabel" variant="primary" size="mini" class="retry" @click="$emit('retry')">
      {{ retryLabel }}
    </AppButton>
  </view>
</template>

<script setup>
import AppButton from './AppButton.vue'

defineProps({
  title: { type: String, required: true },
  message: { type: String, default: '' },
  retryLabel: { type: String, default: '' },
})
defineEmits(['retry'])
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.page-state {
  padding: 80rpx 40rpx;
  text-align: center;
  background: $rw-paper;
  border-radius: $rw-radius-card;
  border: 1px dashed $rw-line;
}
.title {
  display: block;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.message {
  display: block;
  margin-top: 12rpx;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.retry {
  margin-top: 28rpx !important;
  display: inline-flex;
}
</style>
