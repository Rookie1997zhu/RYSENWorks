<template>
  <view v-if="visible" class="fullscreen">
    <view class="head">
      <text class="title">{{ title }}</text>
      <text class="close" @click="$emit('close')">{{ cancelLabel }}</text>
    </view>
    <scroll-view scroll-y class="body">
      <text class="line">{{ sheetLine }}</text>
      <text class="line">{{ countsLine }}</text>
      <text v-if="preview.sheet_changed" class="warn">{{ sheetSwitchLine }}</text>
      <text v-if="preview.problem_count" class="muted">{{ problemLine }}</text>
      <text class="warn">{{ overwriteHint }}</text>
      <view v-for="(example, index) in preview.examples || []" :key="index" class="example">
        <text>{{ example.customer_order_no }} · {{ example.part_name }}：{{ exampleTextFn(example) }}</text>
      </view>
    </scroll-view>
    <view class="actions">
      <button class="ghost" @click="$emit('close')">{{ cancelLabel }}</button>
      <button class="primary" :loading="committing" @click="$emit('confirm')">{{ confirmLabel }}</button>
    </view>
  </view>
</template>

<script setup>
defineProps({
  visible: { type: Boolean, default: false },
  preview: { type: Object, default: () => ({}) },
  committing: { type: Boolean, default: false },
  title: { type: String, default: '' },
  sheetLine: { type: String, default: '' },
  countsLine: { type: String, default: '' },
  sheetSwitchLine: { type: String, default: '' },
  problemLine: { type: String, default: '' },
  overwriteHint: { type: String, default: '' },
  cancelLabel: { type: String, default: '' },
  confirmLabel: { type: String, default: '' },
  exampleTextFn: { type: Function, required: true },
})
defineEmits(['close', 'confirm'])
</script>

<style scoped>
.fullscreen {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: #f4f6f8;
  display: flex;
  flex-direction: column;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 24rpx 28rpx;
  padding-top: calc(24rpx + env(safe-area-inset-top));
  background: #fff;
  border-bottom: 1px solid #eef2f4;
}
.title {
  font-size: 32rpx;
  font-weight: 700;
  color: #1a3a4a;
}
.close {
  font-size: 26rpx;
  color: #126b62;
}
.body {
  flex: 1;
  padding: 24rpx 28rpx;
  box-sizing: border-box;
}
.line {
  display: block;
  margin-bottom: 12rpx;
  font-size: 28rpx;
  color: #334;
}
.warn {
  display: block;
  margin: 16rpx 0;
  font-size: 26rpx;
  color: #a15c07;
}
.muted {
  display: block;
  font-size: 24rpx;
  color: #889;
  margin-bottom: 12rpx;
}
.example {
  background: #fff;
  border-radius: 12rpx;
  padding: 16rpx 20rpx;
  margin-bottom: 12rpx;
  font-size: 24rpx;
  color: #334;
}
.actions {
  display: flex;
  gap: 16rpx;
  padding: 16rpx 28rpx calc(16rpx + env(safe-area-inset-bottom));
  background: #fff;
  border-top: 1px solid #eef2f4;
}
.ghost {
  flex: 1;
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.primary {
  flex: 1;
  background: #126b62 !important;
  color: #fff !important;
}
</style>
