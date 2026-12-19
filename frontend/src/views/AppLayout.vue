<template>
  <div class="layout">
    <header class="topbar">
      <router-link :to="auth.isCustomer ? '/orders' : '/dashboard'" class="brand">
        <span class="brand-mark">{{ brandInitial }}</span>
        <span class="brand-text">
          <span class="brand-name">{{ t('appName') }}</span>
          <span class="brand-sub">{{ auth.isCustomer ? t('nav.customerWorkspace') : 'OPERATIONS HUB' }}</span>
        </span>
      </router-link>

      <nav class="nav desktop-nav">
        <router-link v-for="item in primaryNav" :key="item.to" :to="item.to">{{ item.label }}</router-link>
        <template v-for="group in navGroups" :key="group.key">
          <el-dropdown v-if="group.items.length > 1" trigger="hover" popper-class="nav-menu-popper" @command="goTo">
            <button type="button" class="nav-group" :class="{ active: isGroupActive(group) }">
              <span>{{ group.label }}</span>
              <span v-if="group.badge > 0" class="badge">{{ group.badge }}</span>
              <el-icon class="nav-caret"><ArrowDown /></el-icon>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in group.items"
                  :key="item.to"
                  :command="item.to"
                  :class="{ 'nav-item-active': isActive(item.to) }"
                >
                  <span class="nav-item-label">{{ item.label }}</span>
                  <span v-if="item.badge > 0" class="nav-item-badge">{{ item.badge }}</span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <router-link v-for="item in group.items.length > 1 ? [] : group.items" :key="item.to" :to="item.to" class="notif-link">
            {{ item.label }}
            <span v-if="item.badge > 0" class="badge">{{ item.badge }}</span>
          </router-link>
        </template>
      </nav>

      <div class="nav user desktop-user">
        <el-dropdown trigger="click" @command="onUserCommand">
          <button type="button" class="icon-btn lang-btn">{{ lang === 'ko-KR' ? '한국어' : '中文' }}</button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="lang:zh-CN" :disabled="lang === 'zh-CN'">中文</el-dropdown-item>
              <el-dropdown-item command="lang:ko-KR" :disabled="lang === 'ko-KR'">한국어</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <router-link v-if="!auth.isCustomer" to="/announcements" class="icon-btn bell-btn" :title="t('announcement.title')">
          {{ t('announcement.short') }}
          <span v-if="noticeUnread > 0" class="bell-dot"></span>
        </router-link>
        <router-link to="/notifications" class="icon-btn bell-btn" :aria-label="t('nav.notifications')" :title="t('nav.notifications')">
          <el-icon><Bell /></el-icon>
          <span v-if="unread > 0" class="bell-dot"></span>
        </router-link>
        <el-dropdown trigger="click" @command="onUserCommand">
          <button type="button" class="user-chip">
            <span class="avatar">{{ userInitial }}</span>
            <span class="user-meta">
              <span class="user-label">{{ auth.user?.username }}</span>
              <span class="user-role">{{ t(`roles.${auth.user?.role}`) }}</span>
            </span>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="profile">
                {{ auth.user?.username }}
                <span class="profile-role">{{ t(`roles.${auth.user?.role}`) }}</span>
              </el-dropdown-item>
              <el-dropdown-item divided command="logout">
                <span class="logout-text">{{ t('nav.logout') }}</span>
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>

      <el-button class="menu-btn" text @click="drawerOpen = true">{{ t('nav.menu') }}</el-button>
    </header>

    <el-drawer v-model="drawerOpen" direction="rtl" size="280px" :title="t('nav.menu')">
      <nav class="drawer-nav">
        <router-link v-for="item in primaryNav" :key="item.to" :to="item.to" @click="drawerOpen = false">{{ item.label }}</router-link>
        <template v-for="group in navGroups" :key="group.key">
          <div class="drawer-group">{{ group.label }}</div>
          <router-link v-for="item in group.items" :key="item.to" :to="item.to" class="notif-link" @click="drawerOpen = false">
            {{ item.label }}
            <span v-if="item.badge > 0" class="badge">{{ item.badge }}</span>
          </router-link>
        </template>
      </nav>
      <div class="drawer-user">
        <el-select v-model="lang" size="small" style="width: 100%" @change="onLangChange">
          <el-option label="中文" value="zh-CN" />
          <el-option label="한국어" value="ko-KR" />
        </el-select>
        <router-link to="/profile" class="profile-link drawer-profile" @click="drawerOpen = false">
          {{ auth.user?.username }}
          <span class="profile-role">{{ t(`roles.${auth.user?.role}`) }}</span>
        </router-link>
        <el-button type="danger" plain style="width: 100%" @click="logoutFromDrawer">{{ t('nav.logout') }}</el-button>
      </div>
    </el-drawer>

    <main>
      <router-view />
    </main>
    <AnnouncementPopup v-if="popupUserId" :user-id="popupUserId" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDown, Bell } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import AnnouncementPopup from '@/components/AnnouncementPopup.vue'
import { useAnnouncementUnread } from '@/composables/useAnnouncementUnread'
import { notificationUnreadApi } from '@/api'
import { setLocale } from '@/i18n'
import { startApprovalTodoPolling, stopApprovalTodoPolling, useApprovalTodo } from '@/composables/useApprovalTodo'
import { startArrivalUnreadPolling, stopArrivalUnreadPolling, useArrivalUnread } from '@/composables/useArrivalUnread'

const { t, locale } = useI18n()
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const unread = ref(0)
const { unreadCount: noticeUnread, refresh: loadNoticeUnread } = useAnnouncementUnread()
// 会话确认过身份后才挂弹窗，客户账号不挂
const popupUserId = ref(null)
const { todoCount } = useApprovalTodo()
const { unreadCount: arrivalUnread } = useArrivalUnread()
const lang = ref(locale.value)
const drawerOpen = ref(false)

async function loadUnread() {
  try {
    const res = await notificationUnreadApi()
    unread.value = res.data.unread || 0
  } catch {
    unread.value = 0
  }
}

const brandInitial = computed(() => String(t('appName') || 'R').charAt(0).toUpperCase())
const userInitial = computed(() => String(auth.user?.username || '?').charAt(0).toUpperCase())

const primaryNav = computed(() => {
  const items = []
  if (!auth.isCustomer) items.push({ to: '/dashboard', label: t('nav.dashboard') })
  items.push({ to: '/orders', label: auth.isCustomer ? t('nav.myOrders') : t('nav.orders') })
  items.push({ to: '/schedule', label: auth.isCustomer ? t('nav.mySchedule') : t('nav.schedule') })
  return items
})

// 前三项之外的菜单按组合并为下拉；某组只剩一项时直接平铺显示
const navGroups = computed(() => {
  const staff = !auth.isCustomer
  const groups = [
    {
      key: 'business',
      label: t('nav.groupBusiness'),
      items: [
        auth.canViewInventory && { to: '/inventory', label: t('nav.inventory') },
        staff && { to: '/arrivals', label: t('nav.arrivals'), badge: arrivalUnread.value },
        staff && { to: '/logistics', label: t('nav.logistics') },
        staff && { to: '/hs-codes', label: t('nav.hsCodes') },
        auth.isAdmin && { to: '/accounting', label: t('nav.accounting') },
      ],
    },
    {
      key: 'collab',
      label: t('nav.groupCollab'),
      items: [
        staff && {
          to: '/approvals',
          label: t('nav.approvals'),
          badge: auth.isAdmin || auth.isPurchase ? todoCount.value : 0,
        },
        staff && { to: '/announcements', label: t('announcement.title'), badge: noticeUnread.value },
        { to: '/notifications', label: t('nav.notifications'), badge: unread.value },
        auth.canAccessCustomers && {
          to: '/customers',
          label: auth.isCustomer ? t('nav.myEndCustomers') : t('nav.customers'),
        },
      ],
    },
    {
      key: 'system',
      label: t('nav.groupSystem'),
      items: [{ to: '/help', label: t('nav.help') }, auth.isAdmin && { to: '/console', label: t('nav.console') }],
    },
  ]
  return groups
    .map((g) => {
      const items = g.items.filter(Boolean)
      return { ...g, items, badge: items.reduce((sum, it) => sum + (it.badge || 0), 0) }
    })
    .filter((g) => g.items.length > 0)
})

function isActive(path) {
  return route.path === path || route.path.startsWith(`${path}/`)
}
function isGroupActive(group) {
  return group.items.some((it) => isActive(it.to))
}
function goTo(path) {
  router.push(path)
}

function onLangChange(val) {
  setLocale(val)
}

function onUserCommand(command) {
  if (command === 'profile') router.push('/profile')
  else if (command === 'logout') logout()
  else if (String(command).startsWith('lang:')) {
    lang.value = command.slice(5)
    onLangChange(lang.value)
  }
}

function logout() {
  stopArrivalUnreadPolling()
  auth.logout()
  router.push({ name: 'login' })
}

function logoutFromDrawer() {
  drawerOpen.value = false
  logout()
}

async function refreshSession() {
  try {
    await auth.fetchMe()
  } catch {
    // refresh/logout handled by http interceptor
    if (!auth.isLoggedIn) return
  }
  await loadUnread()
  if (auth.isCustomer) {
    stopArrivalUnreadPolling()
  } else {
    startArrivalUnreadPolling()
    popupUserId.value = auth.user?.id || null
    await loadNoticeUnread()
  }
  if (auth.isAdmin || auth.isPurchase) startApprovalTodoPolling()
}

onMounted(() => {
  refreshSession()
})
onBeforeUnmount(() => {
  stopApprovalTodoPolling()
  stopArrivalUnreadPolling()
})
defineExpose({ loadUnread })
</script>

<style scoped>
.layout {
  min-height: 100vh;
}
.topbar {
  display: flex;
  align-items: center;
  gap: 4px 20px;
  flex-wrap: wrap;
  min-height: 62px;
  padding: 10px 24px;
  background: var(--erp-topbar, #123b3a);
  position: sticky;
  top: 0;
  z-index: 20;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #fff;
  white-space: nowrap;
}
.brand-mark {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: #d0eade;
  color: #155e55;
  display: grid;
  place-items: center;
  font-size: 21px;
  font-weight: 900;
}
.brand-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  line-height: 1.2;
}
.brand-name {
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 0.3px;
  text-transform: uppercase;
}
.brand-sub {
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 1px;
  color: #acd0c7;
}
.nav {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-wrap: wrap;
}
.desktop-nav {
  flex: 1;
}
.nav a,
.nav-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 12px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #d5e6e3;
  font: inherit;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition: color 0.15s ease, background 0.15s ease;
}
.nav a:hover,
.nav-group:hover {
  color: #fff;
}
.nav a.router-link-active,
.nav-group.active {
  background: #d8eee8;
  color: #07554e;
  font-weight: 700;
}
.nav-caret {
  font-size: 12px;
}
.drawer-nav a {
  padding: 8px 10px;
  border-radius: 8px;
  color: var(--erp-muted);
}
.drawer-nav a.router-link-active {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  font-weight: 600;
}
.drawer-group {
  margin-top: 10px;
  padding: 0 10px;
  font-size: 12px;
  font-weight: 700;
  color: var(--erp-muted);
}
.notif-link {
  position: relative;
}
.badge {
  background: #326961;
  color: #fff;
  border-radius: 5px;
  padding: 2px 6px;
  font-size: 11px;
  font-weight: 600;
}
.nav a.router-link-active .badge,
.nav-group.active .badge {
  background: #07554e;
}
.user {
  gap: 10px;
}
.nav .icon-btn {
  position: relative;
  min-height: 38px;
  padding: 8px 11px;
  border: 1px solid #315a58;
  border-radius: 8px;
  background: transparent;
  color: #d5e6e3;
  font-size: 13px;
}
.nav .icon-btn.router-link-active {
  background: #1d4a48;
  color: #fff;
}
.bell-btn .el-icon {
  font-size: 18px;
}
.bell-dot {
  position: absolute;
  right: 6px;
  top: 5px;
  width: 7px;
  height: 7px;
  background: #e26a6b;
  border: 1px solid var(--erp-topbar);
  border-radius: 50%;
}
.user-chip {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 0;
  border: 0;
  background: transparent;
  color: #d8e8e3;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.avatar {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: #d9e7e3;
  color: #1c5d54;
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 700;
}
.user-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  line-height: 1.2;
}
.user-label {
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 700;
}
.user-role {
  font-size: 11px;
  color: #a9cbc7;
}
.profile-role {
  margin-left: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  font-size: 12px;
  font-weight: 600;
}
.logout-text {
  color: #c81e1e;
}
.profile-link {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 10px;
  border: 1px solid var(--erp-border);
  color: var(--erp-ink);
  font-size: 13px;
  font-weight: 600;
}
.drawer-profile {
  display: flex;
  width: 100%;
  box-sizing: border-box;
  justify-content: space-between;
}
.menu-btn {
  display: none;
  margin-left: auto;
  color: #fff;
}
.drawer-nav {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 24px;
}
.drawer-user {
  display: grid;
  gap: 12px;
}

@media (max-width: 1024px) {
  .topbar {
    gap: 4px 12px;
    padding: 8px 16px;
  }
}

@media (max-width: 768px) {
  .desktop-nav,
  .desktop-user {
    display: none;
  }
  .menu-btn {
    display: inline-flex;
  }
  .topbar {
    padding: 8px 12px;
  }
}
</style>

<style>
/* 顶栏下拉菜单挂在 body 下，不能用 scoped */
.nav-menu-popper .el-dropdown-menu {
  min-width: 200px;
  padding: 6px;
}
.nav-menu-popper .el-dropdown-menu__item {
  gap: 10px;
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 14px;
  color: var(--erp-ink);
}
.nav-menu-popper .el-dropdown-menu__item.nav-item-active {
  background: var(--erp-accent-soft);
  color: #07554e;
  font-weight: 700;
}
.nav-menu-popper .nav-item-badge {
  margin-left: auto;
  background: #326961;
  color: #fff;
  border-radius: 5px;
  padding: 2px 6px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.3;
}
</style>
