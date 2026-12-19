<template>
  <!-- variant: primary（一区一实心主动作）/ secondary（浅底次动作）/ text（文字入口）/ danger；ghost 兼容旧用法=secondary -->
  <button
    class="app-btn"
    :class="[
      `app-btn--${resolvedVariant}`,
      {
        'app-btn--block': block,
        'app-btn--mini': size === 'mini',
      },
    ]"
    :disabled="disabled || loading"
    :loading="loading"
    hover-class="app-btn--pressed"
    @click="$emit('click', $event)"
  >
    <slot />
  </button>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  variant: { type: String, default: 'primary' },
  size: { type: String, default: 'default' },
  block: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
defineEmits(['click'])

const resolvedVariant = computed(() => {
  if (props.variant === 'ghost') return 'secondary'
  return props.variant || 'primary'
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.app-btn {
  min-height: $rw-tap-min;
  line-height: 1.3 !important;
  border-radius: $rw-radius-control !important;
  font-size: $rw-font-body !important;
  font-weight: 600 !important;
  padding: 16rpx 28rpx !important;
  margin: 0 !important;
  box-sizing: border-box;
}
.app-btn::after {
  border: none !important;
}
.app-btn--mini {
  min-height: 64rpx;
  font-size: $rw-font-aux !important;
  padding: 8rpx 20rpx !important;
}
.app-btn--block {
  width: 100%;
}
.app-btn--primary {
  background: $rw-accent !important;
  color: #fff !important;
  border: none !important;
}
.app-btn--secondary {
  background: $rw-secondary-bg !important;
  color: $rw-brand !important;
  border: none !important;
}
.app-btn--text {
  background: transparent !important;
  color: $rw-accent !important;
  border: none !important;
  min-height: 64rpx;
  font-weight: 500 !important;
}
.app-btn--danger {
  background: $rw-danger-bg !important;
  color: $rw-danger !important;
  border: 1px solid #f0c9c4 !important;
}
.app-btn--pressed {
  opacity: 0.88;
}
.app-btn[disabled] {
  opacity: 0.55;
}
</style>
