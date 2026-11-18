<template>
  <view class="search-field">
    <input
      class="search-input"
      :value="modelValue"
      :placeholder="placeholder"
      confirm-type="search"
      @input="onInput"
      @confirm="$emit('confirm')"
    />
    <button class="search-btn" size="mini" @click="$emit('confirm')">{{ confirmText }}</button>
  </view>
</template>

<script setup>
defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '' },
  confirmText: { type: String, default: '搜索' },
})
const emit = defineEmits(['update:modelValue', 'confirm'])

function onInput(e) {
  emit('update:modelValue', e.detail?.value ?? '')
}
</script>

<style scoped>
.search-field {
  display: flex;
  gap: 12rpx;
  align-items: center;
  margin-bottom: 16rpx;
}
.search-input {
  flex: 1;
  min-height: 72rpx;
  padding: 0 20rpx;
  background: #fff;
  border: 1px solid #dce3e7;
  border-radius: 12rpx;
  font-size: 28rpx;
}
.search-btn {
  background: #1a3a4a !important;
  color: #fff !important;
}
</style>
