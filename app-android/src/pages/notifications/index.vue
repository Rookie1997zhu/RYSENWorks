<template>
  <AppPage>
    <view class="toolbar">
      <text class="toolbar-title">{{ t('notifications.title') }}</text>
      <AppButton
        v-if="items.length"
        variant="text"
        size="mini"
        :loading="markingAll"
        :disabled="markingAll"
        @click="onMarkAllRead"
      >
        {{ t('notifications.markAllRead') }}
      </AppButton>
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
    <PageState v-else-if="!items.length" :title="t('notifications.empty')" />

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
          <StatusChip :label="stageLabel(item.stage)" tone="neutral" />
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
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import PageState from '../../components/app/PageState.vue'
import StatusChip from '../../components/app/StatusChip.vue'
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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: $rw-space-md;
}
.toolbar-title {
  font-size: $rw-font-section;
  font-weight: 700;
  color: $rw-brand;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-md;
}
.chip {
  padding: 10rpx 18rpx;
  border-radius: $rw-radius-control;
  background: $rw-paper;
  font-size: $rw-font-aux;
  color: $rw-muted;
  border: 1px solid $rw-line;
}
.chip.active {
  background: $rw-secondary-bg;
  color: $rw-accent;
  border-color: $rw-accent;
  font-weight: 600;
}
.chip-badge {
  margin-left: 6rpx;
  font-size: $rw-font-chip;
}
.row {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: 22rpx;
  margin-bottom: $rw-space-md;
  border-left: 6rpx solid transparent;
}
.row.unread {
  border-left-color: $rw-danger;
}
.row-top {
  display: flex;
  justify-content: space-between;
  gap: $rw-space-sm;
}
.row-top-left {
  display: flex;
  align-items: center;
  gap: $rw-space-xs;
  flex-wrap: wrap;
}
.dot {
  width: 12rpx;
  height: 12rpx;
  border-radius: 50%;
  background: $rw-danger;
}
.event {
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-brand;
}
.time {
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.order-no {
  display: block;
  margin-top: 10rpx;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-accent;
}
.summary {
  display: block;
  margin-top: $rw-space-xs;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.actor {
  display: block;
  margin-top: $rw-space-xs;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.empty,
.footer {
  text-align: center;
  padding: 40rpx;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
</style>
