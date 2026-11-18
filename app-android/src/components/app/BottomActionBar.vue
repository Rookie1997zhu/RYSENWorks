<template>
  <view class="bottom-bar">
    <slot />
  </view>
</template>

<style scoped>
.bottom-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  gap: 16rpx;
  align-items: center;
  padding: 16rpx 24rpx calc(16rpx + env(safe-area-inset-bottom));
  background: #fff;
  border-top: 1px solid #e8eef1;
  box-sizing: border-box;
  z-index: 20;
}
</style>
