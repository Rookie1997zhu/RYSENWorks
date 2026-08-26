<template>
  <view class="page">
    <view class="hero">
      <text class="brand">Easy ERP</text>
      <text class="sub">内部员工 · 微信登录</text>
    </view>

    <view v-if="phase === 'loading'" class="card">
      <text class="tip">正在微信登录…</text>
    </view>

    <view v-else-if="phase === 'bind'" class="card">
      <text class="tip">首次使用请绑定员工账号</text>
      <input
        class="input"
        v-model="username"
        placeholder="用户名"
        confirm-type="next"
      />
      <input
        class="input"
        v-model="password"
        password
        placeholder="密码"
        confirm-type="done"
        @confirm="onBind"
      />
      <button class="btn primary" :loading="binding" @click="onBind">绑定并登录</button>
      <button class="btn ghost" :disabled="binding" @click="startWechatLogin">重新微信登录</button>
    </view>

    <view v-else class="card">
      <text class="tip">{{ errorMsg || '登录失败' }}</text>
      <button class="btn primary" @click="startWechatLogin">重试</button>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { wechatBindApi, wechatLoginApi } from '../../api/index.js'
import { isLoggedIn, setAuth } from '../../stores/auth.js'

const phase = ref('loading')
const errorMsg = ref('')
const bindTicket = ref('')
const username = ref('')
const password = ref('')
const binding = ref(false)

function goOrders() {
  uni.reLaunch({ url: '/pages/orders/index' })
}

async function startWechatLogin() {
  phase.value = 'loading'
  errorMsg.value = ''
  bindTicket.value = ''
  try {
    const loginRes = await new Promise((resolve, reject) => {
      uni.login({
        provider: 'weixin',
        success: resolve,
        fail: reject,
      })
    })
    const code = loginRes.code
    if (!code) {
      phase.value = 'error'
      errorMsg.value = '未获取到微信 code'
      return
    }
    try {
      const res = await wechatLoginApi(code)
      setAuth(res.data)
      goOrders()
    } catch (err) {
      if (err && err.code === 'WECHAT_NOT_BOUND') {
        bindTicket.value = err.errors?.bind_ticket || ''
        if (!bindTicket.value) {
          phase.value = 'error'
          errorMsg.value = '未返回绑定凭证，请重试'
          return
        }
        phase.value = 'bind'
        return
      }
      phase.value = 'error'
      errorMsg.value = (err && err.message) || '微信登录失败'
    }
  } catch (e) {
    phase.value = 'error'
    errorMsg.value = e.errMsg || 'uni.login 失败'
  }
}

async function onBind() {
  if (!username.value || !password.value) {
    uni.showToast({ title: '请输入账号密码', icon: 'none' })
    return
  }
  if (!bindTicket.value) {
    uni.showToast({ title: '绑定凭证失效，请重试', icon: 'none' })
    startWechatLogin()
    return
  }
  binding.value = true
  try {
    const res = await wechatBindApi({
      username: username.value.trim(),
      password: password.value,
      bind_ticket: bindTicket.value,
    })
    setAuth(res.data)
    goOrders()
  } catch (err) {
    uni.showToast({ title: (err && err.message) || '绑定失败', icon: 'none' })
    if (err && err.code === 'WECHAT_BIND_TICKET_INVALID') {
      startWechatLogin()
    }
  } finally {
    binding.value = false
  }
}

onShow(() => {
  if (isLoggedIn()) {
    goOrders()
    return
  }
  startWechatLogin()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 80rpx 48rpx;
  background: linear-gradient(165deg, #e8f0f5 0%, #f7f5f0 45%, #ffffff 100%);
  box-sizing: border-box;
}
.hero {
  margin-bottom: 64rpx;
}
.brand {
  display: block;
  font-size: 56rpx;
  font-weight: 700;
  color: #1a3a4a;
  letter-spacing: 2rpx;
}
.sub {
  display: block;
  margin-top: 16rpx;
  font-size: 28rpx;
  color: #5a6f7a;
}
.card {
  background: rgba(255, 255, 255, 0.85);
  padding: 40rpx 32rpx;
  border-radius: 16rpx;
}
.tip {
  display: block;
  margin-bottom: 32rpx;
  font-size: 28rpx;
  color: #334;
}
.input {
  height: 88rpx;
  padding: 0 24rpx;
  margin-bottom: 24rpx;
  background: #f3f6f8;
  border-radius: 12rpx;
  font-size: 30rpx;
}
.btn {
  margin-top: 16rpx;
  border-radius: 12rpx;
  font-size: 30rpx;
}
.btn.primary {
  background: #1a3a4a;
  color: #fff;
}
.btn.ghost {
  background: transparent;
  color: #1a3a4a;
  border: 1px solid #1a3a4a;
}
</style>
