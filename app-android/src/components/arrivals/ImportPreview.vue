<template>
  <view v-if="visible" class="fullscreen">
    <view class="head">
      <text class="title">{{ title }}</text>
      <AppButton variant="text" size="mini" @click="$emit('close')">{{ cancelLabel }}</AppButton>
    </view>
    <scroll-view scroll-y class="body">
      <SectionHeader :title="sheetLine" />
      <text class="line">{{ countsLine }}</text>
      <text v-if="preview.sheet_changed" class="warn">{{ sheetSwitchLine }}</text>
      <text v-if="preview.problem_count" class="muted">{{ problemLine }}</text>
      <text class="warn">{{ overwriteHint }}</text>
      <view v-for="(example, index) in preview.examples || []" :key="index" class="example">
        <text>{{ example.customer_order_no }} · {{ example.part_name }}：{{ exampleTextFn(example) }}</text>
      </view>
    </scroll-view>
    <view class="actions">
      <AppButton variant="secondary" block class="action-btn" @click="$emit('close')">{{ cancelLabel }}</AppButton>
      <AppButton variant="primary" block class="action-btn" :loading="committing" @click="$emit('confirm')">
        {{ confirmLabel }}
      </AppButton>
    </view>
  </view>
</template>

<script setup>
import AppButton from '../app/AppButton.vue'
import SectionHeader from '../app/SectionHeader.vue'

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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.fullscreen {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: $rw-bg;
  display: flex;
  flex-direction: column;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 24rpx 28rpx;
  padding-top: calc(24rpx + env(safe-area-inset-top));
  background: $rw-paper;
  border-bottom: 1px solid $rw-line;
}
.title {
  font-size: $rw-font-section;
  font-weight: 700;
  color: $rw-brand;
}
.body {
  flex: 1;
  padding: 24rpx 28rpx;
  box-sizing: border-box;
}
.line {
  display: block;
  margin-bottom: 12rpx;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.warn {
  display: block;
  margin: 16rpx 0;
  font-size: $rw-font-aux;
  color: $rw-warn;
}
.muted {
  display: block;
  font-size: $rw-font-chip;
  color: $rw-muted;
  margin-bottom: 12rpx;
}
.example {
  background: $rw-paper;
  border-radius: $rw-radius-control;
  padding: 16rpx 20rpx;
  margin-bottom: 12rpx;
  font-size: $rw-font-chip;
  color: $rw-text;
}
.actions {
  display: flex;
  gap: $rw-space-md;
  padding: 16rpx 28rpx calc(16rpx + env(safe-area-inset-bottom));
  background: $rw-paper;
  border-top: 1px solid $rw-line;
}
.action-btn {
  flex: 1;
}
</style>
