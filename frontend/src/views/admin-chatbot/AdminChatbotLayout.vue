<template>
  <div class="shell">
    <aside class="side desktop-side">
      <div class="side-brand">
        <span class="side-title">{{ t('adminChatbot.title') }}</span>
        <span class="side-sub">{{ t('appName') }}</span>
      </div>
      <nav class="side-nav">
        <router-link v-for="item in menuItems" :key="item.name" :to="{ name: item.name }">
          {{ t(item.label) }}
        </router-link>
      </nav>
      <router-link to="/console" class="switch-link">{{ t('adminChatbot.switchToConsole') }}</router-link>
      <router-link to="/dashboard" class="back-link">{{ t('adminChatbot.backToWorkspace') }}</router-link>
    </aside>

    <div class="body">
      <header class="bar">
        <el-button class="menu-btn" text @click="drawerOpen = true">{{ t('nav.menu') }}</el-button>
        <span class="bar-title">{{ currentTitle }}</span>
        <div class="bar-user">
          <el-button text type="primary" @click="router.push('/console')">{{ t('adminChatbot.switchToConsole') }}</el-button>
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

    <el-drawer v-model="drawerOpen" direction="ltr" size="240px" :title="t('adminChatbot.title')">
      <nav class="side-nav drawer-nav">
        <router-link
          v-for="item in menuItems"
          :key="item.name"
          :to="{ name: item.name }"
          @click="drawerOpen = false"
        >
          {{ t(item.label) }}
        </router-link>
        <router-link to="/console" class="switch-link" @click="drawerOpen = false">
          {{ t('adminChatbot.switchToConsole') }}
        </router-link>
        <router-link to="/dashboard" class="back-link" @click="drawerOpen = false">
          {{ t('adminChatbot.backToWorkspace') }}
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
  { name: 'admin-chatbot-overview', label: 'adminChatbot.menu.overview' },
  { name: 'admin-chatbot-rules', label: 'adminChatbot.menu.rules' },
  { name: 'admin-chatbot-rates', label: 'adminChatbot.menu.rates' },
  { name: 'admin-chatbot-drafts', label: 'adminChatbot.menu.drafts' },
]

const currentTitle = computed(() => {
  const item = menuItems.find((entry) => entry.name === route.name)
  return item ? t(item.label) : t('adminChatbot.title')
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
.shell {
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
