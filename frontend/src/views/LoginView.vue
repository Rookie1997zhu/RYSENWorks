<template>
  <div class="login-page">
    <div class="login-card panel">
      <h1>{{ t('appName') }}</h1>
      <p class="muted">{{ t('login.title') }}</p>
      <el-form @submit.prevent="onSubmit">
        <el-form-item :label="t('login.username')">
          <el-input v-model="username" autocomplete="username" />
        </el-form-item>
        <el-form-item :label="t('login.password')">
          <el-input v-model="password" type="password" autocomplete="current-password" show-password />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" style="width: 100%">
          {{ t('login.submit') }}
        </el-button>
      </el-form>
      <p v-if="showDemoHint" class="hint muted">{{ t('login.hint') }}</p>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const username = ref('')
const password = ref('')
const loading = ref(false)
const showDemoHint = import.meta.env.DEV

async function onSubmit() {
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    ElMessage.success(t('login.success'))
    router.replace(route.query.redirect || '/orders')
  } catch (e) {
    ElMessage.error(e?.message || t('login.failed'))
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px;
  background:
    radial-gradient(circle at 20% 20%, rgba(15, 118, 110, 0.18), transparent 40%),
    radial-gradient(circle at 80% 10%, rgba(30, 64, 175, 0.12), transparent 35%),
    linear-gradient(160deg, #eef2f5, #e4ebe8);
}
.login-card {
  width: min(420px, 100%);
}
.login-card h1 {
  margin: 0 0 8px;
  font-size: 28px;
}
.hint {
  margin-top: 16px;
  font-size: 12px;
}

@media (max-width: 768px) {
  .login-page {
    padding: 16px;
    align-items: flex-start;
    padding-top: 48px;
  }
  .login-card h1 {
    font-size: 22px;
  }
}
</style>
