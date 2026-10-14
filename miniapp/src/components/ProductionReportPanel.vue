<template>
  <view class="panel">
    <view class="head">
      <text class="title">{{ t('orderDetail.productionReport.title') }}</text>
      <view v-if="canWrite" class="actions">
        <button class="ghost" size="mini" :loading="downloading" @click="downloadTemplate">
          {{ t('orderDetail.productionReport.downloadTemplate') }}
        </button>
        <button class="primary" size="mini" @click="openCreate">{{ t('orderDetail.productionReport.add') }}</button>
      </view>
    </view>
    <view v-if="loading" class="muted">{{ t('common.loading') }}</view>
    <view v-else-if="!rows.length" class="muted">{{ t('orderDetail.productionReport.empty') }}</view>
    <view v-for="row in rows" :key="row.id" class="row">
      <text class="date">{{ row.work_date }}</text>
      <text class="meta">
        {{ t('orderDetail.productionReport.completedQty') }} {{ row.completed_qty }}
        · {{ t('orderDetail.productionReport.defectQty') }} {{ row.defect_qty }}
        · {{ t('orderDetail.productionReport.defectRate') }} {{ formatRate(row.defect_rate) }}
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
          {{ editingId ? t('orderDetail.productionReport.edit') : t('orderDetail.productionReport.add') }}
        </text>
        <text class="label">{{ t('orderDetail.productionReport.workDate') }}</text>
        <picker mode="date" :value="form.work_date" @change="onDate">
          <view class="picker">{{ form.work_date || t('orderDetail.productionReport.workDateRequired') }}</view>
        </picker>
        <text class="label">{{ t('orderDetail.productionReport.completedQty') }}</text>
        <input class="input" type="number" v-model="form.completed_qty" />
        <text class="label">{{ t('orderDetail.productionReport.defectQty') }}</text>
        <input class="input" type="number" v-model="form.defect_qty" />
        <text class="label">{{ t('orderDetail.productionReport.defectRate') }} {{ formatRate(previewRate) }}</text>
        <text class="label">{{ t('orderDetail.productionReport.remark') }}</text>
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
  orderProductionReportCreateApi,
  orderProductionReportDeleteApi,
  orderProductionReportListApi,
  orderProductionReportUpdateApi,
  productionDefectReportTemplateApi,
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
const downloading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const form = reactive({
  work_date: '',
  completed_qty: '0',
  defect_qty: '0',
  remark: '',
})

const previewRate = computed(() => {
  const completed = Number(form.completed_qty) || 0
  const defect = Number(form.defect_qty) || 0
  if (completed <= 0) return null
  return defect / completed
})

function failMessage(err) {
  const code = err && err.code
  if (code && te(`errors.${code}`)) return t(`errors.${code}`)
  return (err && err.message) || t('common.loadFailed')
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
    const res = await orderProductionReportListApi(props.orderId)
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
  form.completed_qty = '0'
  form.defect_qty = '0'
  form.remark = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.work_date = row.work_date
  form.completed_qty = String(row.completed_qty ?? 0)
  form.defect_qty = String(row.defect_qty ?? 0)
  form.remark = row.remark || ''
  dialogVisible.value = true
}

function validateForm() {
  if (!form.work_date) return t('orderDetail.productionReport.workDateRequired')
  const completed = Number(form.completed_qty)
  const defect = Number(form.defect_qty)
  if (!Number.isFinite(completed) || !Number.isFinite(defect)) return t('orderDetail.productionReport.qtyRequired')
  if (defect > completed) return t('orderDetail.productionReport.defectTooLarge')
  if (completed === 0 && defect > 0) return t('orderDetail.productionReport.defectNeedCompleted')
  return ''
}

async function save() {
  const message = validateForm()
  if (message) {
    uni.showToast({ title: message, icon: 'none' })
    return
  }
  saving.value = true
  const payload = {
    work_date: form.work_date,
    completed_qty: Number(form.completed_qty) || 0,
    defect_qty: Number(form.defect_qty) || 0,
    remark: form.remark || '',
  }
  try {
    if (editingId.value) {
      await orderProductionReportUpdateApi(props.orderId, editingId.value, payload)
      uni.showToast({ title: t('orderDetail.productionReport.updateSuccess'), icon: 'none' })
    } else {
      await orderProductionReportCreateApi(props.orderId, payload)
      uni.showToast({ title: t('orderDetail.productionReport.createSuccess'), icon: 'none' })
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
    content: t('orderDetail.productionReport.deleteConfirm'),
    success: async (res) => {
      if (!res.confirm) return
      try {
        await orderProductionReportDeleteApi(props.orderId, row.id)
        uni.showToast({ title: t('orderDetail.productionReport.deleteSuccess'), icon: 'none' })
        await load()
      } catch (err) {
        uni.showToast({ title: failMessage(err), icon: 'none' })
      }
    },
  })
}

async function downloadTemplate() {
  downloading.value = true
  try {
    const filePath = await productionDefectReportTemplateApi()
    uni.openDocument({
      filePath,
      fileType: 'docx',
      showMenu: true,
      success() {
        uni.showToast({ title: t('orderDetail.productionReport.downloadOpened'), icon: 'none' })
      },
      fail() {
        uni.showToast({ title: t('common.downloadFailed'), icon: 'none' })
      },
    })
  } catch (err) {
    uni.showToast({ title: failMessage(err), icon: 'none' })
  } finally {
    downloading.value = false
  }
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
.actions { display: flex; flex-wrap: wrap; gap: 8rpx; justify-content: flex-end; }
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
