<template>
  <view class="page">
    <view class="hero">
      <text class="brand">{{ t('brand.name') }}</text>
      <text class="sub">{{ t('login.sub') }}</text>
    </view>

    <view class="card">
      <text v-if="errorMsg" class="tip error">{{ errorMsg }}</text>

      <Field :label="t('login.username')">
        <input
          class="input"
          v-model="username"
          :placeholder="t('login.usernamePlaceholder')"
          confirm-type="next"
          :disabled="loggingIn"
        />
      </Field>

      <Field :label="t('login.password')">
        <view class="password-row">
          <input
            class="input password-input"
            v-model="password"
            :password="!showPassword"
            :placeholder="t('login.passwordPlaceholder')"
            confirm-type="done"
            :disabled="loggingIn"
            @confirm="onLogin"
          />
          <text class="toggle" @click="showPassword = !showPassword">
            {{ showPassword ? t('login.hidePassword') : t('login.showPassword') }}
          </text>
        </view>
      </Field>

      <AppButton
        variant="primary"
        block
        :loading="loggingIn"
        :disabled="loggingIn"
        @click="onLogin"
      >
        {{ loggingIn ? t('login.submitting') : t('login.submit') }}
      </AppButton>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { loginApi } from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import Field from '../../components/app/Field.vue'
import { isLoggedIn, setAuth } from '../../stores/auth.js'
import {
  consumePendingNotificationNavigation,
  peekPendingNotificationTarget,
} from '../../services/notificationNavigation.js'
import { registerPushSingleFlight } from '../../services/sessionLifecycle.js'

const { t } = useI18n()
const username = ref('')
const password = ref('')
const showPassword = ref(false)
const loggingIn = ref(false)
const errorMsg = ref('')

function goDefaultHome() {
  uni.reLaunch({ url: '/pages/orders/index' })
}

function afterAuthReady() {
  registerPushSingleFlight().catch(() => {})
  const pending = peekPendingNotificationTarget()
  if (pending) {
    // 先进入订单 Tab 再消费深链，避免栈空
    uni.reLaunch({
      url: '/pages/orders/index',
      complete() {
        setTimeout(() => {
          consumePendingNotificationNavigation()
        }, 50)
      },
    })
    return
  }
  goDefaultHome()
}

async function onLogin() {
  if (loggingIn.value) return
  const name = username.value.trim()
  const pwd = password.value
  if (!name || !pwd) {
    errorMsg.value = t('login.needAccountPassword')
    return
  }
  loggingIn.value = true
  errorMsg.value = ''
  try {
    const res = await loginApi(name, pwd)
    setAuth(res.data)
    afterAuthReady()
  } catch (err) {
    errorMsg.value = (err && err.message) || t('login.loginFailed')
  } finally {
    loggingIn.value = false
  }
}

onShow(() => {
  if (isLoggedIn()) {
    afterAuthReady()
  }
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.page {
  min-height: 100vh;
  padding: 120rpx 40rpx 40rpx;
  background: linear-gradient(165deg, #dce8e6 0%, $rw-bg 48%, #eef2f4 100%);
  box-sizing: border-box;
}
.hero {
  margin-bottom: 48rpx;
}
.brand {
  display: block;
  font-size: 56rpx;
  font-weight: 700;
  letter-spacing: 1rpx;
  color: $rw-brand;
}
.sub {
  display: block;
  margin-top: $rw-space-sm;
  font-size: $rw-font-body;
  color: $rw-muted;
}
.card {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: 36rpx 32rpx;
}
.tip {
  display: block;
  margin-bottom: $rw-space-md;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.tip.error {
  color: $rw-danger;
}
.input {
  flex: 1;
  min-height: 64rpx;
  font-size: $rw-font-body;
  color: $rw-text;
  background: transparent;
  box-sizing: border-box;
}
.password-row {
  position: relative;
  display: flex;
  align-items: center;
  width: 100%;
}
.password-input {
  padding-right: 160rpx;
  width: 100%;
}
.toggle {
  position: absolute;
  right: 0;
  top: 50%;
  transform: translateY(-50%);
  font-size: $rw-font-aux;
  color: $rw-accent;
}
</style>
