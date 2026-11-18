<template>
  <AppPage>
    <view v-if="loading && !stock" class="empty">{{ t('common.loading') }}</view>

    <template v-else-if="stock">
      <view class="card hero">
        <image
          v-if="stock.image_url"
          class="hero-image"
          :src="stock.image_url"
          mode="aspectFill"
          @click="previewImage"
        />
        <view v-else class="hero-image placeholder" />
        <view class="hero-info">
          <text class="name">{{ stock.product_detail?.name || '-' }}</text>
          <text class="code">{{ stock.product_detail?.code || '-' }}</text>
          <text class="qty" :class="{ zero: (stock.quantity || 0) <= 0 }">
            {{ stock.quantity ?? 0 }}
            <text v-if="(stock.quantity || 0) <= 0" class="zero-label">{{ t('inventory.zeroStock') }}</text>
          </text>
          <view v-if="canOperate" class="hero-actions">
            <button class="mini-btn" size="mini" @click="onEdit">{{ t('common.edit') }}</button>
            <button class="mini-btn danger" size="mini" @click="openDelete">{{ t('common.delete') }}</button>
          </view>
        </view>
      </view>

      <view class="detail-tabs">
        <text class="tab" :class="{ active: detailTab === 'overview' }" @click="detailTab = 'overview'">{{ t('inventory.tabOverview') }}</text>
        <text class="tab" :class="{ active: detailTab === 'movements' }" @click="detailTab = 'movements'">{{ t('inventory.tabMovements') }}</text>
        <text class="tab" :class="{ active: detailTab === 'profile' }" @click="detailTab = 'profile'">{{ t('inventory.tabProfile') }}</text>
      </view>

      <view v-if="detailTab === 'overview'" class="card">
        <view class="row"><text class="label">{{ t('inventory.shelf') }}</text><text class="value">{{ stock.shelf_location || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('inventory.supplier') }}</text><text class="value">{{ stock.supplier_name || '-' }}</text></view>
        <view v-if="canOperate">
          <text class="section-title">{{ t('inventory.adjust') }}</text>
          <view class="type-row">
            <view class="type-btn" :class="{ active: movementType === 'in' }" @click="movementType = 'in'">
              {{ t('inventory.stockIn') }}
            </view>
            <view class="type-btn" :class="{ active: movementType === 'out' }" @click="movementType = 'out'">
              {{ t('inventory.stockOut') }}
            </view>
          </view>
          <view class="field">
            <text class="field-label">{{ t('inventory.adjustQuantity') }}</text>
            <input v-model="adjustQty" class="field-input" type="number" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('inventory.adjustReason') }}</text>
            <textarea v-model="adjustReason" class="field-textarea" maxlength="500" />
          </view>
          <text v-if="previewBalance != null" class="preview">
            {{ t('inventory.adjustPreview') }}: {{ previewBalance }}
          </text>
          <button class="submit-btn" :loading="submitting" @click="submitAdjust">
            {{ t('inventory.adjustSubmit') }}
          </button>
        </view>
        <view v-else class="readonly-tip">{{ t('inventory.readonlyHint') }}</view>
      </view>

      <view v-else-if="detailTab === 'movements'" class="card">
        <text class="section-title">{{ t('inventory.movements') }}</text>
        <view v-if="!movements.length && !movementsLoading" class="empty-inline">{{ t('inventory.movementsEmpty') }}</view>
        <view v-for="item in movements" :key="item.id" class="movement-row">
          <view class="movement-top">
            <text class="movement-type">{{ item.movement_type_label || item.movement_type }}</text>
            <view class="movement-top-right">
              <text class="movement-qty">{{ item.quantity }}</text>
              <button
                v-if="canOperate"
                class="mini-btn danger"
                size="mini"
                :loading="deletingMovementId === item.id"
                @click="deleteMovement(item)"
              >
                {{ t('inventory.deleteMovement') }}
              </button>
            </view>
          </view>
          <text class="movement-reason">{{ item.reason }}</text>
          <view class="movement-meta">
            <text>{{ formatTime(item.created_at) }}</text>
            <text>{{ t('inventory.balanceAfter') }}: {{ item.balance_after }}</text>
          </view>
          <text class="movement-operator">{{ t('inventory.operator') }}: {{ item.operated_by_name || '-' }}</text>
        </view>
        <view v-if="movementsLoading" class="empty-inline">{{ t('common.loadingMore') }}</view>
        <view v-else-if="!movementsHasMore && movements.length" class="empty-inline">{{ t('common.noMore') }}</view>
      </view>

      <view v-else class="card">
        <view class="row"><text class="label">{{ t('inventory.modelNo') }}</text><text class="value">{{ stock.model_no || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('inventory.spec') }}</text><text class="value">{{ stock.specification || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('inventory.shelf') }}</text><text class="value">{{ stock.shelf_location || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('inventory.supplier') }}</text><text class="value">{{ stock.supplier_name || '-' }}</text></view>
      </view>
    </template>

    <view v-if="deleteOpen" class="mask" @click="deleteOpen = false">
      <view class="dialog" @click.stop>
        <text class="dialog-title">{{ t('inventoryForm.deleteTitle') }}</text>
        <textarea
          v-model="deleteReason"
          class="dialog-textarea"
          maxlength="500"
          :placeholder="t('inventoryForm.deleteReason')"
        />
        <view class="dialog-actions">
          <button size="mini" @click="deleteOpen = false">{{ t('common.cancel') }}</button>
          <button
            class="danger-btn"
            size="mini"
            :loading="deleting"
            @click="submitDelete"
          >
            {{ t('common.delete') }}
          </button>
        </view>
      </view>
    </view>
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  inventoryAdjustApi,
  inventoryDeleteApi,
  inventoryDetailApi,
  inventoryMovementDeleteApi,
  inventoryMovementsApi,
} from '../../api/index.js'
import AppPage from '../../components/app/AppPage.vue'
import { setNavTitle } from '../../i18n/index.js'
import { getUser } from '../../stores/auth.js'
import { canOperateInventory } from '../../utils/permissions.js'

const { t } = useI18n()

const stockId = ref(0)
const productId = ref(0)
const stock = ref(null)
const detailTab = ref('overview')
const loading = ref(false)
const submitting = ref(false)
const movementType = ref('in')
const adjustQty = ref('')
const adjustReason = ref('')
const movements = ref([])
const movementsLoading = ref(false)
const movementsPage = ref(1)
const movementsTotalPages = ref(1)
const deleteOpen = ref(false)
const deleteReason = ref('')
const deleting = ref(false)
const deletingMovementId = ref(0)

const canOperate = computed(() => canOperateInventory(getUser()))
const movementsHasMore = computed(() => movementsPage.value < movementsTotalPages.value)
const previewBalance = computed(() => {
  const qty = Number(adjustQty.value)
  if (!Number.isInteger(qty) || qty < 1 || !stock.value) return null
  const current = Number(stock.value.quantity) || 0
  return movementType.value === 'out' ? current - qty : current + qty
})

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').slice(0, 16)
}

function previewImage() {
  if (!stock.value?.image_url) return
  uni.previewImage({ urls: [stock.value.image_url] })
}

function onEdit() {
  uni.navigateTo({ url: `/pages/inventory-form/index?mode=edit&id=${stockId.value}` })
}

function openDelete() {
  deleteReason.value = ''
  deleteOpen.value = true
}

async function submitDelete() {
  const reason = (deleteReason.value || '').trim()
  if (!reason) {
    uni.showToast({ title: t('inventoryForm.deleteReasonRequired'), icon: 'none' })
    return
  }
  deleting.value = true
  try {
    await inventoryDeleteApi(stockId.value, reason)
    deleteOpen.value = false
    uni.showToast({ title: t('inventoryForm.deleteSuccess'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
  } catch (err) {
    uni.showToast({
      title: err?.code === 'AUTH_FORBIDDEN' ? t('common.noPermission') : (err?.message || t('common.requestFailed')),
      icon: 'none',
    })
  } finally {
    deleting.value = false
  }
}

function mapAdjustError(err) {
  if (err?.code === 'INVENTORY_INSUFFICIENT') return t('inventory.insufficient')
  if (err?.code === 'PERMISSION_DENIED' || err?.code === 'AUTH_FORBIDDEN') return t('inventory.noPermission')
  return err?.message || t('common.requestFailed')
}

async function loadStock() {
  loading.value = true
  try {
    const res = await inventoryDetailApi(stockId.value)
    stock.value = res.data || null
    if (stock.value?.product && !productId.value) {
      productId.value = stock.value.product
    }
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
  }
}

async function loadMovements(reset = true) {
  if (!productId.value) return
  if (reset) {
    movementsPage.value = 1
    movementsTotalPages.value = 1
  }
  movementsLoading.value = true
  try {
    const res = await inventoryMovementsApi({
      product_id: productId.value,
      page: reset ? 1 : movementsPage.value + 1,
      page_size: 20,
    })
    const data = res.data || {}
    const rows = data.items || []
    const pagination = data.pagination || {}
    movementsTotalPages.value = pagination.total_pages || 1
    movementsPage.value = pagination.page || (reset ? 1 : movementsPage.value + 1)
    movements.value = reset ? rows : movements.value.concat(rows)
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    movementsLoading.value = false
  }
}

function deleteMovement(item) {
  if (!canOperate.value || !item?.id || deletingMovementId.value) return
  uni.showModal({
    title: t('inventory.deleteMovement'),
    content: t('inventory.deleteMovementConfirm'),
    success: async (res) => {
      if (!res.confirm) return
      deletingMovementId.value = item.id
      try {
        await inventoryMovementDeleteApi(item.id)
        uni.showToast({ title: t('inventory.deleteMovementSuccess'), icon: 'none' })
        await Promise.all([loadStock(), loadMovements(true)])
      } catch (err) {
        uni.showToast({
          title:
            err?.code === 'AUTH_FORBIDDEN' || err?.code === 'PERMISSION_DENIED'
              ? t('inventory.noPermission')
              : (err?.message || t('common.requestFailed')),
          icon: 'none',
        })
        await loadStock()
      } finally {
        deletingMovementId.value = 0
      }
    },
  })
}

async function submitAdjust() {
  const qty = Number(adjustQty.value)
  const reason = (adjustReason.value || '').trim()
  if (!Number.isInteger(qty) || qty < 1) {
    uni.showToast({ title: t('inventory.adjustQuantity'), icon: 'none' })
    return
  }
  if (!reason) {
    uni.showToast({ title: t('inventory.adjustReason'), icon: 'none' })
    return
  }
  submitting.value = true
  try {
    const res = await inventoryAdjustApi({
      product_id: productId.value,
      movement_type: movementType.value,
      quantity: qty,
      reason,
    })
    if (res.data?.stock) {
      stock.value = res.data.stock
    }
    adjustQty.value = ''
    adjustReason.value = ''
    uni.showToast({ title: t('inventory.adjustSuccess'), icon: 'none' })
    await loadMovements(true)
  } catch (err) {
    uni.showToast({ title: mapAdjustError(err), icon: 'none' })
    await loadStock()
  } finally {
    submitting.value = false
  }
}

onLoad((query) => {
  stockId.value = Number(query.id) || 0
  productId.value = Number(query.productId) || 0
  setNavTitle('nav.inventoryDetail')
  if (!stockId.value) {
    uni.showToast({ title: t('common.loadFailed'), icon: 'none' })
    return
  }
  loadStock().then(() => loadMovements(true))
})

onShow(() => {
  if (!stockId.value || !stock.value) return
  loadStock().catch(() => {})
})

onReachBottom(() => {
  if (movementsLoading.value || !movementsHasMore.value) return
  loadMovements(false)
})
</script>

<style scoped>
.detail-tabs {
  display: flex;
  background: #fff;
  border-radius: 12rpx;
  overflow: hidden;
  margin-bottom: 16rpx;
}
.detail-tabs .tab {
  flex: 1;
  text-align: center;
  padding: 22rpx 0;
  font-size: 26rpx;
  color: #667;
}
.detail-tabs .tab.active {
  color: #126b62;
  font-weight: 600;
  border-bottom: 4rpx solid #126b62;
}
.preview {
  display: block;
  margin: 8rpx 0 16rpx;
  font-size: 26rpx;
  color: #126b62;
}
.zero-label {
  margin-left: 12rpx;
  font-size: 22rpx;
}
.card {
  background: #fff;
  border-radius: 14rpx;
  padding: 24rpx 28rpx;
  margin-bottom: 20rpx;
}
.hero {
  display: flex;
  gap: 24rpx;
  align-items: center;
}
.hero-image {
  width: 180rpx;
  height: 180rpx;
  border-radius: 14rpx;
  background: #eef2f5;
  flex-shrink: 0;
}
.hero-image.placeholder {
  background: #eef2f5;
}
.hero-info {
  flex: 1;
  min-width: 0;
}
.code {
  display: block;
  font-size: 32rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.name {
  display: block;
  margin-top: 10rpx;
  font-size: 28rpx;
  color: #222;
}
.qty {
  display: block;
  margin-top: 16rpx;
  font-size: 30rpx;
  color: #1a3a4a;
}
.qty.zero {
  color: #c45c4a;
}
.hero-actions {
  display: flex;
  gap: 12rpx;
  margin-top: 16rpx;
}
.mini-btn {
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
.mini-btn.danger {
  background: #fceceb !important;
  color: #c45c4a !important;
}
.mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40rpx;
  box-sizing: border-box;
}
.dialog {
  width: 100%;
  background: #fff;
  border-radius: 14rpx;
  padding: 28rpx;
}
.dialog-title {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 16rpx;
}
.dialog-textarea {
  width: 100%;
  min-height: 160rpx;
  background: #f8fafb;
  border-radius: 10rpx;
  padding: 16rpx;
  box-sizing: border-box;
  font-size: 26rpx;
}
.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12rpx;
  margin-top: 20rpx;
}
.danger-btn {
  background: #c45c4a !important;
  color: #fff !important;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 20rpx;
  padding: 22rpx 0;
  border-bottom: 1px solid #eef2f5;
}
.row:last-child {
  border-bottom: none;
}
.label {
  font-size: 26rpx;
  color: #7a8a94;
  flex-shrink: 0;
}
.value {
  font-size: 26rpx;
  color: #1a3a4a;
  text-align: right;
  word-break: break-all;
}
.section-title {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 20rpx;
}
.type-row {
  display: flex;
  gap: 16rpx;
  margin-bottom: 20rpx;
}
.type-btn {
  flex: 1;
  text-align: center;
  padding: 18rpx 0;
  border-radius: 10rpx;
  background: #eef2f5;
  color: #667;
  font-size: 28rpx;
}
.type-btn.active {
  background: #1a3a4a;
  color: #fff;
}
.field {
  margin-bottom: 20rpx;
}
.field-label {
  display: block;
  font-size: 26rpx;
  color: #667;
  margin-bottom: 10rpx;
}
.field-input,
.field-textarea {
  width: 100%;
  box-sizing: border-box;
  background: #f8fafb;
  border-radius: 10rpx;
  padding: 16rpx 20rpx;
  font-size: 28rpx;
}
.field-textarea {
  min-height: 140rpx;
}
.submit-btn {
  margin-top: 8rpx;
  background: #1a3a4a !important;
  color: #fff !important;
}
.readonly-tip {
  font-size: 24rpx;
  color: #8a6d3b;
  line-height: 1.5;
}
.movement-row {
  padding: 20rpx 0;
  border-bottom: 1px solid #eef2f5;
}
.movement-row:last-child {
  border-bottom: none;
}
.movement-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12rpx;
}
.movement-top-right {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.movement-type {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.movement-qty {
  font-size: 28rpx;
  color: #2a6f7a;
}
.movement-reason {
  display: block;
  margin-top: 8rpx;
  font-size: 26rpx;
  color: #444;
}
.movement-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #889;
}
.movement-operator {
  display: block;
  margin-top: 6rpx;
  font-size: 24rpx;
  color: #889;
}
.empty,
.empty-inline {
  text-align: center;
  padding: 24rpx;
  color: #889;
  font-size: 26rpx;
}
</style>
