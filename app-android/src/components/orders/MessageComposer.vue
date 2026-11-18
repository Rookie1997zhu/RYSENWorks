<template>
  <view class="composer">
    <input
      class="input"
      :value="modelValue"
      :placeholder="placeholder"
      confirm-type="send"
      :disabled="disabled"
      @input="onInput"
      @confirm="$emit('send')"
    />
    <button
      class="send"
      size="mini"
      :loading="sending"
      :disabled="disabled || sending"
      @click="$emit('send')"
    >
      {{ sendLabel }}
    </button>
  </view>
</template>

<script setup>
defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '' },
  sendLabel: { type: String, default: '发送' },
  sending: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'send'])

function onInput(e) {
  emit('update:modelValue', e.detail?.value ?? '')
}
</script>

<style scoped>
.composer {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  gap: 12rpx;
  align-items: center;
  padding: 16rpx 24rpx calc(16rpx + env(safe-area-inset-bottom));
  background: #fff;
  border-top: 1px solid #e8eef1;
  box-sizing: border-box;
}
.input {
  flex: 1;
  height: 72rpx;
  padding: 0 20rpx;
  background: #f4f6f8;
  border-radius: 12rpx;
  font-size: 28rpx;
}
.send {
  background: #126b62 !important;
  color: #fff !important;
}
</style>
