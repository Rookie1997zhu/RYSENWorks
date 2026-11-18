<template>
  <view class="panel">
    <view class="head">
      <text class="title">{{ t('orderDetail.qualityInspection.title') }}</text>
      <view v-if="canWrite" class="actions">
        <button class="primary" size="mini" @click="openCreate">{{ t('orderDetail.qualityInspection.add') }}</button>
      </view>
    </view>
    <view v-if="loading" class="muted">{{ t('common.loading') }}</view>
    <view v-else-if="!rows.length" class="muted">{{ t('orderDetail.qualityInspection.empty') }}</view>
    <view v-for="row in rows" :key="row.id" class="row">
      <text class="date">{{ row.work_date }} · {{ kindLabel(row.kind) }}</text>
      <text class="meta">
        <template v-if="row.kind === 'incoming'">
          {{ t('orderDetail.qualityInspection.partName') }} {{ row.part_name }}
          ·
        </template>
        {{ t('orderDetail.qualityInspection.totalQty') }} {{ row.inspected_qty ?? '—' }}
        · {{ t('orderDetail.qualityInspection.defectQty') }} {{ row.defect_qty }}
        · {{ t('orderDetail.qualityInspection.defectRate') }} {{ formatRate(row.defect_rate) }}
      </text>
      <text v-if="row.remark" class="meta">{{ row.remark }}</text>
      <view v-if="canWrite" class="row-actions">
        <text class="link" @click="openEdit(row)">{{ t('common.edit') }}</text>
        <text class="danger" @click="removeRow(row)">{{ t('common.delete') }}</text>
      </view>
    </view>

    <view v-if="dialogVisible" class="mask">
      <view class="dialog">
        <text class="dialog-title">
          {{ editingId ? t('orderDetail.qualityInspection.edit') : t('orderDetail.qualityInspection.add') }}
        </text>
        <text class="label">{{ t('orderDetail.qualityInspection.workDate') }}</text>
        <picker mode="date" :value="form.work_date" @change="onDate">
          <view class="picker">{{ form.work_date || t('orderDetail.qualityInspection.workDateRequired') }}</view>
        </picker>
        <text class="label">{{ t('orderDetail.qualityInspection.kind') }}</text>
        <view class="kind-row">
          <button
            size="mini"
            :class="form.kind === 'incoming' ? 'primary' : 'ghost'"
            @click="form.kind = 'incoming'"
          >
            {{ t('orderDetail.qualityInspection.kindIncoming') }}
          </button>
          <button
            size="mini"
            :class="form.kind === 'finished' ? 'primary' : 'ghost'"
            @click="form.kind = 'finished'"
          >
            {{ t('orderDetail.qualityInspection.kindFinished') }}
          </button>
        </view>
        <template v-if="form.kind === 'incoming'">
          <text class="label">{{ t('orderDetail.qualityInspection.partName') }}</text>
          <input class="input" v-model="form.part_name" maxlength="200" />
        </template>
        <text class="label">{{ t('orderDetail.qualityInspection.totalQty') }}</text>
        <input class="input" type="number" v-model="form.inspected_qty" />
        <text class="label">{{ t('orderDetail.qualityInspection.defectQty') }}</text>
        <input class="input" type="number" v-model="form.defect_qty" />
        <text class="label">
          {{ t('orderDetail.qualityInspection.defectRate') }} {{ formatRate(previewRate) }}
        </text>
        <text class="label">{{ t('orderDetail.qualityInspection.remark') }}</text>
        <textarea class="textarea" v-model="form.remark" maxlength="2000" />
        <view class="dialog-actions">
          <button size="mini" @click="dialogVisible = false">{{ t('common.cancel') }}</button>
          <button class="primary" size="mini" :loading="saving" @click="save">{{ t('common.save') }}</button>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  orderQualityInspectionCreateApi,
  orderQualityInspectionDeleteApi,
  orderQualityInspectionListApi,
  orderQualityInspectionUpdateApi,
} from '../api/index.js'
import { getUser } from '../stores/auth.js'

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})

const { t, te } = useI18n()
const canWrite = computed(() => {
  const role = getUser()?.role
  return role === 'admin' || role === 'production'
})

const rows = ref([])
const loading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const form = reactive({
  work_date: '',
  kind: 'incoming',
  part_name: '',
  inspected_qty: '0',
  defect_qty: '0',
  remark: '',
})

const previewRate = computed(() => {
  const inspected = Number(form.inspected_qty) || 0
  const defect = Number(form.defect_qty) || 0
  if (inspected <= 0) return null
  return defect / inspected
})

function failMessage(err) {
  const code = err && err.code
  if (code && te(`errors.${code}`)) return t(`errors.${code}`)
  return (err && err.message) || t('common.loadFailed')
}

function kindLabel(kind) {
  if (kind === 'incoming') return t('orderDetail.qualityInspection.kindIncoming')
  if (kind === 'finished') return t('orderDetail.qualityInspection.kindFinished')
  return kind || '—'
}

function formatRate(rate) {
  if (rate === null || rate === undefined || rate === '') return '—'
  const number = Number(rate)
  if (!Number.isFinite(number)) return '—'
  return `${(number * 100).toFixed(2)}%`
}

function todayIso() {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function onDate(event) {
  form.work_date = event.detail.value
}

async function load() {
  if (!props.orderId) return
  loading.value = true
  try {
    const res = await orderQualityInspectionListApi(props.orderId)
    const payload = res.data
    rows.value = Array.isArray(payload) ? payload : (payload?.items || [])
  } catch (err) {
    rows.value = []
    uni.showToast({ title: failMessage(err), icon: 'none' })
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingId.value = null
  form.work_date = todayIso()
  form.kind = 'incoming'
  form.part_name = ''
  form.inspected_qty = '0'
  form.defect_qty = '0'
  form.remark = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.work_date = row.work_date
  form.kind = row.kind
  form.part_name = row.part_name || ''
  form.inspected_qty = String(row.inspected_qty ?? 0)
  form.defect_qty = String(row.defect_qty ?? 0)
  form.remark = row.remark || ''
  dialogVisible.value = true
}

function validateForm() {
  if (!form.work_date) return t('orderDetail.qualityInspection.workDateRequired')
  if (form.kind !== 'incoming' && form.kind !== 'finished') {
    return t('orderDetail.qualityInspection.kindRequired')
  }
  const defect = Number(form.defect_qty)
  const inspected = Number(form.inspected_qty)
  if (!Number.isFinite(defect) || defect < 0) return t('orderDetail.qualityInspection.qtyRequired')
  if (form.kind === 'incoming' && !String(form.part_name || '').trim()) {
    return t('orderDetail.qualityInspection.partNameRequired')
  }
  if (!Number.isFinite(inspected) || inspected < 0) return t('orderDetail.qualityInspection.qtyRequired')
  if (defect > inspected) return t('orderDetail.qualityInspection.defectTooLarge')
  if (inspected === 0 && defect > 0) return t('orderDetail.qualityInspection.defectNeedInspected')
  return ''
}

function buildPayload() {
  const payload = {
    work_date: form.work_date,
    kind: form.kind,
    defect_qty: Number(form.defect_qty) || 0,
    remark: form.remark || '',
  }
  payload.inspected_qty = Number(form.inspected_qty) || 0
  if (form.kind === 'incoming') payload.part_name = String(form.part_name || '').trim()
  return payload
}

async function save() {
  const message = validateForm()
  if (message) {
    uni.showToast({ title: message, icon: 'none' })
    return
  }
  saving.value = true
  const payload = buildPayload()
  try {
    if (editingId.value) {
      await orderQualityInspectionUpdateApi(props.orderId, editingId.value, payload)
      uni.showToast({ title: t('orderDetail.qualityInspection.updateSuccess'), icon: 'none' })
    } else {
      await orderQualityInspectionCreateApi(props.orderId, payload)
      uni.showToast({ title: t('orderDetail.qualityInspection.createSuccess'), icon: 'none' })
    }
    dialogVisible.value = false
    await load()
  } catch (err) {
    uni.showToast({ title: failMessage(err), icon: 'none' })
  } finally {
    saving.value = false
  }
}

function removeRow(row) {
  uni.showModal({
    title: t('common.confirm'),
    content: t('orderDetail.qualityInspection.deleteConfirm'),
    success: async (res) => {
      if (!res.confirm) return
      try {
        await orderQualityInspectionDeleteApi(props.orderId, row.id)
        uni.showToast({ title: t('orderDetail.qualityInspection.deleteSuccess'), icon: 'none' })
        await load()
      } catch (err) {
        uni.showToast({ title: failMessage(err), icon: 'none' })
      }
    },
  })
}

watch(() => props.orderId, load, { immediate: true })
</script>

<style scoped>
.panel {
  background: #f7fafb;
  border-radius: 12rpx;
  padding: 16rpx;
  margin-bottom: 16rpx;
}
.head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12rpx; }
.title { font-size: 28rpx; font-weight: 600; color: #1a3a4a; }
.actions, .kind-row { display: flex; flex-wrap: wrap; gap: 8rpx; }
.kind-row { margin-top: 8rpx; }
.primary { background: #1a3a4a !important; color: #fff !important; }
.ghost { background: #fff !important; color: #1a3a4a !important; }
.row { padding: 12rpx 0; border-top: 1px solid #e6eef2; }
.date { display: block; font-size: 26rpx; font-weight: 600; }
.meta, .muted, .label { display: block; font-size: 24rpx; color: #5a6f7a; margin-top: 4rpx; }
.row-actions { display: flex; gap: 24rpx; margin-top: 8rpx; }
.link { color: #1a6f8a; font-size: 24rpx; }
.danger { color: #c45c4a; font-size: 24rpx; }
.mask {
  position: fixed;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 30;
  display: flex;
  align-items: flex-end;
}
.dialog {
  width: 100%;
  background: #fff;
  border-radius: 20rpx 20rpx 0 0;
  padding: 28rpx 28rpx calc(28rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.dialog-title { display: block; font-size: 32rpx; font-weight: 600; margin-bottom: 12rpx; }
.picker, .input, .textarea {
  background: #f4f6f8;
  border-radius: 10rpx;
  padding: 16rpx;
  font-size: 28rpx;
  margin-top: 8rpx;
}
.textarea { width: 100%; min-height: 120rpx; box-sizing: border-box; }
.dialog-actions { display: flex; justify-content: flex-end; gap: 16rpx; margin-top: 20rpx; }
</style>
