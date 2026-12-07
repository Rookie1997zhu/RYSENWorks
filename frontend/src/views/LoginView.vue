<template>
  <div class="login-page">
    <section class="login-brand">
      <div class="brand-row">
        <span class="brand-mark">{{ brandInitial }}</span>
        <span>{{ t('appName') }}</span>
      </div>
      <div class="brand-copy">
        <h1>{{ t('login.heroTitle') }}</h1>
        <p>{{ t('login.heroText') }}</p>
      </div>
    </section>
    <section class="login-side">
      <div class="login-card panel">
        <h2>{{ t('login.title') }}</h2>
        <el-form
          ref="loginFormRef"
          :model="loginForm"
          :rules="loginFormRules"
          label-position="top"
          hide-required-asterisk
          size="large"
          scroll-to-error
          @submit.prevent="onSubmit"
        >
          <el-form-item :label="t('login.username')" prop="username">
            <el-input v-model="loginForm.username" autocomplete="username" />
          </el-form-item>
          <el-form-item :label="t('login.password')" prop="password">
            <el-input
              v-model="loginForm.password"
              type="password"
              autocomplete="current-password"
              show-password
            />
          </el-form-item>
          <el-button type="primary" native-type="submit" :loading="loading" style="width: 100%">
            {{ t('login.submit') }}
          </el-button>
        </el-form>
        <p v-if="showDemoHint" class="hint muted">{{ t('login.hint') }}</p>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const loginFormRef = ref(null)
const loginForm = reactive({
  username: '',
  password: '',
})
const loading = ref(false)
const showDemoHint = import.meta.env.DEV
const brandInitial = computed(() => String(t('appName') || 'R').charAt(0).toUpperCase())

const loginFormRules = computed(() => ({
  username: [
    {
      required: true,
      trigger: 'blur',
      validator: (_rule, value, callback) => {
        if (!String(value || '').trim()) callback(new Error(t('order.fillRequired')))
        else callback()
      },
    },
  ],
  password: [
    {
      required: true,
      message: t('order.fillRequired'),
      trigger: 'blur',
    },
  ],
}))

async function onSubmit() {
  try {
    await loginFormRef.value?.validate()
  } catch {
    return
  }
  loading.value = true
  try {
    await auth.login(loginForm.username, loginForm.password)
    ElMessage.success(t('login.success'))
    const fallback = auth.isCustomer ? '/orders' : '/dashboard'
    router.replace(route.query.redirect || fallback)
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
  display: flex;
  flex-wrap: wrap;
}
.login-brand {
  flex: 1 1 420px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 40px;
  padding: 56px;
  background: var(--erp-topbar, #141a2e);
  color: #fff;
}
.brand-row {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 18px;
  font-weight: 700;
}
.brand-mark {
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: var(--erp-accent);
  display: grid;
  place-items: center;
}
.brand-copy h1 {
  margin: 0;
  max-width: 520px;
  font-size: 38px;
  line-height: 1.3;
  text-wrap: balance;
  font-weight: 700;
}
.brand-copy p {
  margin: 16px 0 0;
  max-width: 440px;
  font-size: 15px;
  line-height: 1.7;
  color: #b6bdd0;
}
.login-side {
  flex: 1 1 420px;
  display: grid;
  place-items: center;
  padding: 40px 24px;
}
.login-card {
  width: min(400px, 100%);
  padding: 36px 32px;
  border-radius: 14px;
}
.login-card h2 {
  margin: 0 0 24px;
  font-size: 22px;
  font-weight: 700;
}
.login-card :deep(.el-form-item__label) {
  font-weight: 600;
  color: var(--erp-ink);
}
.hint {
  margin-top: 16px;
  font-size: 12px;
}

@media (max-width: 768px) {
  .login-brand {
    flex-basis: 100%;
    padding: 28px 24px;
    gap: 20px;
  }
  .brand-copy h1 {
    font-size: 24px;
  }
  .login-side {
    padding: 24px 16px 40px;
    place-items: start center;
  }
}
</style>
