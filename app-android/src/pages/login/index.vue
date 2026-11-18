<template>
  <view class="page">
    <view class="hero">
      <text class="brand">{{ t('brand.name') }}</text>
      <text class="sub">{{ t('login.sub') }}</text>
    </view>

    <view class="card">
      <text v-if="errorMsg" class="tip error">{{ errorMsg }}</text>

      <text class="label">{{ t('login.username') }}</text>
      <input
        class="input"
        v-model="username"
        :placeholder="t('login.usernamePlaceholder')"
        confirm-type="next"
        :disabled="loggingIn"
      />

      <text class="label">{{ t('login.password') }}</text>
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

      <button
        class="btn primary"
        :loading="loggingIn"
        :disabled="loggingIn"
        @click="onLogin"
      >
        {{ loggingIn ? t('login.submitting') : t('login.submit') }}
      </button>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { loginApi } from '../../api/index.js'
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

<style scoped>
.page {
  min-height: 100vh;
  padding: 120rpx 40rpx 40rpx;
  background: linear-gradient(165deg, #dce8e6 0%, #f4f6f8 48%, #eef2f4 100%);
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
  color: #1a3a4a;
}
.sub {
  display: block;
  margin-top: 12rpx;
  font-size: 28rpx;
  color: #5f6e77;
}
.card {
  background: #fff;
  border-radius: 16rpx;
  padding: 36rpx 32rpx;
  box-shadow: 0 8rpx 28rpx rgba(26, 58, 74, 0.06);
}
.tip {
  display: block;
  margin-bottom: 20rpx;
  font-size: 26rpx;
  color: #7a8a94;
}
.tip.error {
  color: #b91c1c;
}
.label {
  display: block;
  margin-bottom: 10rpx;
  font-size: 24rpx;
  color: #5a6f7a;
  font-weight: 600;
}
.input {
  height: 88rpx;
  margin-bottom: 24rpx;
  padding: 0 24rpx;
  border-radius: 12rpx;
  background: #f4f6f8;
  font-size: 28rpx;
  box-sizing: border-box;
}
.password-row {
  position: relative;
  margin-bottom: 24rpx;
}
.password-input {
  margin-bottom: 0;
  padding-right: 160rpx;
  width: 100%;
}
.toggle {
  position: absolute;
  right: 20rpx;
  top: 50%;
  transform: translateY(-50%);
  font-size: 24rpx;
  color: #126b62;
}
.btn {
  margin-top: 12rpx;
  border-radius: 12rpx !important;
  font-size: 30rpx !important;
}
.btn.primary {
  background: #126b62 !important;
  color: #fff !important;
}
.btn[disabled] {
  opacity: 0.7;
}
</style>
