<template>
  <view class="section-header">
    <view class="titles">
      <text class="title">{{ title }}</text>
      <text v-if="subtitle" class="subtitle">{{ subtitle }}</text>
    </view>
    <view v-if="$slots.action" class="action">
      <slot name="action" />
    </view>
  </view>
</template>

<script setup>
defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.section-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: $rw-space-md;
  margin-bottom: $rw-space-sm;
}
.titles {
  flex: 1;
  min-width: 0;
}
.title {
  display: block;
  font-size: $rw-font-section;
  font-weight: 600;
  color: $rw-brand;
  line-height: 1.35;
}
.subtitle {
  display: block;
  margin-top: 4rpx;
  font-size: $rw-font-aux;
  color: $rw-muted;
  line-height: 1.4;
}
.action {
  flex-shrink: 0;
}
</style>
