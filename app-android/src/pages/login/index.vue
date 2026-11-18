<template>
  <view class="page">
    <view class="hero">
      <text class="brand">Easy ERP</text>
      <text class="sub">{{ t('login.sub') }}</text>
    </view>

    <view class="card">
      <text v-if="errorMsg" class="tip error">{{ errorMsg }}</text>
      <input
        class="input"
        v-model="username"
        :placeholder="t('login.username')"
        confirm-type="next"
      />
      <input
        class="input"
        v-model="password"
        password
        :placeholder="t('login.password')"
        confirm-type="done"
        @confirm="onLogin"
      />
      <button class="btn primary" :loading="loggingIn" @click="onLogin">
        {{ t('login.submit') }}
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
import { registerPushDevice } from '../../utils/push.js'

const { t } = useI18n()
const username = ref('')
const password = ref('')
const loggingIn = ref(false)
const errorMsg = ref('')

function goOrders() {
  uni.reLaunch({ url: '/pages/orders/index' })
}

async function onLogin() {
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
    registerPushDevice().catch(() => {})
    goOrders()
  } catch (err) {
    errorMsg.value = (err && err.message) || t('login.loginFailed')
  } finally {
    loggingIn.value = false
  }
}

onShow(() => {
  if (isLoggedIn()) {
    goOrders()
  }
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 120rpx 40rpx 40rpx;
  background: linear-gradient(180deg, #e8eef1 0%, #f4f6f8 45%);
  box-sizing: border-box;
}
.hero {
  margin-bottom: 48rpx;
}
.brand {
  display: block;
  font-size: 52rpx;
  font-weight: 700;
  color: #1a3a4a;
}
.sub {
  display: block;
  margin-top: 12rpx;
  font-size: 28rpx;
  color: #7a8a94;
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
.input {
  height: 88rpx;
  margin-bottom: 20rpx;
  padding: 0 24rpx;
  border-radius: 12rpx;
  background: #f4f6f8;
  font-size: 28rpx;
}
.btn {
  margin-top: 12rpx;
  border-radius: 12rpx !important;
  font-size: 30rpx !important;
}
.btn.primary {
  background: #1a3a4a !important;
  color: #fff !important;
}
</style>
