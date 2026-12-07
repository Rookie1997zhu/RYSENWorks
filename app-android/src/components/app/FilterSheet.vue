<template>
  <view v-if="visible" class="mask" @click="$emit('close')">
    <view class="sheet" @click.stop>
      <text class="title">{{ title }}</text>
      <view
        v-for="opt in options"
        :key="String(opt.value)"
        class="option"
        :class="{ active: opt.value === modelValue }"
        @click="onPick(opt.value)"
      >
        {{ opt.label }}
      </view>
      <AppButton variant="secondary" block @click="$emit('close')">{{ cancelText }}</AppButton>
    </view>
  </view>
</template>

<script setup>
import AppButton from './AppButton.vue'

defineProps({
  visible: { type: Boolean, default: false },
  title: { type: String, default: '' },
  options: { type: Array, default: () => [] },
  modelValue: { type: [String, Number, Boolean], default: '' },
  cancelText: { type: String, default: '取消' },
})
const emit = defineEmits(['update:modelValue', 'close', 'change'])

function onPick(value) {
  emit('update:modelValue', value)
  emit('change', value)
  emit('close')
}
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.mask {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: rgba(0, 0, 0, 0.35);
  display: flex;
  align-items: flex-end;
}
.sheet {
  width: 100%;
  background: $rw-paper;
  border-radius: 24rpx 24rpx 0 0;
  padding: 28rpx 28rpx calc(28rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.title {
  display: block;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
  margin-bottom: $rw-space-md;
}
.option {
  padding: 24rpx 8rpx;
  font-size: $rw-font-aux;
  color: $rw-text;
  border-bottom: 1px solid $rw-line;
}
.option.active {
  color: $rw-accent;
  font-weight: 600;
}
</style>
