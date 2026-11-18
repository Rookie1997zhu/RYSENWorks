<template>
  <view class="overview">
    <view class="header">
      <text class="order-no">{{ order.order_no }}</text>
      <text class="name">{{ order.name || unnamedLabel }}</text>
      <view class="meta">
        <text>{{ order.customer_detail?.name || '-' }}</text>
        <text>{{ stageLabelFn(order.current_stage) }}</text>
      </view>
      <text class="dates">
        {{ startDateLabel }} {{ order.start_date || '-' }}
        · {{ deliveryLabel }} {{ order.delivery_date || '-' }}
      </text>
      <view v-if="canEdit || canDelete" class="admin-actions">
        <button v-if="canEdit" class="stage-btn ghost" size="mini" @click="$emit('edit')">{{ editLabel }}</button>
        <button
          v-if="canDelete"
          class="stage-btn danger"
          size="mini"
          :loading="deleting"
          @click="$emit('delete')"
        >
          {{ deleteLabel }}
        </button>
      </view>
    </view>

    <view class="progress">
      <view
        v-for="key in stageKeys"
        :key="key"
        class="chip"
        :class="chipClassFn(key)"
      >
        <text class="mark">{{ stageMarkFn(key) }}</text>
        <text>{{ stageLabelFn(key) }}</text>
      </view>
      <StageActions
        :show-advance="showAdvance"
        :show-rollback="showRollback"
        :advancing="advancing"
        :rolling-back="rollingBack"
        :advance-label="advanceLabel"
        :rollback-label="rollbackLabel"
        @advance="$emit('advance')"
        @rollback="$emit('rollback')"
      />
    </view>

    <slot name="arrival" />

    <view v-if="showBom" class="bom-entry" @click="$emit('open-bom')">
      <text class="bom-entry-title">{{ bomTitle }}</text>
      <text class="bom-entry-arrow">›</text>
    </view>

    <view class="image-section">
      <text class="image-section-title">{{ imagesLabel }}</text>
      <view v-if="imageHtml" class="image-body">
        <rich-text class="image-rich" :nodes="imageHtml" />
        <scroll-view v-if="imageSrcs.length" scroll-x class="image-thumbs" enable-flex>
          <image
            v-for="(src, idx) in imageSrcs"
            :key="src + '-' + idx"
            class="image-thumb"
            :src="src"
            mode="aspectFill"
            @click="$emit('preview-images', idx)"
          />
        </scroll-view>
      </view>
      <view v-else class="image-empty">{{ noImagesLabel }}</view>
    </view>
  </view>
</template>

<script setup>
import StageActions from './StageActions.vue'

defineProps({
  order: { type: Object, required: true },
  stageKeys: { type: Array, default: () => [] },
  stageLabelFn: { type: Function, required: true },
  stageMarkFn: { type: Function, required: true },
  chipClassFn: { type: Function, required: true },
  imageHtml: { type: String, default: '' },
  imageSrcs: { type: Array, default: () => [] },
  canEdit: { type: Boolean, default: false },
  canDelete: { type: Boolean, default: false },
  deleting: { type: Boolean, default: false },
  showAdvance: { type: Boolean, default: false },
  showRollback: { type: Boolean, default: false },
  advancing: { type: Boolean, default: false },
  rollingBack: { type: Boolean, default: false },
  showBom: { type: Boolean, default: false },
  unnamedLabel: { type: String, default: '' },
  startDateLabel: { type: String, default: '' },
  deliveryLabel: { type: String, default: '' },
  editLabel: { type: String, default: '' },
  deleteLabel: { type: String, default: '' },
  advanceLabel: { type: String, default: '' },
  rollbackLabel: { type: String, default: '' },
  bomTitle: { type: String, default: '' },
  imagesLabel: { type: String, default: '' },
  noImagesLabel: { type: String, default: '' },
})
defineEmits(['edit', 'delete', 'advance', 'rollback', 'open-bom', 'preview-images'])
</script>

<style scoped>
.header {
  padding: 20rpx 32rpx 28rpx;
  background: #fff;
}
.order-no {
  font-size: 32rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.name {
  display: block;
  margin-top: 8rpx;
  font-size: 28rpx;
}
.meta {
  display: flex;
  justify-content: space-between;
  margin-top: 12rpx;
  font-size: 24rpx;
  color: #7a8a94;
}
.dates {
  display: block;
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #5a6f7a;
}
.admin-actions {
  display: flex;
  gap: 12rpx;
  margin-top: 16rpx;
}
.stage-btn {
  border-radius: 10rpx !important;
}
.stage-btn.ghost {
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.stage-btn.danger {
  background: #fde8e8 !important;
  color: #b91c1c !important;
}
.progress {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx;
  padding: 20rpx 24rpx;
  background: #fff;
  border-top: 1px solid #eef;
  border-bottom: 1px solid #eef;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  padding: 8rpx 16rpx;
  border-radius: 999rpx;
  background: #f0f3f5;
  font-size: 22rpx;
  color: #667;
}
.chip.done {
  background: #e5f6ec;
  color: #1a7a45;
}
.chip.current {
  background: #e6f4f2;
  color: #126b62;
  font-weight: 600;
}
.mark {
  font-size: 20rpx;
}
.bom-entry {
  margin: 16rpx 24rpx 0;
  padding: 28rpx 24rpx;
  background: #fff;
  border-radius: 14rpx;
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.bom-entry-title {
  font-size: 28rpx;
  color: #1a3a4a;
  font-weight: 600;
}
.bom-entry-arrow {
  font-size: 36rpx;
  color: #889;
}
.image-section {
  margin: 16rpx 24rpx 0;
  padding: 24rpx;
  background: #fff;
  border-radius: 14rpx;
}
.image-section-title {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 16rpx;
}
.image-empty {
  color: #889;
  font-size: 26rpx;
}
.image-thumbs {
  margin-top: 16rpx;
  white-space: nowrap;
}
.image-thumb {
  width: 140rpx;
  height: 140rpx;
  border-radius: 10rpx;
  margin-right: 12rpx;
  display: inline-block;
}
</style>
