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
      <button class="cancel" size="mini" @click="$emit('close')">{{ cancelText }}</button>
    </view>
  </view>
</template>

<script setup>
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

<style scoped>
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
  background: #fff;
  border-radius: 24rpx 24rpx 0 0;
  padding: 28rpx 28rpx calc(28rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.title {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 16rpx;
}
.option {
  padding: 24rpx 8rpx;
  font-size: 28rpx;
  color: #334;
  border-bottom: 1px solid #eef2f4;
}
.option.active {
  color: #126b62;
  font-weight: 600;
}
.cancel {
  margin-top: 20rpx;
  width: 100%;
}
</style>
