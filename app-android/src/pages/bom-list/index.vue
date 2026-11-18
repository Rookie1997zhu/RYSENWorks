<template>
  <AppPage>
    <view class="toolbar">
      <text class="order-hint">{{ orderNo || '-' }}</text>
      <button
        v-if="canCreate"
        class="create-btn"
        size="mini"
        :loading="creating"
        :disabled="creating"
        @click="onCreate"
      >
        {{ t('bom.create') }}
      </button>
    </view>

    <view v-if="loading && !items.length" class="empty">{{ t('common.loading') }}</view>
    <view v-else-if="!items.length" class="empty">{{ t('bom.empty') }}</view>

    <view
      v-for="item in items"
      :key="item.id"
      class="card"
      @click="openDetail(item.id)"
    >
      <view class="card-top">
        <text class="title">{{ item.title || t('bom.listTitle') }}</text>
        <text class="status" :class="item.status">{{ statusLabel(item.status) }}</text>
      </view>
      <view class="meta">
        <text>{{ t('bom.version') }}: {{ item.version || '-' }}</text>
        <text>{{ t('bom.mc') }}: {{ item.summary?.mc || '-' }}</text>
      </view>
      <view class="meta">
        <text>{{ genLabel(item.generation_status) }}</text>
          <text v-if="canDeleteBom" class="delete-link" @click.stop="onDelete(item)">{{ t('common.delete') }}</text>
      </view>
    </view>
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { bomCreateApi, bomDeleteApi, orderBomListApi } from '../../api/index.js'
import AppPage from '../../components/app/AppPage.vue'
import { setNavTitle } from '../../i18n/index.js'
import { getUser } from '../../stores/auth.js'
import { can, isCustomer } from '../../utils/permissions.js'

const { t } = useI18n()

const orderId = ref(0)
const orderNo = ref('')
const items = ref([])
const loading = ref(false)
const creating = ref(false)

const user = computed(() => getUser())
const canWrite = computed(() => can(user.value, 'bom.edit') || can(user.value, 'bom.create'))
const canCreate = computed(() => can(user.value, 'bom.create'))
const canDeleteBom = computed(() => can(user.value, 'bom.delete'))

function statusLabel(status) {
  if (status === 'confirmed') return t('bom.statusConfirmed')
  return t('bom.statusDraft')
}

function genLabel(status) {
  const map = {
    idle: 'bom.genIdle',
    pending: 'bom.genPending',
    processing: 'bom.genProcessing',
    done: 'bom.genDone',
    failed: 'bom.genFailed',
  }
  return t(map[status] || 'bom.genIdle')
}

async function loadList() {
  if (!orderId.value) return
  loading.value = true
  try {
    const res = await orderBomListApi(orderId.value)
    items.value = Array.isArray(res.data) ? res.data : []
  } catch (err) {
    uni.showToast({ title: err?.message || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
  }
}

function openDetail(id) {
  uni.navigateTo({ url: `/pages/bom-detail/index?id=${id}` })
}

async function onCreate() {
  if (!canCreate.value) {
    uni.showToast({ title: t('common.noPermission'), icon: 'none' })
    return
  }
  creating.value = true
  try {
    const res = await bomCreateApi(orderId.value, {})
    uni.showToast({ title: t('bom.createSuccess'), icon: 'none' })
    const id = res.data?.id
    if (id) {
      uni.navigateTo({ url: `/pages/bom-detail/index?id=${id}` })
    } else {
      await loadList()
    }
  } catch (err) {
    uni.showToast({
      title: err?.code === 'AUTH_FORBIDDEN' || err?.code === 'PERMISSION_DENIED'
        ? t('common.noPermission')
        : (err?.message || t('common.requestFailed')),
      icon: 'none',
    })
  } finally {
    creating.value = false
  }
}

function onDelete(item) {
  uni.showModal({
    title: t('common.delete'),
    content: t('bom.deleteConfirm'),
    success: async (res) => {
      if (!res.confirm) return
      try {
        await bomDeleteApi(item.id)
        uni.showToast({ title: t('bom.deleteSuccess'), icon: 'none' })
        await loadList()
      } catch (err) {
        uni.showToast({
          title: err?.code === 'AUTH_FORBIDDEN' || err?.code === 'PERMISSION_DENIED'
            ? t('common.noPermission')
            : (err?.message || t('common.requestFailed')),
          icon: 'none',
        })
      }
    },
  })
}

onLoad((query) => {
  orderId.value = Number(query.orderId) || 0
  orderNo.value = decodeURIComponent(query.orderNo || '')
  setNavTitle('nav.bomList')
  if (isCustomer(getUser())) {
    uni.showToast({ title: t('common.noPermission'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
    return
  }
  if (!orderId.value) {
    uni.showToast({ title: t('common.loadFailed'), icon: 'none' })
    return
  }
  loadList()
})

onShow(() => {
  if (!orderId.value || isCustomer(getUser())) return
  loadList()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f4f6f8;
  padding: 24rpx;
  box-sizing: border-box;
}
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20rpx;
}
.order-hint {
  font-size: 28rpx;
  color: #1a3a4a;
  font-weight: 600;
}
.create-btn {
  background: #1a3a4a;
  color: #fff;
  border: none;
}
.empty {
  text-align: center;
  color: #7a8a94;
  padding: 80rpx 24rpx;
  font-size: 28rpx;
}
.card {
  background: #fff;
  border-radius: 16rpx;
  padding: 28rpx;
  margin-bottom: 20rpx;
  box-shadow: 0 4rpx 16rpx rgba(26, 58, 74, 0.06);
}
.card-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16rpx;
  margin-bottom: 12rpx;
}
.title {
  flex: 1;
  font-size: 30rpx;
  color: #1a3a4a;
  font-weight: 600;
}
.status {
  font-size: 22rpx;
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
  background: #eef2f5;
  color: #5a6a74;
}
.status.confirmed {
  background: #e6f4ea;
  color: #1b7a3d;
}
.meta {
  display: flex;
  justify-content: space-between;
  gap: 16rpx;
  font-size: 24rpx;
  color: #7a8a94;
  margin-top: 8rpx;
}
.delete-link {
  color: #c0392b;
}
</style>
