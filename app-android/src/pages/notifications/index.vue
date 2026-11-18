<template>
  <view class="page">
    <view class="toolbar">
      <text class="toolbar-title">{{ t('notifications.title') }}</text>
      <text
        v-if="items.length"
        class="mark-all"
        :class="{ disabled: markingAll }"
        @click="onMarkAllRead"
      >
        {{ t('notifications.markAllRead') }}
      </text>
    </view>

    <view v-if="loading && !items.length" class="empty">{{ t('common.loading') }}</view>
    <view v-else-if="!items.length" class="empty">{{ t('notifications.empty') }}</view>

    <view
      v-for="item in items"
      :key="item.id"
      class="row"
      :class="{ unread: !item.is_read }"
      @click="openNotification(item)"
    >
      <view class="row-top">
        <view class="row-top-left">
          <view v-if="!item.is_read" class="dot" />
          <text class="event">{{ eventLabel(item.event_type) }}</text>
          <text class="stage-tag">{{ stageLabel(item.stage) }}</text>
        </view>
        <text class="time">{{ formatTime(item.created_at) }}</text>
      </view>
      <text class="order-no">{{ item.order_no || '-' }}</text>
      <text class="summary">{{ item.summary || '-' }}</text>
      <text class="actor">{{ item.actor_name || '-' }}</text>
    </view>

    <view v-if="loadingMore" class="footer">{{ t('common.loading') }}</view>
    <view v-else-if="finished && items.length" class="footer">{{ t('notifications.noMore') }}</view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  notificationListApi,
  notificationReadAllApi,
  notificationReadApi,
  notificationUnreadCountApi,
} from '../../api/index.js'
import { setNavTitle, syncTabBarLocale } from '../../i18n/index.js'
import { isLoggedIn } from '../../stores/auth.js'
import { syncNotifyTabBadge } from '../../utils/tabBar.js'

const { t, locale } = useI18n()

const items = ref([])
const loading = ref(false)
const loadingMore = ref(false)
const markingAll = ref(false)
const page = ref(1)
const pageSize = 20
const totalPages = ref(1)
const finished = ref(false)

const EVENT_KEYS = {
  comment: 'notifications.eventComment',
  upload: 'notifications.eventUpload',
  advance: 'notifications.eventAdvance',
  rollback: 'notifications.eventRollback',
  mention: 'notifications.eventMention',
  reply: 'notifications.eventReply',
  delivery_due: 'notifications.eventDeliveryDue',
  milestone_due: 'notifications.eventMilestoneDue',
}

function stageLabel(stage) {
  if (!stage) return '-'
  return t(`stages.${stage}`)
}

function eventLabel(eventType) {
  const key = EVENT_KEYS[eventType]
  return key ? t(key) : eventType || '-'
}

function formatTime(iso) {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleString(locale.value === 'ko-KR' ? 'ko-KR' : 'zh-CN')
  } catch {
    return String(iso).replace('T', ' ').slice(0, 16)
  }
}

async function loadPage(nextPage, append = false) {
  if (append) {
    loadingMore.value = true
  } else {
    loading.value = true
  }
  try {
    const res = await notificationListApi({ page: nextPage, page_size: pageSize })
    const data = res.data || {}
    const rows = data.items || []
    const pagination = data.pagination || {}
    page.value = pagination.page || nextPage
    totalPages.value = pagination.total_pages || 1
    finished.value = page.value >= totalPages.value
    items.value = append ? [...items.value, ...rows] : rows
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
    loadingMore.value = false
    uni.stopPullDownRefresh()
  }
}

async function syncUnreadBadge() {
  try {
    const res = await notificationUnreadCountApi()
    syncNotifyTabBadge(res.data?.unread || 0)
  } catch {
    syncNotifyTabBadge(0)
  }
}

async function reload() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  finished.value = false
  await loadPage(1, false)
  await syncUnreadBadge()
}

async function onMarkAllRead() {
  if (markingAll.value) return
  markingAll.value = true
  try {
    await notificationReadAllApi()
    uni.showToast({ title: t('notifications.allRead'), icon: 'none' })
    await reload()
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.requestFailed'), icon: 'none' })
  } finally {
    markingAll.value = false
  }
}

async function openNotification(item) {
  if (!item.is_read) {
    try {
      await notificationReadApi(item.id)
      items.value = items.value.map((row) => (
        row.id === item.id ? { ...row, is_read: true } : row
      ))
    } catch {
      /* ignore read failure, still navigate */
    }
  }
  if (item.order) {
    uni.navigateTo({ url: `/pages/order-detail/index?id=${item.order}` })
  }
}

onShow(() => {
  setNavTitle('nav.notifications')
  syncTabBarLocale()
  reload()
})

onPullDownRefresh(() => {
  reload()
})

onReachBottom(() => {
  if (loading.value || loadingMore.value || finished.value) return
  loadPage(page.value + 1, true)
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx 28rpx calc(120rpx + env(safe-area-inset-bottom));
  background: #f4f6f8;
  box-sizing: border-box;
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20rpx;
}
.toolbar-title {
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.mark-all {
  font-size: 26rpx;
  color: #1a6f8a;
}
.mark-all.disabled {
  opacity: 0.5;
}
.row {
  background: #fff;
  border-radius: 14rpx;
  padding: 24rpx 28rpx;
  margin-bottom: 16rpx;
}
.row.unread {
  border-left: 6rpx solid #1a3a4a;
}
.row-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16rpx;
  margin-bottom: 10rpx;
}
.row-top-left {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  align-items: center;
}
.dot {
  width: 12rpx;
  height: 12rpx;
  border-radius: 50%;
  background: #c45c4a;
}
.event {
  font-size: 24rpx;
  color: #1a3a4a;
  font-weight: 600;
}
.stage-tag {
  font-size: 20rpx;
  color: #2a6f7a;
  background: #e8f3f5;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.time {
  font-size: 22rpx;
  color: #99a;
  flex-shrink: 0;
}
.order-no {
  display: block;
  font-size: 28rpx;
  color: #1a3a4a;
  font-weight: 500;
}
.summary {
  display: block;
  margin-top: 8rpx;
  font-size: 26rpx;
  color: #333;
  word-break: break-all;
}
.actor {
  display: block;
  margin-top: 8rpx;
  font-size: 22rpx;
  color: #889;
}
.empty,
.footer {
  text-align: center;
  padding: 40rpx;
  color: #889;
  font-size: 28rpx;
}
</style>
