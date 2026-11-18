<template>
  <button
    class="app-btn"
    :class="[`app-btn--${variant}`, { 'app-btn--block': block, 'app-btn--mini': size === 'mini' }]"
    :disabled="disabled || loading"
    :loading="loading"
    @click="$emit('click', $event)"
  >
    <slot />
  </button>
</template>

<script setup>
defineProps({
  variant: { type: String, default: 'primary' },
  size: { type: String, default: 'default' },
  block: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
defineEmits(['click'])
</script>

<style scoped>
.app-btn {
  min-height: 88rpx;
  line-height: 1.3 !important;
  border-radius: 12rpx !important;
  font-size: 30rpx !important;
  padding: 16rpx 28rpx !important;
}
.app-btn--mini {
  min-height: 64rpx;
  font-size: 24rpx !important;
  padding: 8rpx 20rpx !important;
}
.app-btn--block {
  width: 100%;
}
.app-btn--primary {
  background: #126b62 !important;
  color: #fff !important;
  border: none !important;
}
.app-btn--ghost {
  background: #fff !important;
  color: #1a3a4a !important;
  border: 1px solid #c8d4da !important;
}
.app-btn--danger {
  background: #fff !important;
  color: #b91c1c !important;
  border: 1px solid #f0c9c4 !important;
}
.app-btn[disabled] {
  opacity: 0.55;
}
</style>
