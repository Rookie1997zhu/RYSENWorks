<template>
  <view class="page">
    <view class="card hero">
      <view class="avatar" :style="profileAvatarStyle" @click="chooseAvatar">
        <image v-if="user?.avatar_url" class="avatar-img" :src="user.avatar_url" mode="aspectFill" />
        <text v-else>{{ avatarLetter }}</text>
      </view>
      <button class="avatar-btn" size="mini" @click="chooseAvatar">{{ t('profile.avatarChange') }}</button>
      <button v-if="user?.avatar_url" class="avatar-btn danger" size="mini" @click="removeAvatar">
        {{ t('profile.avatarRemove') }}
      </button>
      <text class="username">{{ user?.username || '-' }}</text>
      <text class="role">{{ roleLabel }}</text>
    </view>

    <view class="card">
      <view class="row">
        <text class="label">{{ t('profile.name') }}</text>
        <text class="value">{{ user?.first_name || '-' }}</text>
      </view>
      <view class="row">
        <text class="label">{{ t('profile.email') }}</text>
        <text class="value">{{ user?.email || '-' }}</text>
      </view>
      <view class="row">
        <text class="label">{{ t('profile.wechat') }}</text>
        <text class="value">
          {{ user?.wechat_bound ? t('profile.wechatBound') : t('profile.wechatUnbound') }}
        </text>
      </view>
    </view>

    <view class="card">
      <view class="notify-head">
        <text class="notify-title">{{ t('profile.notifyTitle') }}</text>
        <button
          class="notify-btn"
          size="mini"
          :loading="enablingNotify"
          :disabled="!user?.wechat_bound || enablingNotify"
          @click="onEnableNotify"
        >
          {{ t('profile.notifyEnable') }}
        </button>
      </view>
      <text v-if="!user?.wechat_bound" class="notify-tip">{{ t('profile.notifyNeedBind') }}</text>
      <view v-for="item in subscribeTemplates" :key="item.key" class="row">
        <text class="label">{{ notifyLabel(item.key) }}</text>
        <text class="value">{{ item.remaining || 0 }}</text>
      </view>
    </view>

    <view class="card">
      <view class="row clickable" @click="onNotifications">
        <text class="label">{{ t('nav.notifications') }}</text>
        <view class="entry-side">
          <text v-if="notifyUnreadCount > 0" class="badge">{{ notifyUnreadLabel }}</text>
          <text class="value link">></text>
        </view>
      </view>
      <view v-if="showApprovals" class="row clickable" @click="onApprovals">
        <text class="label">{{ t('approval.title') }}</text>
        <text class="value link">></text>
      </view>
    </view>

    <view class="card">
      <view class="row clickable" @click="onToggleLang">
        <text class="label">{{ t('profile.language') }}</text>
        <text class="value link">
          {{ locale === 'ko-KR' ? t('common.langZh') : t('common.langKo') }}
        </text>
      </view>
    </view>

    <button class="logout-btn" @click="onLogout">{{ t('common.logout') }}</button>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { meApi, meAvatarDeleteApi, meAvatarUploadApi, notificationUnreadCountApi, wechatSubscribeTemplatesApi } from '../../api/index.js'
import { setNavTitle, syncTabBarLocale, toggleLocale } from '../../i18n/index.js'
import { clearAuth, getUser, isLoggedIn, setAuth } from '../../stores/auth.js'
import { isCustomer } from '../../utils/permissions.js'
import { requestSubscribe } from '../../utils/subscribe.js'
import { notifyUnreadCount, refreshApprovalTabBadge, syncNotifyTabBadge } from '../../utils/tabBar.js'

const { t, locale } = useI18n()
const user = ref(getUser())
const subscribeTemplates = ref([])
const enablingNotify = ref(false)

const avatarLetter = computed(() => {
  const name = user.value?.first_name || user.value?.username || '?'
  return String(name).trim().slice(0, 1).toUpperCase() || '?'
})

const profileAvatarStyle = computed(() => {
  if (user.value?.avatar_url) return {}
  const colors = ['#0f766e', '#1d4ed8', '#b45309', '#7c3aed', '#be123c', '#0369a1']
  const index = Number(user.value?.id) || 0
  return { background: colors[Math.abs(index) % colors.length] }
})

function applyMe(data) {
  if (!data) return
  user.value = data
  setAuth({ user: data })
}

function chooseAvatar() {
  uni.chooseImage({
    count: 1,
    sizeType: ['compressed'],
    sourceType: ['album', 'camera'],
    success: async (res) => {
      const filePath = res.tempFilePaths && res.tempFilePaths[0]
      if (!filePath) return
      try {
        const uploaded = await meAvatarUploadApi(filePath)
        applyMe(uploaded.data)
        uni.showToast({ title: t('profile.avatarUpdated'), icon: 'none' })
      } catch (err) {
        uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
      }
    },
  })
}

async function removeAvatar() {
  try {
    const res = await meAvatarDeleteApi()
    applyMe(res.data)
    uni.showToast({ title: t('profile.avatarRemoved'), icon: 'none' })
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  }
}

const roleLabel = computed(() => {
  const role = user.value?.role
  return role ? t(`roles.${role}`) : '-'
})

const showApprovals = computed(() => user.value && !isCustomer(user.value))

const notifyUnreadLabel = computed(() => {
  const count = Number(notifyUnreadCount.value) || 0
  if (count <= 0) return ''
  return count > 99 ? '99+' : String(count)
})

function onNotifications() {
  uni.navigateTo({ url: '/pages/notifications/index' })
}

async function loadNotifyUnread() {
  try {
    const res = await notificationUnreadCountApi()
    syncNotifyTabBadge(res.data?.unread || 0)
  } catch {
    syncNotifyTabBadge(0)
  }
}

function onApprovals() {
  uni.navigateTo({ url: '/pages/approvals/index' })
}

function notifyLabel(key) {
  if (key === 'comment') return t('profile.notifyComment')
  if (key === 'upload') return t('profile.notifyUpload')
  if (key === 'advance') return t('profile.notifyAdvance')
  return key
}

function onToggleLang() {
  toggleLocale()
  setNavTitle('nav.profile')
  syncTabBarLocale()
}

function onLogout() {
  uni.showModal({
    title: t('common.logout'),
    content: t('profile.logoutConfirm'),
    success(res) {
      if (!res.confirm) return
      clearAuth()
      uni.reLaunch({ url: '/pages/login/index' })
    },
  })
}

async function loadSubscribeTemplates() {
  if (!user.value?.wechat_bound) {
    subscribeTemplates.value = []
    return
  }
  try {
    const res = await wechatSubscribeTemplatesApi()
    subscribeTemplates.value = res.data?.templates || []
  } catch {
    subscribeTemplates.value = []
  }
}

async function onEnableNotify() {
  if (!user.value?.wechat_bound) return
  enablingNotify.value = true
  try {
    subscribeTemplates.value = await requestSubscribe({ silent: false })
  } catch (err) {
    if (err?.code === 'WECHAT_NOT_BOUND') {
      uni.showToast({ title: t('profile.notifyNeedBind'), icon: 'none' })
    }
  } finally {
    enablingNotify.value = false
  }
}

async function reload() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  try {
    const res = await meApi()
    if (res.data) {
      user.value = res.data
      setAuth({ user: res.data })
    }
  } catch {
    user.value = getUser()
  }
  await loadSubscribeTemplates()
  await loadNotifyUnread()
}

onShow(() => {
  setNavTitle('nav.profile')
  syncTabBarLocale()
  reload().finally(() => {
    refreshApprovalTabBadge()
  })
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx 28rpx calc(120rpx + env(safe-area-inset-bottom));
  background: #f4f6f8;
  box-sizing: border-box;
}
.card {
  background: #fff;
  border-radius: 14rpx;
  padding: 8rpx 28rpx;
  margin-bottom: 20rpx;
}
.hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 40rpx 28rpx 36rpx;
}
.avatar {
  width: 112rpx;
  height: 112rpx;
  border-radius: 50%;
  background: #1a3a4a;
  color: #fff;
  font-size: 44rpx;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 16rpx;
  overflow: hidden;
}
.avatar-img {
  width: 112rpx;
  height: 112rpx;
}
.avatar-btn {
  margin-bottom: 12rpx;
  background: #1a3a4a !important;
  color: #fff !important;
}
.avatar-btn.danger {
  background: #fff !important;
  color: #b91c1c !important;
}
.username {
  font-size: 34rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.role {
  margin-top: 8rpx;
  font-size: 26rpx;
  color: #7a8a94;
}
.notify-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16rpx;
  padding: 20rpx 0 8rpx;
}
.notify-title {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.notify-btn {
  background: #1a3a4a !important;
  color: #fff !important;
}
.notify-tip {
  display: block;
  padding-bottom: 12rpx;
  font-size: 24rpx;
  color: #889;
}
.entry-side {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.badge {
  min-width: 36rpx;
  padding: 0 10rpx;
  height: 36rpx;
  line-height: 36rpx;
  text-align: center;
  background: #c45c4a;
  color: #fff;
  border-radius: 18rpx;
  font-size: 22rpx;
}
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24rpx;
  padding: 28rpx 0;
  border-bottom: 1px solid #eef2f5;
}
.row:last-child {
  border-bottom: none;
}
.row.clickable:active {
  opacity: 0.7;
}
.label {
  font-size: 28rpx;
  color: #5a6f7a;
  flex-shrink: 0;
}
.value {
  font-size: 28rpx;
  color: #1a3a4a;
  text-align: right;
  word-break: break-all;
}
.value.link {
  color: #1a6f8a;
}
.logout-btn {
  margin-top: 24rpx;
  background: #fff !important;
  color: #c45c4a !important;
  border-radius: 14rpx !important;
  font-size: 30rpx !important;
}
</style>
