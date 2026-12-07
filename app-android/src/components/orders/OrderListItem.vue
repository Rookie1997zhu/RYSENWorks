<template>
  <view class="item" @click="$emit('click')">
    <view class="cover-wrap">
      <image
        v-if="coverUrl && !coverFailed"
        class="cover-img"
        :src="coverUrl"
        mode="aspectFill"
        @error="$emit('cover-error')"
      />
      <view v-else class="cover-placeholder">
        <text>{{ noCoverLabel }}</text>
      </view>
    </view>
    <view class="body">
      <view class="title-row">
        <text class="name">{{ title }}</text>
        <StatusChip v-if="unreadLabel" tone="danger" :label="unreadLabel" />
      </view>
      <view class="sub-row">
        <text class="order-no">{{ orderNo }}</text>
        <text class="customer">{{ customer }}</text>
      </view>
      <view class="foot-row">
        <text class="due">{{ delivery }}</text>
        <view class="chips">
          <StatusChip tone="warehouse" :label="stageLabel" />
          <StatusChip
            v-if="arrivalLabel"
            :tone="arrivalTone"
            :label="arrivalLabel"
          />
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import StatusChip from '../app/StatusChip.vue'

defineProps({
  title: { type: String, default: '' },
  orderNo: { type: String, default: '-' },
  customer: { type: String, default: '-' },
  delivery: { type: String, default: '' },
  stageLabel: { type: String, default: '-' },
  coverUrl: { type: String, default: '' },
  coverFailed: { type: Boolean, default: false },
  noCoverLabel: { type: String, default: '' },
  unreadLabel: { type: String, default: '' },
  arrivalLabel: { type: String, default: '' },
  arrivalTone: { type: String, default: 'warn' },
})
defineEmits(['click', 'cover-error'])
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.item {
  display: flex;
  gap: $rw-space-lg;
  padding: $rw-space-lg;
  margin-bottom: $rw-space-lg;
  background: $rw-paper;
  border-radius: $rw-radius-card;
  box-sizing: border-box;
}
.cover-wrap {
  width: 140rpx;
  height: 140rpx;
  flex-shrink: 0;
  border-radius: $rw-radius-control;
  overflow: hidden;
  background: $rw-secondary-bg;
}
.cover-img {
  width: 140rpx;
  height: 140rpx;
  display: block;
}
.cover-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: $rw-space-xs;
  box-sizing: border-box;
  text-align: center;
  font-size: 20rpx;
  color: $rw-muted;
  line-height: 1.3;
}
.body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8rpx;
}
.title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: $rw-space-sm;
}
.name {
  flex: 1;
  min-width: 0;
  font-size: $rw-font-section;
  font-weight: 600;
  color: $rw-text;
  line-height: 1.35;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  word-break: break-word;
}
.sub-row {
  display: flex;
  justify-content: space-between;
  gap: $rw-space-sm;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.order-no {
  font-weight: 600;
  color: $rw-brand;
  flex-shrink: 0;
}
.customer {
  flex: 1;
  min-width: 0;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.foot-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $rw-space-sm;
  margin-top: 4rpx;
}
.due {
  font-size: $rw-font-aux;
  color: $rw-muted;
  flex-shrink: 0;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: $rw-space-xs;
}
</style>
