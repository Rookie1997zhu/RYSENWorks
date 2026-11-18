<template>
  <AppPage>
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

    <view class="filters">
      <text
        v-for="item in filters"
        :key="item.id"
        class="chip"
        :class="{ active: filterId === item.id }"
        @click="setFilter(item.id)"
      >
        {{ item.label }}
        <text v-if="item.badge > 0" class="chip-badge">{{ item.badge > 99 ? '99+' : item.badge }}</text>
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
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  notificationListApi,
  notificationReadAllApi,
  notificationReadApi,
  notificationUnreadCountApi,
} from '../../api/index.js'
import AppPage from '../../components/app/AppPage.vue'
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
const filterId = ref('all')
const mentionUnread = ref(0)
const replyUnread = ref(0)
const totalUnread = ref(0)

const filters = computed(() => [
  { id: 'all', label: t('notifications.filterAll'), badge: 0 },
  { id: 'unread', label: t('notifications.filterUnread'), badge: totalUnread.value },
  { id: 'mention', label: t('notifications.filterMention'), badge: mentionUnread.value },
  { id: 'reply', label: t('notifications.filterReply'), badge: replyUnread.value },
])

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

function listParams(nextPage) {
  const params = { page: nextPage, page_size: pageSize }
  if (filterId.value === 'unread') params.unread_only = '1'
  if (filterId.value === 'mention') params.event_types = 'mention'
  if (filterId.value === 'reply') params.event_types = 'reply'
  return params
}

function setFilter(id) {
  if (filterId.value === id) return
  filterId.value = id
  reload()
}

async function loadPage(nextPage, append = false) {
  if (append) {
    loadingMore.value = true
  } else {
    loading.value = true
  }
  try {
    const res = await notificationListApi(listParams(nextPage))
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
    const data = res.data || {}
    totalUnread.value = Number(data.unread || data.total || 0)
    mentionUnread.value = Number(data.mention_unread || 0)
    replyUnread.value = Number(data.reply_unread || 0)
    syncNotifyTabBadge(totalUnread.value)
  } catch {
    syncNotifyTabBadge(0)
  }
}

async function reload() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  await Promise.all([loadPage(1, false), syncUnreadBadge()])
}

async function onMarkAllRead() {
  if (markingAll.value) return
  markingAll.value = true
  try {
    await notificationReadAllApi()
    uni.showToast({ title: t('notifications.markAllDone'), icon: 'none' })
    await reload()
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.requestFailed'), icon: 'none' })
  } finally {
    markingAll.value = false
  }
}

async function openNotification(item) {
  if (!item?.is_read) {
    try {
      await notificationReadApi(item.id)
      item.is_read = true
      syncUnreadBadge()
    } catch {
      /* continue open */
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
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16rpx;
}
.toolbar-title {
  font-size: 32rpx;
  font-weight: 700;
  color: #1a3a4a;
}
.mark-all {
  font-size: 26rpx;
  color: #126b62;
}
.mark-all.disabled {
  opacity: 0.5;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx;
  margin-bottom: 16rpx;
}
.chip {
  padding: 10rpx 18rpx;
  border-radius: 999rpx;
  background: #fff;
  font-size: 24rpx;
  color: #667;
}
.chip.active {
  background: #126b62;
  color: #fff;
}
.chip-badge {
  margin-left: 6rpx;
  font-size: 20rpx;
}
.row {
  background: #fff;
  border-radius: 14rpx;
  padding: 22rpx;
  margin-bottom: 16rpx;
  border-left: 6rpx solid transparent;
}
.row.unread {
  border-left-color: #c45c4a;
}
.row-top {
  display: flex;
  justify-content: space-between;
  gap: 12rpx;
}
.row-top-left {
  display: flex;
  align-items: center;
  gap: 8rpx;
  flex-wrap: wrap;
}
.dot {
  width: 12rpx;
  height: 12rpx;
  border-radius: 50%;
  background: #c45c4a;
}
.event {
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
.order-no {
  display: block;
  margin-top: 10rpx;
  font-size: 28rpx;
  font-weight: 600;
  color: #126b62;
}
.summary {
  display: block;
  margin-top: 8rpx;
  font-size: 26rpx;
  color: #334;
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
  font-size: 26rpx;
}
</style>
