<template>
  <text v-if="kind" class="change-badge" :class="kind">{{ label }}</text>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  kind: { type: String, default: '' },
  count: { type: Number, default: 0 },
})
const { t } = useI18n()

const label = computed(() => {
  if (props.kind === 'added') return t('arrival.added')
  if (props.kind === 'removed') return t('arrival.previewRemoved')
  if (props.kind === 'updated' || props.kind === 'increased' || props.kind === 'decreased') {
    return t('arrival.updated')
  }
  if (props.count > 0) return t('arrival.changedBadge', { count: props.count })
  return ''
})
</script>

<style scoped>
.change-badge {
  display: inline-block;
  padding: 2rpx 12rpx;
  border-radius: 8rpx;
  font-size: 22rpx;
  font-weight: 600;
}
.change-badge.added {
  background: #e5f6ec;
  color: #1a7a45;
}
.change-badge.removed {
  background: #fde8e8;
  color: #b91c1c;
}
.change-badge.updated,
.change-badge.increased,
.change-badge.decreased {
  background: #fff3e0;
  color: #a15c07;
}
</style>
