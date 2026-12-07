<template>
  <view class="app-page" :class="{ 'app-page--tab': tab, 'app-page--composer': composer }">
    <slot />
  </view>
</template>

<script setup>
defineProps({
  /** 是否为一级 Tab 页（底部安全区即可，勿再垫大块空白） */
  tab: { type: Boolean, default: false },
  /** 详情页底部有留言输入栏 */
  composer: { type: Boolean, default: false },
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.app-page {
  min-height: 100vh;
  padding: $rw-page-pad-top $rw-page-pad-x $rw-page-pad-bottom;
  background: $rw-bg;
  box-sizing: border-box;
  color: $rw-text;
}
.app-page--tab {
  padding-bottom: calc(16rpx + env(safe-area-inset-bottom));
}
.app-page--composer {
  padding-bottom: calc(140rpx + env(safe-area-inset-bottom));
}
</style>
