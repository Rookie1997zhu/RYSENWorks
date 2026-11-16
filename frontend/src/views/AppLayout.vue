<template>
  <div class="layout">
    <header class="topbar">
      <div class="brand">
        <span>{{ t('appName') }}</span>
        <span v-if="auth.isCustomer" class="brand-sub">{{ t('nav.customerWorkspace') }}</span>
      </div>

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
        <router-link to="/notifications" class="notif-link">
          {{ t('nav.notifications') }}
          <span v-if="unread > 0" class="badge">{{ unread }}</span>
        </router-link>
        <router-link to="/help">{{ t('nav.help') }}</router-link>
        <router-link v-if="auth.canAccessCustomers" to="/customers">
          {{ auth.isCustomer ? t('nav.myEndCustomers') : t('nav.customers') }}
        </router-link>
        <router-link v-if="auth.isAdmin" to="/console">{{ t('nav.console') }}</router-link>
      </nav>

      <div class="user desktop-user">
        <el-select v-model="lang" size="small" style="width: 110px" @change="onLangChange">
          <el-option label="中文" value="zh-CN" />
          <el-option label="한국어" value="ko-KR" />
        </el-select>
        <router-link to="/profile" class="user-label profile-link">
          {{ auth.user?.username }}
          <span class="profile-role">{{ t(`roles.${auth.user?.role}`) }}</span>
        </router-link>
        <el-button text type="danger" @click="logout">{{ t('nav.logout') }}</el-button>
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
import { onBeforeUnmount, onMounted, ref } from 'vue'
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

function onLangChange(val) {
  setLocale(val)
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
  gap: 24px;
  padding: 14px 24px;
  background: rgba(255, 255, 255, 0.92);
  border-bottom: 1px solid var(--erp-border);
  backdrop-filter: blur(8px);
  position: sticky;
  top: 0;
  z-index: 20;
}
.brand {
  font-weight: 700;
  color: var(--erp-accent);
  white-space: nowrap;
  display: flex;
  flex-direction: column;
  gap: 2px;
  line-height: 1.2;
}
.brand-sub {
  font-size: 12px;
  font-weight: 600;
  color: var(--erp-muted);
}
.nav {
  display: flex;
  gap: 16px;
  flex: 1;
  flex-wrap: wrap;
}
.nav a,
.drawer-nav a {
  padding: 6px 10px;
  border-radius: 8px;
  color: var(--erp-muted);
}
.nav a.router-link-active,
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
  background: #dc2626;
  color: #fff;
  border-radius: 999px;
  padding: 0 6px;
  font-size: 12px;
}
.user {
  display: flex;
  align-items: center;
  gap: 8px;
}
.profile-link {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: 220px;
  padding: 6px 12px;
  border-radius: 10px;
  border: 1px solid var(--erp-accent);
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.2;
  text-decoration: none;
  cursor: pointer;
  transition: background 0.15s ease, box-shadow 0.15s ease, color 0.15s ease;
}
.profile-link:hover {
  background: #99f6e4;
  box-shadow: 0 1px 4px rgba(15, 118, 110, 0.18);
  color: #0f5f59;
  text-decoration: none;
}
.profile-link.router-link-active {
  background: var(--erp-accent);
  color: #fff;
  border-color: var(--erp-accent);
}
.profile-link.router-link-active .profile-role {
  background: rgba(255, 255, 255, 0.22);
  color: #fff;
}
.profile-role {
  flex-shrink: 0;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(15, 118, 110, 0.12);
  font-size: 12px;
  font-weight: 600;
}
.drawer-profile {
  display: flex;
  width: 100%;
  max-width: none;
  box-sizing: border-box;
  justify-content: space-between;
}
.menu-btn {
  display: none;
  margin-left: auto;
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
    gap: 12px;
    padding: 12px 16px;
  }
  .nav {
    gap: 8px;
  }
  .user-label {
    max-width: 140px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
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
    padding: 10px 12px;
  }
}
</style>
