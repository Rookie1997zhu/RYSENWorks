<template>
  <AppPage>
    <view class="toolbar">
      <text class="order-hint">{{ orderNo || '-' }}</text>
      <AppButton
        v-if="canCreate"
        variant="primary"
        size="mini"
        :loading="creating"
        :disabled="creating"
        @click="onCreate"
      >
        {{ t('bom.create') }}
      </AppButton>
    </view>

    <view v-if="loading && !items.length" class="empty">{{ t('common.loading') }}</view>
    <PageState v-else-if="!items.length" :title="t('bom.empty')" />

    <view
      v-for="item in items"
      :key="item.id"
      class="card"
      @click="openDetail(item.id)"
    >
      <BusinessRow
        :title="item.title || t('bom.listTitle')"
        :meta="`${t('bom.version')}: ${item.version || '-'} · ${t('bom.mc')}: ${item.summary?.mc || '-'}`"
        :value="''"
      >
        <template #trailing>
          <StatusChip
            :tone="item.status === 'confirmed' ? 'success' : 'neutral'"
            :label="statusLabel(item.status)"
          />
        </template>
      </BusinessRow>
      <view class="card-foot">
        <text class="gen">{{ genLabel(item.generation_status) }}</text>
        <AppButton
          v-if="canDeleteBom"
          variant="danger"
          size="mini"
          @click.stop="onDelete(item)"
        >{{ t('common.delete') }}</AppButton>
      </view>
    </view>
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { bomCreateApi, bomDeleteApi, orderBomListApi } from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import BusinessRow from '../../components/app/BusinessRow.vue'
import PageState from '../../components/app/PageState.vue'
import StatusChip from '../../components/app/StatusChip.vue'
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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: $rw-space-lg;
}
.order-hint {
  font-size: $rw-font-body;
  color: $rw-brand;
  font-weight: 600;
}
.empty {
  text-align: center;
  color: $rw-muted;
  padding: 80rpx 24rpx;
  font-size: $rw-font-aux;
}
.card {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  margin-bottom: $rw-space-lg;
  overflow: hidden;
}
.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 $rw-space-lg $rw-space-md;
}
.gen {
  font-size: $rw-font-chip;
  color: $rw-muted;
}
</style>
