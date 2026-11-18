<template>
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

<style scoped>
.status-chip {
  display: inline-flex;
  align-items: center;
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
  font-size: 22rpx;
  font-weight: 600;
  line-height: 1.4;
}
.tone-neutral {
  background: #edf2f4;
  color: #37505f;
}
.tone-production,
.tone-shipping,
.tone-success {
  background: #e5efec;
  color: #155c51;
}
.tone-purchase,
.tone-warn {
  background: #f8f0e3;
  color: #7e5928;
}
.tone-warehouse {
  background: #edf0fa;
  color: #42588a;
}
.tone-done {
  background: #eef0f2;
  color: #53616a;
}
.tone-danger {
  background: #f8ece8;
  color: #8f3f30;
}
</style>
