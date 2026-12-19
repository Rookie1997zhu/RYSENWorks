<template>
  <view class="bottom-bar">
    <slot />
  </view>
</template>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.bottom-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  gap: $rw-space-md;
  align-items: center;
  padding: $rw-space-md $rw-space-lg calc(16rpx + env(safe-area-inset-bottom));
  background: $rw-paper;
  border-top: 1px solid $rw-line;
  box-sizing: border-box;
  z-index: 20;
}
</style>
