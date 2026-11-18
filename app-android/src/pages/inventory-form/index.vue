<template>
  <view class="page">
    <view class="card">
      <view class="field">
        <text class="label">{{ t('inventoryForm.image') }}</text>
        <view class="image-box" @click="onPickImage">
          <image v-if="imagePreview" class="preview" :src="imagePreview" mode="aspectFill" />
          <text v-else class="pick-hint">{{ t('inventoryForm.pickImage') }}</text>
        </view>
      </view>

      <view class="field">
        <text class="label">{{ t('inventoryForm.code') }}</text>
        <input v-model="form.code" class="input" maxlength="64" />
      </view>
      <view class="field">
        <text class="label">{{ t('inventoryForm.name') }}</text>
        <input v-model="form.name" class="input" maxlength="200" />
      </view>
      <view class="field">
        <text class="label">{{ t('inventoryForm.modelNo') }}</text>
        <input v-model="form.model_no" class="input" maxlength="200" />
      </view>
      <view v-if="!isEdit" class="field">
        <text class="label">{{ t('inventoryForm.quantity') }}</text>
        <input v-model="form.quantity" class="input" type="number" />
      </view>
      <view v-else class="hint">{{ t('inventoryForm.quantityHint') }}</view>
      <view class="field">
        <text class="label">{{ t('inventoryForm.shelf') }}</text>
        <input v-model="form.shelf_location" class="input" maxlength="200" />
      </view>
      <view class="field">
        <text class="label">{{ t('inventoryForm.supplier') }}</text>
        <input v-model="form.supplier_name" class="input" maxlength="200" />
      </view>

      <button class="submit" :loading="submitting" @click="onSubmit">
        {{ t('inventoryForm.submit') }}
      </button>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  inventoryCreateApi,
  inventoryDetailApi,
  inventoryUpdateApi,
} from '../../api/index.js'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { canOperateInventory } from '../../utils/permissions.js'

const MAX_IMAGE_BYTES = 5 * 1024 * 1024
const { t } = useI18n()

const mode = ref('create')
const stockId = ref(0)
const submitting = ref(false)
const imagePath = ref('')
const imagePreview = ref('')
const imageSize = ref(0)
const form = reactive({
  code: '',
  name: '',
  model_no: '',
  quantity: '0',
  shelf_location: '',
  supplier_name: '',
})

const isEdit = computed(() => mode.value === 'edit')

function mapError(err) {
  if (err?.code === 'PRODUCT_CODE_EXISTS') return t('inventoryForm.codeExists')
  if (err?.code === 'AUTH_FORBIDDEN') return t('common.noPermission')
  const codeErr = err?.errors?.code
  if (Array.isArray(codeErr) && codeErr.length) return String(codeErr[0])
  return err?.message || t('common.requestFailed')
}

function onPickImage() {
  uni.chooseImage({
    count: 1,
    sizeType: ['compressed'],
    success(res) {
      const path = res.tempFilePaths?.[0]
      if (!path) return
      const file = res.tempFiles?.[0]
      const size = file?.size || 0
      if (size > MAX_IMAGE_BYTES) {
        uni.showToast({ title: t('inventoryForm.imageTooLarge'), icon: 'none' })
        return
      }
      imagePath.value = path
      imagePreview.value = path
      imageSize.value = size
    },
  })
}

async function loadStock() {
  const res = await inventoryDetailApi(stockId.value)
  const data = res.data || {}
  form.code = data.product_detail?.code || ''
  form.name = data.product_detail?.name || ''
  form.model_no = data.model_no || ''
  form.shelf_location = data.shelf_location || ''
  form.supplier_name = data.supplier_name || ''
  imagePreview.value = data.image_url || ''
  imagePath.value = ''
}

async function onSubmit() {
  const code = (form.code || '').trim()
  const name = (form.name || '').trim()
  const modelNo = (form.model_no || '').trim()
  const shelf = (form.shelf_location || '').trim()
  const supplier = (form.supplier_name || '').trim()

  if (!code || !name || !modelNo || !shelf) {
    uni.showToast({ title: t('inventoryForm.fillRequired'), icon: 'none' })
    return
  }

  if (!isEdit.value) {
    if (!imagePath.value) {
      uni.showToast({ title: t('inventoryForm.imageRequired'), icon: 'none' })
      return
    }
    const qty = Number(form.quantity)
    if (!Number.isInteger(qty) || qty < 0) {
      uni.showToast({ title: t('inventoryForm.fillRequired'), icon: 'none' })
      return
    }
    if (imageSize.value > MAX_IMAGE_BYTES) {
      uni.showToast({ title: t('inventoryForm.imageTooLarge'), icon: 'none' })
      return
    }
  }

  submitting.value = true
  try {
    if (isEdit.value) {
      const fields = {
        code,
        name,
        model_no: modelNo,
        shelf_location: shelf,
        supplier_name: supplier,
      }
      await inventoryUpdateApi(stockId.value, {
        filePath: imagePath.value || undefined,
        fields,
      })
      uni.showToast({ title: t('inventoryForm.updateSuccess'), icon: 'none' })
    } else {
      await inventoryCreateApi({
        filePath: imagePath.value,
        fields: {
          code,
          name,
          model_no: modelNo,
          quantity: Number(form.quantity),
          shelf_location: shelf,
          supplier_name: supplier,
        },
      })
      uni.showToast({ title: t('inventoryForm.createSuccess'), icon: 'none' })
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
  if (!canOperateInventory(getUser())) {
    uni.showToast({ title: t('common.noPermission'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
    return
  }
  mode.value = query.mode === 'edit' ? 'edit' : 'create'
  stockId.value = Number(query.id) || 0
  setNavTitle(mode.value === 'edit' ? 'inventoryForm.editTitle' : 'inventoryForm.createTitle')
  if (mode.value === 'edit') {
    if (!stockId.value) {
      uni.showToast({ title: t('common.loadFailed'), icon: 'none' })
      return
    }
    try {
      await loadStock()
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
  margin-bottom: 24rpx;
}
.label {
  display: block;
  font-size: 26rpx;
  color: #667;
  margin-bottom: 10rpx;
}
.input {
  height: 76rpx;
  padding: 0 20rpx;
  background: #f8fafb;
  border-radius: 10rpx;
  font-size: 28rpx;
  box-sizing: border-box;
}
.image-box {
  height: 240rpx;
  border-radius: 12rpx;
  background: #f8fafb;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.preview {
  width: 100%;
  height: 100%;
}
.pick-hint {
  font-size: 26rpx;
  color: #889;
}
.hint {
  display: block;
  margin-bottom: 20rpx;
  font-size: 24rpx;
  color: #889;
}
.submit {
  margin-top: 8rpx;
  background: #1a3a4a !important;
  color: #fff !important;
}
</style>
