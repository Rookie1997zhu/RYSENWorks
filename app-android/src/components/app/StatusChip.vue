<template>
  <!-- 状态徽标：只读展示，勿伪装成可点按钮 -->
  <text class="status-chip" :class="toneClass">{{ label }}</text>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  label: { type: String, required: true },
  tone: { type: String, default: 'neutral' },
})

const toneClass = computed(() => {
  const map = {
    production: 'tone-production',
    purchase: 'tone-purchase',
    warehouse: 'tone-warehouse',
    shipping: 'tone-shipping',
    done: 'tone-done',
    warn: 'tone-warn',
    success: 'tone-success',
    danger: 'tone-danger',
    neutral: 'tone-neutral',
  }
  return map[props.tone] || map.neutral
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.status-chip {
  display: inline-flex;
  align-items: center;
  padding: 4rpx 12rpx;
  border-radius: $rw-radius-chip;
  font-size: $rw-font-chip;
  font-weight: 600;
  line-height: 1.4;
}
.tone-neutral {
  background: $rw-secondary-bg;
  color: $rw-muted;
}
.tone-production,
.tone-shipping,
.tone-success {
  background: $rw-success-bg;
  color: $rw-success;
}
.tone-purchase,
.tone-warn {
  background: $rw-warn-bg;
  color: $rw-warn;
}
.tone-warehouse {
  background: #edf0fa;
  color: #42588a;
}
.tone-done {
  background: #eef0f2;
  color: $rw-muted;
}
.tone-danger {
  background: $rw-danger-bg;
  color: $rw-danger;
}
</style>
