<template>
  <AppPage tab>
    <view class="card hero">
      <view class="avatar" :style="profileAvatarStyle" @click="chooseAvatar">
        <image v-if="user?.avatar_url" class="avatar-img" :src="user.avatar_url" mode="aspectFill" />
        <text v-else>{{ avatarLetter }}</text>
      </view>
      <view class="hero-text">
        <text class="username">{{ displayName }}</text>
        <text class="role">{{ roleLabel }}</text>
        <text class="email">{{ user?.email || '-' }}</text>
      </view>
      <view class="avatar-actions">
        <button class="avatar-btn" size="mini" @click="chooseAvatar">{{ t('profile.avatarChange') }}</button>
        <button v-if="user?.avatar_url" class="avatar-btn danger" size="mini" @click="removeAvatar">
          {{ t('profile.avatarRemove') }}
        </button>
      </view>
    </view>

    <view class="section">
      <text class="section-title">{{ t('profile.workSection') }}</text>
      <view class="card">
        <view v-if="showWorkbench" class="row clickable" @click="onWorkbench">
          <text class="label">{{ t('workbench.title') }}</text>
          <view class="entry-side">
            <text v-if="workbenchBadge" class="badge">{{ workbenchBadge }}</text>
            <text class="value link">></text>
          </view>
        </view>
        <view v-if="showCustomers" class="row clickable" @click="onCustomers">
          <text class="label">{{ t('customers.title') }}</text>
          <text class="value link">></text>
        </view>
        <view class="row clickable" @click="onNotifications">
          <text class="label">{{ t('nav.notifications') }}</text>
          <view class="entry-side">
            <text v-if="notifyUnreadCount > 0" class="badge">{{ notifyUnreadLabel }}</text>
            <text class="value link">></text>
          </view>
        </view>
        <view v-if="showApprovals" class="row clickable" @click="onApprovals">
          <text class="label">{{ t('approval.title') }}</text>
          <view class="entry-side">
            <text v-if="approvalTodo > 0" class="badge">{{ approvalTodoLabel }}</text>
            <text class="value link">></text>
          </view>
        </view>
      </view>
    </view>

    <view class="section">
      <text class="section-title">{{ t('profile.settingsSection') }}</text>
      <view class="card">
        <view class="row clickable" @click="onToggleLang">
          <text class="label">{{ t('profile.language') }}</text>
          <text class="value link">
            {{ locale === 'ko-KR' ? t('common.langZh') : t('common.langKo') }}
          </text>
        </view>
        <view class="row">
          <text class="label">{{ t('profile.pushStatus') }}</text>
          <text class="value">{{ t(statusLabelKey) }}</text>
        </view>
        <view class="push-actions">
          <button
            v-if="systemPermission === 'denied'"
            class="push-btn"
            size="mini"
            @click="openSystemSettings"
          >
            {{ t('profile.pushOpenSettings') }}
          </button>
          <button
            v-if="registerStatus === 'failed' || registerStatus === 'idle'"
            class="push-btn"
            size="mini"
            :loading="registerStatus === 'loading'"
            @click="onRetryPush"
          >
            {{ t('profile.pushRetry') }}
          </button>
        </view>
      </view>
    </view>

    <button class="logout-btn" @click="onLogout">{{ t('common.logout') }}</button>
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  approvalSummaryApi,
  meApi,
  meAvatarDeleteApi,
  meAvatarUploadApi,
  notificationUnreadCountApi,
  orderAttentionApi,
} from '../../api/index.js'
import AppPage from '../../components/app/AppPage.vue'
import { useNotificationSettings } from '../../composables/useNotificationSettings.js'
import { setNavTitle, syncTabBarLocale, toggleLocale } from '../../i18n/index.js'
import { logoutAndReset } from '../../services/sessionLifecycle.js'
import { getUser, isLoggedIn, setAuth } from '../../stores/auth.js'
import { isCustomer } from '../../utils/permissions.js'
import { notifyUnreadCount, refreshApprovalTabBadge, syncNotifyTabBadge } from '../../utils/tabBar.js'

const { t, locale } = useI18n()
const user = ref(getUser())
const approvalTodo = ref(0)
const workbenchAttention = ref(0)
const {
  systemPermission,
  registerStatus,
  statusLabelKey,
  refreshLocalFlags,
  probeSystemPermission,
  retryRegister,
  openSystemSettings,
} = useNotificationSettings()

const avatarLetter = computed(() => {
  const name = user.value?.first_name || user.value?.username || '?'
  return String(name).trim().slice(0, 1).toUpperCase() || '?'
})

const displayName = computed(() => user.value?.first_name || user.value?.username || '-')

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
const showWorkbench = computed(() => user.value && !isCustomer(user.value))
const showCustomers = computed(() => user.value && !isCustomer(user.value))

const notifyUnreadLabel = computed(() => {
  const count = Number(notifyUnreadCount.value) || 0
  if (count <= 0) return ''
  return count > 99 ? '99+' : String(count)
})

const approvalTodoLabel = computed(() => {
  const count = Number(approvalTodo.value) || 0
  if (count <= 0) return ''
  return count > 99 ? '99+' : String(count)
})

const workbenchBadge = computed(() => {
  const count = Number(workbenchAttention.value) || 0
  if (count <= 0) return ''
  return count > 99 ? '99+' : String(count)
})

function onWorkbench() {
  uni.navigateTo({ url: '/pages/workbench/index' })
}

function onCustomers() {
  uni.navigateTo({ url: '/pages/customers/index' })
}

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

async function loadApprovalTodo() {
  const role = user.value?.role
  if (role !== 'admin' && role !== 'purchase') {
    approvalTodo.value = 0
    return
  }
  try {
    const res = await approvalSummaryApi()
    approvalTodo.value = Number(res.data?.todo_count) || 0
  } catch {
    approvalTodo.value = 0
  }
}

async function loadWorkbenchAttention() {
  if (!showWorkbench.value) {
    workbenchAttention.value = 0
    return
  }
  try {
    const res = await orderAttentionApi({ limit: 0 })
    const s = res.data?.summary || {}
    workbenchAttention.value =
      Number(s.delivery_overdue || 0) +
      Number(s.delivery_today || 0) +
      Number(s.delivery_soon || 0) +
      Number(s.milestone_overdue || 0) +
      Number(s.milestone_soon || 0)
  } catch {
    workbenchAttention.value = 0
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

async function onRetryPush() {
  const ok = await retryRegister()
  if (!ok) {
    uni.showToast({ title: t('profile.pushRegisterFailed'), icon: 'none' })
  }
}

function onLogout() {
  uni.showModal({
    title: t('common.logout'),
    content: t('profile.logoutConfirm'),
    success(res) {
      if (!res.confirm) return
      logoutAndReset({ goLogin: true, keepPendingNotification: false })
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
    applyMe(res.data)
  } catch {
    /* keep cached user */
  }
  refreshLocalFlags()
  probeSystemPermission()
  loadNotifyUnread()
  loadApprovalTodo()
  loadWorkbenchAttention()
  refreshApprovalTabBadge()
}

onShow(() => {
  setNavTitle('nav.profile')
  syncTabBarLocale()
  reload()
})
</script>

<style scoped>
.hero {
  display: flex;
  flex-wrap: wrap;
  gap: 20rpx;
  align-items: center;
  margin-bottom: 20rpx;
}
.avatar {
  width: 112rpx;
  height: 112rpx;
  border-radius: 50%;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 40rpx;
  font-weight: 700;
}
.avatar-img {
  width: 100%;
  height: 100%;
}
.hero-text {
  flex: 1;
  min-width: 240rpx;
}
.username {
  display: block;
  font-size: 34rpx;
  font-weight: 700;
  color: #1a3a4a;
  word-break: break-word;
}
.role,
.email {
  display: block;
  margin-top: 6rpx;
  font-size: 24rpx;
  color: #7a8a94;
  word-break: break-word;
}
.avatar-actions {
  width: 100%;
  display: flex;
  gap: 12rpx;
}
.avatar-btn {
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.avatar-btn.danger {
  color: #b91c1c !important;
}
.section {
  margin-bottom: 20rpx;
}
.section-title {
  display: block;
  margin: 8rpx 8rpx 12rpx;
  font-size: 24rpx;
  color: #889;
  font-weight: 600;
}
.card {
  background: #fff;
  border-radius: 14rpx;
  padding: 8rpx 24rpx;
}
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16rpx;
  padding: 28rpx 0;
  border-bottom: 1px solid #eef2f4;
}
.row:last-child {
  border-bottom: none;
}
.label {
  font-size: 28rpx;
  color: #334;
}
.value {
  font-size: 26rpx;
  color: #7a8a94;
}
.value.link {
  color: #126b62;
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
.push-actions {
  display: flex;
  gap: 12rpx;
  padding-bottom: 20rpx;
}
.push-btn {
  background: #e6f4f2 !important;
  color: #126b62 !important;
}
.logout-btn {
  margin-top: 40rpx;
  background: #fde8e8 !important;
  color: #b91c1c !important;
  border-radius: 12rpx !important;
}
</style>
