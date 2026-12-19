<template>
  <view class="collab">
    <slot name="panels" />

    <view class="search-row">
      <input
        class="search-input"
        :value="search"
        :placeholder="searchPlaceholder"
        confirm-type="search"
        @input="onSearchInput"
        @confirm="$emit('search')"
      />
      <button class="search-btn" size="mini" @click="$emit('search')">{{ searchLabel }}</button>
    </view>

    <view class="comments">
      <view v-if="loading" class="empty">{{ loadingLabel }}</view>
      <view v-else-if="!comments.length" class="empty">{{ emptyLabel }}</view>
      <view v-for="c in comments" :key="c.id" class="comment">
        <view class="comment-row">
          <view class="comment-avatar" :style="avatarStyleFn(c)">
            <image
              v-if="c.author_avatar_url"
              class="comment-avatar-img"
              :src="c.author_avatar_url"
              mode="aspectFill"
            />
            <text v-else class="comment-avatar-letter">{{ avatarLetterFn(c.author_name || c.author) }}</text>
          </view>
          <view class="comment-main">
            <view class="comment-head">
              <view class="comment-head-left">
                <text class="author">{{ c.author_name || c.author }}</text>
                <text class="stage-tag">{{ stageLabelFn(c.stage) }}</text>
                <text class="time">{{ formatTimeFn(c.created_at) }}</text>
              </view>
              <text
                class="translate-btn"
                :class="{ disabled: translationMap[c.id]?.loading }"
                @click="$emit('translate', c)"
              >
                {{
                  translationMap[c.id]?.loading ? translatingLabel : translateLabel
                }}
              </text>
            </view>
            <rich-text class="content" :nodes="normalizeHtmlFn(c.content)" />
            <view v-if="translationMap[c.id]?.visible && translationMap[c.id]?.html" class="translation">
              <text class="translation-label">{{ translationLabel }}</text>
              <rich-text class="content" :nodes="normalizeHtmlFn(translationMap[c.id].html)" />
            </view>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
defineProps({
  search: { type: String, default: '' },
  comments: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  translationMap: { type: Object, default: () => ({}) },
  searchPlaceholder: { type: String, default: '' },
  searchLabel: { type: String, default: '' },
  loadingLabel: { type: String, default: '' },
  emptyLabel: { type: String, default: '' },
  translateLabel: { type: String, default: '' },
  translatingLabel: { type: String, default: '' },
  translationLabel: { type: String, default: '' },
  stageLabelFn: { type: Function, required: true },
  formatTimeFn: { type: Function, required: true },
  avatarLetterFn: { type: Function, required: true },
  avatarStyleFn: { type: Function, required: true },
  normalizeHtmlFn: { type: Function, required: true },
})
const emit = defineEmits(['update:search', 'search', 'translate'])

function onSearchInput(e) {
  emit('update:search', e.detail?.value ?? '')
}
</script>

<style scoped>
.collab {
  padding: 16rpx 24rpx 0;
}
.search-row {
  display: flex;
  gap: 12rpx;
  align-items: center;
  margin-bottom: 16rpx;
}
.search-input {
  flex: 1;
  height: 72rpx;
  padding: 0 20rpx;
  background: #fff;
  border-radius: 12rpx;
  font-size: 26rpx;
}
.search-btn {
  background: #1a3a4a !important;
  color: #fff !important;
}
.comments {
  background: #fff;
  border-radius: 14rpx;
  padding: 8rpx 20rpx 20rpx;
}
.empty {
  text-align: center;
  padding: 40rpx 20rpx;
  color: #889;
  font-size: 26rpx;
}
.comment {
  padding: 20rpx 0;
  border-bottom: 1px solid #eef2f4;
}
.comment-row {
  display: flex;
  gap: 16rpx;
}
.comment-avatar {
  width: 64rpx;
  height: 64rpx;
  border-radius: 50%;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  background: #dce8e6;
}
.comment-avatar-img {
  width: 100%;
  height: 100%;
}
.comment-avatar-letter {
  color: #fff;
  font-size: 26rpx;
  font-weight: 600;
}
.comment-main {
  flex: 1;
  min-width: 0;
}
.comment-head {
  display: flex;
  justify-content: space-between;
  gap: 12rpx;
  margin-bottom: 8rpx;
}
.comment-head-left {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
  align-items: center;
}
.author {
  font-size: 26rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.stage-tag {
  font-size: 20rpx;
  color: #126b62;
  background: #e6f4f2;
  padding: 2rpx 10rpx;
  border-radius: 6rpx;
}
.time {
  font-size: 22rpx;
  color: #889;
}
.translate-btn {
  font-size: 22rpx;
  color: #126b62;
  flex-shrink: 0;
}
.translate-btn.disabled {
  opacity: 0.5;
}
.content {
  font-size: 26rpx;
  color: #333;
  word-break: break-word;
}
.translation {
  margin-top: 12rpx;
  padding: 12rpx;
  background: #f7faf9;
  border-radius: 10rpx;
}
.translation-label {
  display: block;
  font-size: 22rpx;
  color: #5f6e77;
  margin-bottom: 6rpx;
}
</style>
