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
    <AppButton variant="primary" size="mini" @click="$emit('confirm')">{{ confirmText }}</AppButton>
  </view>
</template>

<script setup>
import AppButton from './AppButton.vue'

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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.search-field {
  display: flex;
  gap: $rw-space-sm;
  align-items: center;
  margin-bottom: $rw-space-md;
}
.search-input {
  flex: 1;
  min-height: 72rpx;
  padding: 0 20rpx;
  background: $rw-paper;
  border: 1px solid $rw-line;
  border-radius: $rw-radius-control;
  font-size: $rw-font-aux;
  color: $rw-text;
}
</style>
