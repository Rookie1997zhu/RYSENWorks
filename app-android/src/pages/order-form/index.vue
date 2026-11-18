<template>
  <view class="page">
    <view class="card">
      <view class="field">
        <text class="label">{{ t('orderForm.customer') }}</text>
        <view
          class="picker-value"
          :class="{ locked: isEdit }"
          @click="onPickCustomer"
        >
          {{ customerName || t('orderForm.pickCustomer') }}
        </view>
        <text v-if="isEdit" class="hint">{{ t('orderForm.customerLocked') }}</text>
      </view>

      <view class="field">
        <text class="label">{{ t('orderForm.orderNo') }}</text>
        <input v-model="form.order_no" class="input" maxlength="32" />
      </view>

      <view class="field">
        <text class="label">{{ t('orderForm.name') }}</text>
        <input v-model="form.name" class="input" />
      </view>

      <view class="field">
        <text class="label">{{ t('orderForm.deliveryDate') }}</text>
        <picker mode="date" :value="form.delivery_date" :start="today" @change="onDateChange">
          <view class="picker-value">{{ form.delivery_date || t('orderForm.deliveryDate') }}</view>
        </picker>
      </view>

      <button class="submit" :loading="submitting" @click="onSubmit">
        {{ t('orderForm.submit') }}
      </button>
    </view>

    <CustomerPicker v-model="pickerOpen" @select="onCustomerSelected" />
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  orderCreateApi,
  orderDetailApi,
  orderUpdateApi,
} from '../../api/index.js'
import CustomerPicker from '../../components/CustomerPicker.vue'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { canManageOrders, canEditOrders } from '../../utils/permissions.js'

const CACHE_KEY = 'cache:orders:page1'
const { t } = useI18n()

const mode = ref('create')
const orderId = ref(0)
const submitting = ref(false)
const pickerOpen = ref(false)
const customerName = ref('')
const customerId = ref(null)
const form = reactive({
  order_no: '',
  name: '',
  delivery_date: '',
})

const isEdit = computed(() => mode.value === 'edit')
const today = computed(() => formatDate(new Date()))

function formatDate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function clearOrdersCache() {
  try {
    uni.removeStorageSync(CACHE_KEY)
  } catch {
    /* ignore */
  }
}

function onPickCustomer() {
  if (isEdit.value) return
  pickerOpen.value = true
}

function onCustomerSelected(customer) {
  customerId.value = customer.id
  customerName.value = customer.name
}

function onDateChange(e) {
  form.delivery_date = e.detail.value
}

function mapError(err) {
  const orderNoErr = err?.errors?.order_no
  if (Array.isArray(orderNoErr) && orderNoErr.length) {
    const msg = String(orderNoErr[0])
    if (msg.includes('已存在')) return t('orderForm.orderNoExists')
    return msg
  }
  const deliveryErr = err?.errors?.delivery_date
  if (Array.isArray(deliveryErr) && deliveryErr.length) {
    return t('orderForm.deliveryTooEarly')
  }
  if (err?.code === 'AUTH_FORBIDDEN') return t('common.noPermission')
  return err?.message || t('common.requestFailed')
}

async function loadOrder() {
  const res = await orderDetailApi(orderId.value)
  const data = res.data || {}
  form.order_no = data.order_no || ''
  form.name = data.name || ''
  form.delivery_date = data.delivery_date || ''
  customerId.value = data.customer
  customerName.value = data.customer_detail?.name || ''
}

async function onSubmit() {
  const orderNo = (form.order_no || '').trim()
  const name = (form.name || '').trim()
  const deliveryDate = form.delivery_date
  if (!isEdit.value && !customerId.value) {
    uni.showToast({ title: t('orderForm.fillRequired'), icon: 'none' })
    return
  }
  if (!orderNo || !name || !deliveryDate) {
    uni.showToast({ title: t('orderForm.fillRequired'), icon: 'none' })
    return
  }
  if (!isEdit.value && deliveryDate < today.value) {
    uni.showToast({ title: t('orderForm.deliveryTooEarly'), icon: 'none' })
    return
  }

  submitting.value = true
  try {
    if (isEdit.value) {
      await orderUpdateApi(orderId.value, {
        order_no: orderNo,
        name,
        delivery_date: deliveryDate,
      })
      clearOrdersCache()
      uni.showToast({ title: t('orderForm.updateSuccess'), icon: 'none' })
    } else {
      await orderCreateApi({
        customer: customerId.value,
        order_no: orderNo,
        name,
        delivery_date: deliveryDate,
      })
      clearOrdersCache()
      uni.showToast({ title: t('orderForm.createSuccess'), icon: 'none' })
    }
    setTimeout(() => uni.navigateBack(), 400)
  } catch (err) {
    uni.showToast({ title: mapError(err), icon: 'none' })
  } finally {
    submitting.value = false
  }
}

onLoad(async (query) => {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  mode.value = query.mode === 'edit' ? 'edit' : 'create'
  orderId.value = Number(query.id) || 0
  setNavTitle(mode.value === 'edit' ? 'orderForm.editTitle' : 'orderForm.createTitle')

  const user = getUser()
  if (mode.value === 'create' && !canManageOrders(user)) {
    uni.showToast({ title: t('common.noPermission'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
    return
  }
  if (mode.value === 'edit') {
    if (!canEditOrders(user) || !orderId.value) {
      uni.showToast({ title: t('common.noPermission'), icon: 'none' })
      setTimeout(() => uni.navigateBack(), 400)
      return
    }
    try {
      await loadOrder()
    } catch (err) {
      uni.showToast({ title: err?.message || t('common.loadFailed'), icon: 'none' })
    }
  }
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx 28rpx calc(40rpx + env(safe-area-inset-bottom));
  background: #f4f6f8;
  box-sizing: border-box;
}
.card {
  background: #fff;
  border-radius: 14rpx;
  padding: 28rpx;
}
.field {
  margin-bottom: 28rpx;
}
.label {
  display: block;
  font-size: 26rpx;
  color: #667;
  margin-bottom: 10rpx;
}
.input,
.picker-value {
  height: 76rpx;
  line-height: 76rpx;
  padding: 0 20rpx;
  background: #f8fafb;
  border-radius: 10rpx;
  font-size: 28rpx;
  color: #1a3a4a;
  box-sizing: border-box;
}
.picker-value.locked {
  color: #889;
}
.hint {
  display: block;
  margin-top: 8rpx;
  font-size: 22rpx;
  color: #889;
}
.submit {
  margin-top: 12rpx;
  background: #1a3a4a !important;
  color: #fff !important;
}
</style>
