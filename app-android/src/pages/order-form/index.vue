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
        <text class="label">{{ t('orderForm.endCustomer') }}</text>
        <picker
          :range="endCustomerLabels"
          :value="endCustomerIndex"
          :disabled="!customerId || !endCustomers.length"
          @change="onEndCustomerChange"
        >
          <view class="picker-value" :class="{ locked: !customerId }">
            {{ endCustomerName || t('orderForm.pickEndCustomer') }}
          </view>
        </picker>
        <text v-if="customerId && !endCustomers.length" class="hint">{{ t('orderForm.endCustomerEmpty') }}</text>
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
        <text class="label">{{ t('orderForm.requirement') }}</text>
        <textarea v-model="form.requirement" class="textarea" maxlength="500" />
      </view>

      <view class="field">
        <text class="label">{{ t('orderForm.deliveryDate') }}</text>
        <picker mode="date" :value="form.delivery_date" :start="today" @change="onDateChange">
          <view class="picker-value">{{ form.delivery_date || t('orderForm.deliveryDate') }}</view>
        </picker>
      </view>

      <view v-if="isEdit && deliveryDateChanged" class="field">
        <text class="label">{{ t('orderForm.deliveryChangeReason') }}</text>
        <textarea
          v-model="form.delivery_change_reason"
          class="textarea"
          maxlength="200"
          :placeholder="t('orderForm.deliveryChangeReasonPlaceholder')"
        />
      </view>

      <view class="field">
        <text class="label">{{ t('orderForm.cover') }}</text>
        <view class="cover-row">
          <image
            v-if="coverPreview"
            class="cover-preview"
            :src="coverPreview"
            mode="aspectFill"
            @click="previewCover"
          />
          <view v-else class="cover-preview placeholder">{{ t('orderForm.noCover') }}</view>
          <view class="cover-actions">
            <button size="mini" class="mini" @click="pickCover">{{ t('orderForm.pickCover') }}</button>
            <button
              v-if="coverLocalPath || coverPreview"
              size="mini"
              class="mini danger"
              @click="clearCover"
            >
              {{ t('orderForm.clearCover') }}
            </button>
          </view>
        </view>
        <text class="hint">{{ t('orderForm.coverHint') }}</text>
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
  customerListApi,
  orderCreateApi,
  orderDetailApi,
  orderImageContentUpdateApi,
  orderRichMediaUploadApi,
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
const endCustomers = ref([])
const endCustomerId = ref(null)
const endCustomerName = ref('')
const originalDeliveryDate = ref('')
const coverPreview = ref('')
const coverLocalPath = ref('')
const clearExistingCover = ref(false)
const form = reactive({
  order_no: '',
  name: '',
  requirement: '',
  delivery_date: '',
  delivery_change_reason: '',
})

const isEdit = computed(() => mode.value === 'edit')
const today = computed(() => formatDate(new Date()))
const deliveryDateChanged = computed(
  () => isEdit.value && form.delivery_date && form.delivery_date !== originalDeliveryDate.value,
)
const endCustomerLabels = computed(() =>
  endCustomers.value.map((item) => item.name || String(item.id)),
)
const endCustomerIndex = computed(() => {
  const idx = endCustomers.value.findIndex((item) => item.id === endCustomerId.value)
  return idx >= 0 ? idx : 0
})

function formatDate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function extractFirstImageSrc(html) {
  const match = String(html || '').match(/<img[^>]+src=["']([^"']+)["']/i)
  return match ? match[1] : ''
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
  endCustomers.value = Array.isArray(customer.end_customers) ? customer.end_customers : []
  endCustomerId.value = null
  endCustomerName.value = ''
}

function onEndCustomerChange(e) {
  const idx = Number(e.detail.value)
  const item = endCustomers.value[idx]
  if (!item) return
  endCustomerId.value = item.id
  endCustomerName.value = item.name || ''
}

function onDateChange(e) {
  form.delivery_date = e.detail.value
}

function pickCover() {
  uni.chooseImage({
    count: 1,
    sizeType: ['compressed'],
    sourceType: ['album', 'camera'],
    success: (res) => {
      const path = res.tempFilePaths?.[0]
      if (!path) return
      coverLocalPath.value = path
      coverPreview.value = path
      clearExistingCover.value = false
    },
  })
}

function clearCover() {
  coverLocalPath.value = ''
  coverPreview.value = ''
  if (isEdit.value) clearExistingCover.value = true
}

function previewCover() {
  if (!coverPreview.value) return
  uni.previewImage({ urls: [coverPreview.value] })
}

async function loadEndCustomers(customerKey, preferredId) {
  if (!customerKey) {
    endCustomers.value = []
    return
  }
  try {
    const res = await customerListApi({ search: customerName.value || '', page_size: 50 })
    const items = res.data?.items || res.data?.results || []
    const found = items.find((item) => item.id === customerKey)
    endCustomers.value = Array.isArray(found?.end_customers) ? found.end_customers : []
    if (preferredId) {
      const hit = endCustomers.value.find((item) => item.id === preferredId)
      if (hit) {
        endCustomerId.value = hit.id
        endCustomerName.value = hit.name || endCustomerName.value
      }
    }
  } catch {
    endCustomers.value = []
  }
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
  const reasonErr = err?.errors?.delivery_change_reason
  if (Array.isArray(reasonErr) && reasonErr.length) {
    return reasonErr[0] || t('orderForm.deliveryChangeReasonRequired')
  }
  if (err?.code === 'AUTH_FORBIDDEN') return t('common.noPermission')
  return err?.message || t('common.requestFailed')
}

async function applyCover(targetOrderId) {
  if (clearExistingCover.value) {
    await orderImageContentUpdateApi(targetOrderId, '')
    return
  }
  if (!coverLocalPath.value) return
  const uploaded = await orderRichMediaUploadApi(targetOrderId, coverLocalPath.value)
  const html =
    uploaded?.data?.image_html ||
    (uploaded?.data?.url ? `<p><img src="${uploaded.data.url}" /></p>` : '')
  if (html) {
    await orderImageContentUpdateApi(targetOrderId, html)
  }
}

async function loadOrder() {
  const res = await orderDetailApi(orderId.value)
  const data = res.data || {}
  form.order_no = data.order_no || ''
  form.name = data.name || ''
  form.requirement = data.requirement || ''
  form.delivery_date = data.delivery_date || ''
  form.delivery_change_reason = ''
  originalDeliveryDate.value = data.delivery_date || ''
  customerId.value = data.customer
  customerName.value = data.customer_detail?.name || ''
  endCustomerId.value = data.end_customer || null
  endCustomerName.value = data.end_customer_detail?.name || ''
  coverPreview.value = data.cover_image_url || extractFirstImageSrc(data.image_html) || ''
  coverLocalPath.value = ''
  clearExistingCover.value = false
  await loadEndCustomers(customerId.value, endCustomerId.value)
}

async function onSubmit() {
  const orderNo = (form.order_no || '').trim()
  const name = (form.name || '').trim()
  const deliveryDate = form.delivery_date
  const requirement = (form.requirement || '').trim()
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
  if (deliveryDateChanged.value && !(form.delivery_change_reason || '').trim()) {
    uni.showToast({ title: t('orderForm.deliveryChangeReasonRequired'), icon: 'none' })
    return
  }

  submitting.value = true
  try {
    let targetId = orderId.value
    if (isEdit.value) {
      const payload = {
        order_no: orderNo,
        name,
        delivery_date: deliveryDate,
        end_customer: endCustomerId.value || null,
        requirement,
      }
      if (deliveryDateChanged.value) {
        payload.delivery_change_reason = form.delivery_change_reason.trim()
      }
      await orderUpdateApi(orderId.value, payload)
    } else {
      const res = await orderCreateApi({
        customer: customerId.value,
        order_no: orderNo,
        name,
        delivery_date: deliveryDate,
        end_customer: endCustomerId.value || null,
        requirement,
      })
      targetId = res.data?.id || res.data?.order?.id || orderId.value
    }
    if (targetId && (coverLocalPath.value || clearExistingCover.value)) {
      await applyCover(targetId)
    }
    clearOrdersCache()
    uni.showToast({
      title: isEdit.value ? t('orderForm.updateSuccess') : t('orderForm.createSuccess'),
      icon: 'none',
    })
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
.textarea {
  width: 100%;
  min-height: 140rpx;
  padding: 16rpx 20rpx;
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
.cover-row {
  display: flex;
  gap: 20rpx;
  align-items: center;
}
.cover-preview {
  width: 160rpx;
  height: 160rpx;
  border-radius: 12rpx;
  background: #eef2f5;
  flex-shrink: 0;
}
.cover-preview.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 22rpx;
  color: #889;
  text-align: center;
  padding: 12rpx;
  box-sizing: border-box;
}
.cover-actions {
  display: flex;
  flex-direction: column;
  gap: 12rpx;
}
.mini {
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.mini.danger {
  background: #fceceb !important;
  color: #c45c4a !important;
}
.submit {
  margin-top: 12rpx;
  background: #1a3a4a !important;
  color: #fff !important;
}
</style>
