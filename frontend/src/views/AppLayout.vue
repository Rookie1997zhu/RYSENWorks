<template>
  <div class="layout">
    <header class="topbar">
      <router-link :to="auth.isCustomer ? '/orders' : '/dashboard'" class="brand">
        <span class="brand-mark">{{ brandInitial }}</span>
        <span class="brand-text">
          <span>{{ t('appName') }}</span>
          <span v-if="auth.isCustomer" class="brand-sub">{{ t('nav.customerWorkspace') }}</span>
        </span>
      </router-link>

      <nav class="nav desktop-nav">
        <router-link v-if="!auth.isCustomer" to="/dashboard">{{ t('nav.dashboard') }}</router-link>
        <router-link to="/orders">{{ auth.isCustomer ? t('nav.myOrders') : t('nav.orders') }}</router-link>
        <router-link to="/schedule">{{ auth.isCustomer ? t('nav.mySchedule') : t('nav.schedule') }}</router-link>
        <router-link v-if="auth.canViewInventory" to="/inventory">{{ t('nav.inventory') }}</router-link>
        <router-link v-if="!auth.isCustomer" to="/arrivals" class="notif-link">
          {{ t('nav.arrivals') }}
          <span v-if="arrivalUnread > 0" class="badge">{{ arrivalUnread }}</span>
        </router-link>
        <router-link v-if="!auth.isCustomer" to="/logistics">{{ t('nav.logistics') }}</router-link>
        <router-link v-if="!auth.isCustomer" to="/hs-codes">{{ t('nav.hsCodes') }}</router-link>
        <router-link v-if="!auth.isCustomer" to="/approvals" class="notif-link">
          {{ t('nav.approvals') }}
          <span v-if="(auth.isAdmin || auth.isPurchase) && todoCount > 0" class="badge">{{ todoCount }}</span>
        </router-link>
        <router-link v-if="auth.canAccessCustomers" to="/customers">
          {{ auth.isCustomer ? t('nav.myEndCustomers') : t('nav.customers') }}
        </router-link>
      </nav>

      <div class="nav user desktop-user">
        <router-link v-if="auth.isAdmin" to="/console">{{ t('nav.console') }}</router-link>
        <router-link to="/notifications" class="notif-link">
          {{ t('nav.notifications') }}
          <span v-if="unread > 0" class="badge">{{ unread }}</span>
        </router-link>
        <el-dropdown trigger="click" @command="onUserCommand">
          <button type="button" class="user-chip">
            <span class="avatar">{{ userInitial }}</span>
            <span class="user-label">{{ auth.user?.username }}</span>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="profile">
                {{ auth.user?.username }}
                <span class="profile-role">{{ t(`roles.${auth.user?.role}`) }}</span>
              </el-dropdown-item>
              <el-dropdown-item command="help">{{ t('nav.help') }}</el-dropdown-item>
              <el-dropdown-item divided command="lang:zh-CN" :disabled="lang === 'zh-CN'">中文</el-dropdown-item>
              <el-dropdown-item command="lang:ko-KR" :disabled="lang === 'ko-KR'">한국어</el-dropdown-item>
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
        <router-link v-if="!auth.isCustomer" to="/dashboard" @click="drawerOpen = false">
          {{ t('nav.dashboard') }}
        </router-link>
        <router-link to="/orders" @click="drawerOpen = false">
          {{ auth.isCustomer ? t('nav.myOrders') : t('nav.orders') }}
        </router-link>
        <router-link to="/schedule" @click="drawerOpen = false">
          {{ auth.isCustomer ? t('nav.mySchedule') : t('nav.schedule') }}
        </router-link>
        <router-link v-if="auth.canViewInventory" to="/inventory" @click="drawerOpen = false">{{ t('nav.inventory') }}</router-link>
        <router-link v-if="!auth.isCustomer" to="/arrivals" class="notif-link" @click="drawerOpen = false">
          {{ t('nav.arrivals') }}
          <span v-if="arrivalUnread > 0" class="badge">{{ arrivalUnread }}</span>
        </router-link>
        <router-link v-if="!auth.isCustomer" to="/logistics" @click="drawerOpen = false">
          {{ t('nav.logistics') }}
        </router-link>
        <router-link v-if="!auth.isCustomer" to="/hs-codes" @click="drawerOpen = false">
          {{ t('nav.hsCodes') }}
        </router-link>
        <router-link v-if="!auth.isCustomer" to="/approvals" class="notif-link" @click="drawerOpen = false">
          {{ t('nav.approvals') }}
          <span v-if="(auth.isAdmin || auth.isPurchase) && todoCount > 0" class="badge">{{ todoCount }}</span>
        </router-link>
        <router-link to="/notifications" class="notif-link" @click="drawerOpen = false">
          {{ t('nav.notifications') }}
          <span v-if="unread > 0" class="badge">{{ unread }}</span>
        </router-link>
        <router-link to="/help" @click="drawerOpen = false">{{ t('nav.help') }}</router-link>
        <router-link v-if="auth.canAccessCustomers" to="/customers" @click="drawerOpen = false">
          {{ auth.isCustomer ? t('nav.myEndCustomers') : t('nav.customers') }}
        </router-link>
        <router-link v-if="auth.isAdmin" to="/console" @click="drawerOpen = false">{{ t('nav.console') }}</router-link>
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
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { notificationUnreadApi } from '@/api'
import { setLocale } from '@/i18n'
import { startApprovalTodoPolling, stopApprovalTodoPolling, useApprovalTodo } from '@/composables/useApprovalTodo'
import { startArrivalUnreadPolling, stopArrivalUnreadPolling, useArrivalUnread } from '@/composables/useArrivalUnread'

const { t, locale } = useI18n()
const auth = useAuthStore()
const router = useRouter()
const unread = ref(0)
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

function onLangChange(val) {
  setLocale(val)
}

function onUserCommand(command) {
  if (command === 'profile') router.push('/profile')
  else if (command === 'help') router.push('/help')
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
  min-height: 56px;
  padding: 8px 24px;
  background: var(--erp-topbar, #141a2e);
  position: sticky;
  top: 0;
  z-index: 20;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 700;
  font-size: 15px;
  color: #fff;
  white-space: nowrap;
}
.brand-mark {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  background: var(--erp-accent);
  color: #fff;
  display: grid;
  place-items: center;
  font-size: 14px;
}
.brand-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  line-height: 1.2;
}
.brand-sub {
  font-size: 12px;
  font-weight: 600;
  color: #b6bdd0;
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
.nav a {
  padding: 7px 12px;
  border-radius: 8px;
  color: #b6bdd0;
  font-size: 14px;
  white-space: nowrap;
  transition: color 0.15s ease, background 0.15s ease;
}
.nav a:hover {
  color: #fff;
}
.nav a.router-link-active {
  background: rgba(255, 255, 255, 0.14);
  color: #fff;
  font-weight: 600;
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
.notif-link {
  position: relative;
}
.badge {
  margin-left: 4px;
  background: #d1343a;
  color: #fff;
  border-radius: 999px;
  padding: 1px 7px;
  font-size: 12px;
  font-weight: 600;
}
.user {
  gap: 4px;
}
.user-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: 6px;
  padding: 3px 12px 3px 3px;
  border-radius: 999px;
  border: 1px solid #3a425c;
  background: transparent;
  color: #fff;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.user-chip:hover {
  border-color: #6b7493;
}
.avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: #fff;
  color: var(--erp-topbar, #141a2e);
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 700;
}
.user-label {
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
