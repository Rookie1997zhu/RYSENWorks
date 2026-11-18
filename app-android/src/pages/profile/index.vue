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
        <text class="label">{{ t('profile.pushStatus') }}</text>
        <text class="value">
          {{ pushReady ? t('profile.pushOn') : t('profile.pushOff') }}
        </text>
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
import { meApi, meAvatarDeleteApi, meAvatarUploadApi, notificationUnreadCountApi } from '../../api/index.js'
import { setNavTitle, syncTabBarLocale, toggleLocale } from '../../i18n/index.js'
import { clearAuth, getUser, isLoggedIn, setAuth } from '../../stores/auth.js'
import { isCustomer } from '../../utils/permissions.js'
import { isPushRegistered, registerPushDevice, unregisterPushDevice } from '../../utils/push.js'
import { notifyUnreadCount, refreshApprovalTabBadge, syncNotifyTabBadge } from '../../utils/tabBar.js'

const { t, locale } = useI18n()
const user = ref(getUser())
const pushReady = ref(isPushRegistered())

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
      unregisterPushDevice()
        .catch(() => {})
        .finally(() => {
          clearAuth()
          uni.reLaunch({ url: '/pages/login/index' })
        })
    },
  })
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
  try {
    await registerPushDevice()
  } catch {
    /* ignore */
  }
  pushReady.value = isPushRegistered()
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
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 26rpx 0;
  border-bottom: 1px solid #eef1f3;
}
.row:last-child {
  border-bottom: none;
}
.row.clickable:active {
  opacity: 0.7;
}
.label {
  font-size: 28rpx;
  color: #5a6a74;
}
.value {
  font-size: 28rpx;
  color: #1a3a4a;
  max-width: 60%;
  text-align: right;
}
.value.link {
  color: #7a8a94;
}
.entry-side {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.badge {
  min-width: 32rpx;
  padding: 0 10rpx;
  height: 32rpx;
  line-height: 32rpx;
  border-radius: 16rpx;
  background: #c45c26;
  color: #fff;
  font-size: 20rpx;
  text-align: center;
}
.logout-btn {
  margin-top: 12rpx;
  background: #fff !important;
  color: #b91c1c !important;
  border-radius: 14rpx !important;
}
</style>
