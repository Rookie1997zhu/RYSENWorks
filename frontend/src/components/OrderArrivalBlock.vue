<template>
  <section class="arrival-block" v-loading="loading">
    <div class="arrival-header">
      <h3 class="arrival-title">{{ t('arrival.blockTitle') }}</h3>
      <div class="arrival-actions">
        <el-button
          v-if="lines.length"
          link
          type="primary"
          :loading="translating"
          @click="toggleTranslation"
        >
          {{ translating ? t('order.translating') : t('order.translate') }}
        </el-button>
        <router-link class="arrival-link" :to="arrivalsLink">{{ t('arrival.viewInArrivals') }}</router-link>
      </div>
    </div>
    <EmptyState v-if="!loading && !status" size="inline" :text="t('arrival.noneForOrder')" />
    <template v-else-if="status">
      <div class="progress-line">
        <el-progress :percentage="progressPercent" :stroke-width="8" :show-text="false" />
        <span>{{ t('arrival.progress', { complete: status.complete, total: status.total }) }}</span>
        <span class="muted">{{ t('arrival.partialCount', { count: status.partial }) }}</span>
        <span class="muted">{{ t('arrival.pendingCount', { count: status.pending }) }}</span>
      </div>
      <el-table :data="lines" :row-class-name="rowClass" size="small">
        <el-table-column :label="t('arrival.partName')" min-width="120">
          <template #default="{ row }">
            <div>{{ row.part_name || '—' }}</div>
            <div v-if="translatedText(row, 'part_name')" class="translated">
              {{ t('order.translationLabel') }}：{{ translatedText(row, 'part_name') }}
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('arrival.specification')" min-width="140">
          <template #default="{ row }">
            <div>{{ row.specification || '—' }}</div>
            <div v-if="translatedText(row, 'specification')" class="translated">
              {{ t('order.translationLabel') }}：{{ translatedText(row, 'specification') }}
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('arrival.orderQty')" width="100">
          <template #default="{ row }"><ArrivalValueCell :row="row" field="order_qty" /></template>
        </el-table-column>
        <el-table-column :label="t('arrival.deliveredQty')" width="200">
          <template #default="{ row }">
            <div class="delivered-cell">
              <ArrivalValueCell :row="row" field="delivered_qty" />
              <template v-if="canAdjust">
                <el-button
                  link
                  type="primary"
                  size="small"
                  :disabled="isDeliveredSaving(row.id)"
                  @click="adjustDeliveredQty(row, 'increase')"
                >
                  {{ t('arrival.qtyIncrease') }}
                </el-button>
                <el-button
                  link
                  type="primary"
                  size="small"
                  :disabled="isDeliveredSaving(row.id)"
                  @click="adjustDeliveredQty(row, 'decrease')"
                >
                  {{ t('arrival.qtyDecrease') }}
                </el-button>
              </template>
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('arrival.planDate')" width="130">
          <template #default="{ row }"><ArrivalValueCell :row="row" field="plan_date" /></template>
        </el-table-column>
        <el-table-column :label="t('arrival.supplier')" min-width="120">
          <template #default="{ row }">
            <div>{{ row.supplier || '—' }}</div>
            <div v-if="translatedText(row, 'supplier')" class="translated">
              {{ t('order.translationLabel') }}：{{ translatedText(row, 'supplier') }}
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('arrival.status')" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
      </el-table>
      <p v-if="linesTotal > lines.length" class="muted cap">{{ t('arrival.linesCapped') }}</p>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  arrivalListApi,
  arrivalOrderStatusApi,
  arrivalRowAdjustDeliveredApi,
  arrivalTranslationApi,
} from '@/api'
import ArrivalValueCell from '@/components/ArrivalValueCell.vue'
import EmptyState from '@/components/EmptyState.vue'
import { refreshArrivalUnread } from '@/composables/useArrivalUnread'
import { useAuthStore } from '@/stores/auth'

const props = defineProps({
  orderNo: { type: String, default: '' },
})

const TEXT_FIELDS = ['part_name', 'specification', 'supplier']

const { t, locale } = useI18n()
const auth = useAuthStore()
const canAdjust = computed(() => auth.can('arrival.adjust'))
const loading = ref(false)
const translating = ref(false)
const showTranslation = ref(false)
const translations = ref({})
const emit = defineEmits(['status'])
const status = ref(null)
watch(status, (value) => emit('status', value))
const lines = ref([])
const linesTotal = ref(0)
const deliveredSavingIds = ref(new Set())

const arrivalsLink = computed(() => ({
  name: 'arrivals',
  query: { view: 'orders', search: props.orderNo || '' },
}))

const progressPercent = computed(() => {
  if (!status.value?.total) return 0
  return Math.round((status.value.complete / status.value.total) * 100)
})

function statusLabel(value) {
  if (value === 'complete') return t('arrival.statusComplete')
  if (value === 'partial') return t('arrival.statusPartial')
  return t('arrival.statusPending')
}

function statusType(value) {
  if (value === 'complete') return 'success'
  if (value === 'partial') return 'warning'
  return 'info'
}

function rowClass({ row }) {
  return row.is_changed ? 'arrival-changed' : ''
}

function fieldKey(row, field) {
  return `${row.id}:${field}`
}

function translatedText(row, field) {
  if (!showTranslation.value) return ''
  return translations.value[fieldKey(row, field)] || ''
}

function translationFields() {
  const fields = {}
  for (const row of lines.value) {
    for (const field of TEXT_FIELDS) {
      const text = String(row[field] || '').trim()
      if (text) fields[fieldKey(row, field)] = text
    }
  }
  return fields
}

async function toggleTranslation() {
  if (showTranslation.value) {
    showTranslation.value = false
    return
  }
  const fields = translationFields()
  if (!Object.keys(fields).length) return
  if (Object.keys(translations.value).length) {
    showTranslation.value = true
    return
  }
  translating.value = true
  try {
    const res = await arrivalTranslationApi(locale.value, fields)
    translations.value = res.data?.fields || {}
    showTranslation.value = true
  } catch (e) {
    if (e?.code === 'GEMINI_NOT_CONFIGURED') {
      ElMessage.error(t('order.translationNotConfigured'))
    } else {
      ElMessage.error(t('order.translationFailed'))
    }
  } finally {
    translating.value = false
  }
}

async function refreshStatus(orderNo) {
  try {
    const statusRes = await arrivalOrderStatusApi(orderNo)
    status.value = statusRes.data?.items?.[orderNo] || null
  } catch {
    /* keep previous status on soft refresh failure */
  }
}

function isDeliveredSaving(id) {
  return deliveredSavingIds.value.has(id)
}

function parsePositiveInt(raw) {
  const text = String(raw ?? '').trim()
  if (!/^[1-9]\d*$/.test(text)) return null
  const value = Number(text)
  return Number.isSafeInteger(value) ? value : null
}

async function adjustDeliveredQty(row, mode) {
  if (!canAdjust.value || !row?.id || deliveredSavingIds.value.has(row.id)) return
  const title = mode === 'decrease' ? t('arrival.qtyDecrease') : t('arrival.qtyIncrease')
  let amount
  try {
    const { value } = await ElMessageBox.prompt(t('arrival.qtyAdjustPrompt'), title, {
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
      inputPattern: /^[1-9]\d*$/,
      inputErrorMessage: t('arrival.qtyAdjustInvalid'),
    })
    amount = parsePositiveInt(value)
  } catch {
    return
  }
  if (amount == null) {
    ElMessage.error(t('arrival.qtyAdjustInvalid'))
    return
  }
  const delta = mode === 'decrease' ? -amount : amount
  const nextSaving = new Set(deliveredSavingIds.value)
  nextSaving.add(row.id)
  deliveredSavingIds.value = nextSaving
  try {
    const res = await arrivalRowAdjustDeliveredApi(row.id, delta)
    const data = res.data || {}
    Object.assign(row, {
      delivered_qty: data.delivered_qty,
      status: data.status,
      delay_qty: data.delay_qty,
      is_changed: data.is_changed,
      change_kind: data.change_kind,
      previous_values: data.previous_values || {},
    })
    await refreshStatus((props.orderNo || '').trim())
    await refreshArrivalUnread()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    const done = new Set(deliveredSavingIds.value)
    done.delete(row.id)
    deliveredSavingIds.value = done
  }
}

async function load() {
  const orderNo = (props.orderNo || '').trim()
  status.value = null
  lines.value = []
  linesTotal.value = 0
  translations.value = {}
  showTranslation.value = false
  if (!orderNo) return
  loading.value = true
  try {
    const [statusRes, listRes] = await Promise.all([
      arrivalOrderStatusApi(orderNo),
      arrivalListApi({ order_no: orderNo, page_size: 100 }),
    ])
    status.value = statusRes.data?.items?.[orderNo] || null
    lines.value = listRes.data?.items || []
    linesTotal.value = listRes.data?.pagination?.count || lines.value.length
  } catch {
    status.value = null
    lines.value = []
  } finally {
    loading.value = false
  }
}

watch(() => props.orderNo, load, { immediate: true })
watch(locale, () => {
  translations.value = {}
  showTranslation.value = false
})
</script>

<style scoped>
.arrival-block {
  padding: 16px 18px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  background: var(--erp-panel);
  box-shadow: var(--erp-shadow-panel);
}
.arrival-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.arrival-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.translated {
  margin-top: 2px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.4;
}
.arrival-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}
.arrival-link {
  font-size: 13px;
  color: var(--el-color-primary);
  text-decoration: none;
}
.progress-line {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  font-size: 13px;
}
.progress-line :deep(.el-progress) {
  width: 120px;
}
.cap {
  margin: 8px 0 0;
  font-size: 12px;
}
:deep(.arrival-changed) {
  background: var(--erp-accent-soft);
}
.delivered-cell {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}
</style>
