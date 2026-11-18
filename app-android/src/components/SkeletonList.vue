<template>
  <view class="skeleton-list">
    <view v-for="n in count" :key="n" class="skeleton-card">
      <view class="skeleton-line title" />
      <view class="skeleton-line sub" />
      <view class="skeleton-line short" />
    </view>
  </view>
</template>

<script setup>
defineProps({
  count: { type: Number, default: 4 },
})
</script>

<style scoped>
.skeleton-list {
  padding: 0;
}
.skeleton-card {
  background: #fff;
  border-radius: 14rpx;
  padding: 28rpx;
  margin-bottom: 20rpx;
}
.skeleton-line {
  height: 28rpx;
  border-radius: 8rpx;
  background: linear-gradient(90deg, #eef2f5 25%, #f8fafb 50%, #eef2f5 75%);
  background-size: 200% 100%;
  animation: shimmer 1.2s ease-in-out infinite;
  margin-bottom: 16rpx;
}
.skeleton-line.title {
  width: 45%;
  height: 32rpx;
}
.skeleton-line.sub {
  width: 75%;
}
.skeleton-line.short {
  width: 35%;
  margin-bottom: 0;
}
@keyframes shimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}
</style>
