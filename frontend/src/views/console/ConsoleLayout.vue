<template>
  <div class="console">
    <aside class="side desktop-side">
      <div class="side-brand">
        <span class="side-title">{{ t('console.title') }}</span>
        <span class="side-sub">{{ t('appName') }}</span>
      </div>
      <nav class="side-nav">
        <router-link v-for="item in menuItems" :key="item.name" :to="{ name: item.name }">
          {{ t(item.label) }}
        </router-link>
      </nav>
      <router-link to="/admin-chatbot" class="switch-link">{{ t('console.switchToQuoteDesk') }}</router-link>
      <router-link to="/dashboard" class="back-link">{{ t('console.backToWorkspace') }}</router-link>
    </aside>

    <div class="body">
      <header class="bar">
        <el-button class="menu-btn" text @click="drawerOpen = true">{{ t('nav.menu') }}</el-button>
        <span class="bar-title">{{ currentTitle }}</span>
        <div class="bar-user">
          <el-button text type="primary" @click="router.push('/admin-chatbot')">{{ t('console.switchToQuoteDesk') }}</el-button>
          <el-select v-model="lang" size="small" style="width: 110px" @change="onLangChange">
            <el-option label="中文" value="zh-CN" />
            <el-option label="한국어" value="ko-KR" />
          </el-select>
          <span class="bar-name">{{ auth.user?.username }}</span>
          <el-button text type="danger" @click="logout">{{ t('nav.logout') }}</el-button>
        </div>
      </header>
      <main class="content">
        <router-view />
      </main>
    </div>

    <el-drawer v-model="drawerOpen" direction="ltr" size="240px" :title="t('console.title')">
      <nav class="side-nav drawer-nav">
        <router-link
          v-for="item in menuItems"
          :key="item.name"
          :to="{ name: item.name }"
          @click="drawerOpen = false"
        >
          {{ t(item.label) }}
        </router-link>
        <router-link to="/dashboard" class="back-link" @click="drawerOpen = false">
          {{ t('console.backToWorkspace') }}
        </router-link>
      </nav>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { setLocale } from '@/i18n'

const { t, locale } = useI18n()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const lang = ref(locale.value)
const drawerOpen = ref(false)

const menuItems = [
  { name: 'console-analytics', label: 'console.menu.analytics' },
  { name: 'console-announcements', label: 'announcement.title' },
  { name: 'console-users', label: 'console.menu.users' },
  { name: 'console-login-logs', label: 'console.menu.loginLogs' },
  { name: 'console-audit', label: 'console.menu.audit' },
  { name: 'console-monitor', label: 'console.menu.monitor' },
  { name: 'console-storage', label: 'console.menu.storage' },
  { name: 'console-export', label: 'console.menu.export' },
  { name: 'console-release', label: 'console.menu.release' },
  { name: 'console-settings', label: 'console.menu.settings' },
  { name: 'console-ai-reports', label: 'console.menu.aiReports' },
  { name: 'console-hs-import', label: 'console.menu.hsImport' },
  { name: 'console-archive', label: 'console.menu.archive' },
  { name: 'console-archive-quotes', label: 'console.menu.archiveQuotes' },
]

const currentTitle = computed(() => {
  const item = menuItems.find((entry) => entry.name === route.name)
  return item ? t(item.label) : t('console.title')
})

function onLangChange(val) {
  setLocale(val)
}

function logout() {
  auth.logout()
  router.push({ name: 'login' })
}

onMounted(async () => {
  try {
    await auth.fetchMe()
  } catch {
    // refresh/logout handled by http interceptor
  }
})
</script>

<style scoped>
.console {
  display: flex;
  min-height: 100vh;
}
.side {
  width: 216px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 18px 14px;
  background: var(--erp-topbar, #123b3a);
  color: #d5e6e3;
  position: sticky;
  top: 0;
  height: 100vh;
}
.side-brand {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 0 8px;
}
.side-title {
  font-size: 16px;
  font-weight: 700;
  color: #fff;
}
.side-sub {
  font-size: 12px;
  color: #a9cbc7;
}
.side-nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
}
.side-nav a {
  padding: 8px 10px;
  border-radius: var(--erp-radius-md);
  font-size: 14px;
}
.side-nav a:hover {
  background: rgba(255, 255, 255, 0.06);
  color: #fff;
}
.side-nav a.router-link-active {
  background: #d8eee8;
  color: #07554e;
  font-weight: 600;
}
.switch-link {
  padding: 8px 10px;
  border: 1px solid rgba(208, 234, 222, 0.45);
  border-radius: var(--erp-radius-md);
  font-size: 13px;
  text-align: center;
  color: #d8eee8;
  background: rgba(208, 234, 222, 0.14);
}
.switch-link:hover {
  color: #fff;
  background: rgba(208, 234, 222, 0.24);
}
.back-link {
  padding: 8px 10px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: var(--erp-radius-md);
  font-size: 13px;
  text-align: center;
}
.back-link:hover {
  color: #fff;
}
.drawer-nav .switch-link {
  margin-top: 12px;
  color: var(--erp-ink);
  border-color: var(--erp-border);
  background: transparent;
}
.body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 24px;
  background: rgba(255, 255, 255, 0.92);
  border-bottom: 1px solid var(--erp-border);
  position: sticky;
  top: 0;
  z-index: 20;
}
.bar-title {
  font-weight: 650;
  font-size: 16px;
}
.bar-user {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 8px;
}
.bar-name {
  font-size: 13px;
  color: var(--erp-muted);
}
.content {
  flex: 1;
  min-width: 0;
}
.menu-btn {
  display: none;
}
.drawer-nav a {
  color: var(--erp-ink);
}
.drawer-nav a.router-link-active {
  color: #fff;
}
.drawer-nav .back-link {
  margin-top: 12px;
  border-color: var(--erp-border);
}

@media (max-width: 768px) {
  .desktop-side {
    display: none;
  }
  .menu-btn {
    display: inline-flex;
  }
  .bar {
    flex-wrap: wrap;
    padding: 10px 12px;
  }
  .bar-user {
    flex-wrap: wrap;
    justify-content: flex-end;
  }
  .bar-name {
    display: none;
  }
}
</style>
