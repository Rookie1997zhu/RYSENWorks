<template>
  <view class="files">
    <view class="attachments-head">
      <text class="attachments-title">{{ title }}</text>
      <view v-if="canUpload" class="upload-actions">
        <button
          class="upload-btn"
          size="mini"
          :disabled="busy"
          @click="$emit('create-folder')"
        >
          {{ newFolderLabel }}
        </button>
        <button
          class="upload-btn"
          size="mini"
          :loading="uploadingFile"
          :disabled="busy"
          @click="$emit('upload-file')"
        >
          {{ uploadFileLabel }}
        </button>
        <button
          class="upload-btn"
          size="mini"
          :loading="uploadingImage"
          :disabled="busy"
          @click="$emit('upload-image')"
        >
          {{ uploadImageLabel }}
        </button>
      </view>
    </view>

    <view class="stage-tabs">
      <view
        v-for="stage in stages"
        :key="stage"
        class="stage-tab"
        :class="{ active: selectedStage === stage }"
        @click="$emit('select-stage', stage)"
      >
        <text>{{ stageLabelFn(stage) }}</text>
        <text v-if="countFn(stage) > 0" class="stage-count">{{ countFn(stage) }}</text>
      </view>
    </view>

    <scroll-view scroll-x class="breadcrumb" enable-flex>
      <text
        v-for="(crumb, idx) in breadcrumbs"
        :key="crumb.id == null ? 'root' : crumb.id"
        class="crumb"
        :class="{ current: idx === breadcrumbs.length - 1 }"
        @click="$emit('enter-folder', crumb.id)"
      >
        {{ crumb.name }}<text v-if="idx < breadcrumbs.length - 1" class="crumb-sep"> / </text>
      </text>
    </scroll-view>

    <view v-if="loading" class="empty">{{ loadingLabel }}</view>
    <view v-else-if="!folders.length && !attachments.length" class="empty">{{ emptyLabel }}</view>
    <template v-else>
      <view v-for="folder in folders" :key="'f-' + folder.id" class="folder-row">
        <view class="folder-main" @click="$emit('enter-folder', folder.id)">
          <text class="folder-icon">📁</text>
          <text class="folder-name">{{ folder.name }}</text>
        </view>
        <text v-if="canUpload" class="row-more" @click.stop="$emit('folder-more', folder)">
          {{ moreLabel }}
        </text>
      </view>
      <view v-for="item in attachments" :key="'a-' + item.id" class="attachment-row">
        <view class="attachment-main" @click="$emit('preview', item)">
          <text class="attachment-name">{{ item.original_name }}</text>
          <view class="attachment-meta">
            <text>{{ item.uploaded_by_name || '-' }}</text>
            <text>{{ formatTimeFn(item.created_at) }}</text>
          </view>
          <view v-if="item.review_status && item.review_status !== 'none'" class="review-row">
            <text class="review-badge" :class="item.review_status">{{ reviewLabelFn(item.review_status) }}</text>
            <text v-if="item.review_status === 'rejected' && item.reject_reason" class="reject-reason">
              {{ rejectReasonLabel }}：{{ item.reject_reason }}
            </text>
          </view>
        </view>
        <view class="attachment-actions">
          <button
            v-if="canReviewFn(item)"
            class="act-btn ok"
            size="mini"
            :disabled="reviewBusyId === item.id"
            @click.stop="$emit('approve', item)"
          >
            {{ approveLabel }}
          </button>
          <button
            v-if="canReviewFn(item)"
            class="act-btn danger"
            size="mini"
            :disabled="reviewBusyId === item.id"
            @click.stop="$emit('reject', item)"
          >
            {{ rejectLabel }}
          </button>
          <text
            v-if="canUpload || canDeleteFn(item)"
            class="row-more"
            @click.stop="$emit('attachment-more', item)"
          >
            {{ moreLabel }}
          </text>
        </view>
      </view>
    </template>
  </view>
</template>

<script setup>
defineProps({
  title: { type: String, default: '' },
  stages: { type: Array, default: () => [] },
  selectedStage: { type: String, default: '' },
  breadcrumbs: { type: Array, default: () => [] },
  folders: { type: Array, default: () => [] },
  attachments: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  canUpload: { type: Boolean, default: false },
  uploadingFile: { type: Boolean, default: false },
  uploadingImage: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  reviewBusyId: { type: [Number, String], default: null },
  stageLabelFn: { type: Function, required: true },
  countFn: { type: Function, required: true },
  formatTimeFn: { type: Function, required: true },
  reviewLabelFn: { type: Function, required: true },
  canReviewFn: { type: Function, required: true },
  canDeleteFn: { type: Function, required: true },
  newFolderLabel: { type: String, default: '' },
  uploadFileLabel: { type: String, default: '' },
  uploadImageLabel: { type: String, default: '' },
  loadingLabel: { type: String, default: '' },
  emptyLabel: { type: String, default: '' },
  moreLabel: { type: String, default: '' },
  approveLabel: { type: String, default: '' },
  rejectLabel: { type: String, default: '' },
  rejectReasonLabel: { type: String, default: '' },
})
defineEmits([
  'create-folder',
  'upload-file',
  'upload-image',
  'select-stage',
  'enter-folder',
  'folder-more',
  'preview',
  'approve',
  'reject',
  'attachment-more',
])
</script>

<style scoped>
.files {
  margin: 16rpx 24rpx 0;
  padding: 24rpx;
  background: #fff;
  border-radius: 14rpx;
}
.attachments-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 12rpx;
  margin-bottom: 16rpx;
}
.attachments-title {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.upload-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
}
.upload-btn {
  background: #e6f4f2 !important;
  color: #126b62 !important;
}
.stage-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
  margin-bottom: 12rpx;
}
.stage-tab {
  padding: 10rpx 18rpx;
  border-radius: 999rpx;
  background: #f0f3f5;
  font-size: 24rpx;
  color: #667;
  display: inline-flex;
  gap: 8rpx;
  align-items: center;
}
.stage-tab.active {
  background: #126b62;
  color: #fff;
}
.stage-count {
  font-size: 20rpx;
}
.breadcrumb {
  white-space: nowrap;
  margin-bottom: 12rpx;
}
.crumb {
  font-size: 24rpx;
  color: #126b62;
}
.crumb.current {
  color: #334;
  font-weight: 600;
}
.crumb-sep {
  color: #889;
}
.empty {
  text-align: center;
  padding: 40rpx 12rpx;
  color: #889;
  font-size: 26rpx;
}
.folder-row,
.attachment-row {
  display: flex;
  justify-content: space-between;
  gap: 12rpx;
  padding: 18rpx 0;
  border-bottom: 1px solid #eef2f4;
}
.folder-main,
.attachment-main {
  flex: 1;
  min-width: 0;
}
.folder-icon {
  margin-right: 8rpx;
}
.folder-name,
.attachment-name {
  font-size: 28rpx;
  color: #222;
  word-break: break-all;
}
.attachment-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 6rpx;
  font-size: 22rpx;
  color: #889;
}
.review-row {
  margin-top: 8rpx;
}
.review-badge {
  font-size: 22rpx;
  padding: 2rpx 10rpx;
  border-radius: 6rpx;
}
.review-badge.pending {
  background: #fff3e0;
  color: #a15c07;
}
.review-badge.approved {
  background: #e5f6ec;
  color: #1a7a45;
}
.review-badge.rejected {
  background: #fde8e8;
  color: #b91c1c;
}
.reject-reason {
  display: block;
  margin-top: 6rpx;
  font-size: 22rpx;
  color: #b91c1c;
}
.attachment-actions {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
  align-items: flex-end;
}
.act-btn.ok {
  background: #e5f6ec !important;
  color: #1a7a45 !important;
}
.act-btn.danger {
  background: #fde8e8 !important;
  color: #b91c1c !important;
}
.row-more {
  font-size: 24rpx;
  color: #126b62;
}
</style>
