<template>
  <section class="arrival-block" v-loading="loading">
    <div class="arrival-header">
      <h3 class="arrival-title">{{ t('arrival.blockTitle') }}</h3>
      <router-link class="arrival-link" :to="arrivalsLink">{{ t('arrival.viewInArrivals') }}</router-link>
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
        <el-table-column prop="part_name" :label="t('arrival.partName')" min-width="120" />
        <el-table-column prop="specification" :label="t('arrival.specification')" min-width="140" show-overflow-tooltip />
        <el-table-column :label="t('arrival.orderQty')" width="100">
          <template #default="{ row }"><ArrivalValueCell :row="row" field="order_qty" /></template>
        </el-table-column>
        <el-table-column :label="t('arrival.deliveredQty')" width="110">
          <template #default="{ row }"><ArrivalValueCell :row="row" field="delivered_qty" /></template>
        </el-table-column>
        <el-table-column :label="t('arrival.planDate')" width="130">
          <template #default="{ row }"><ArrivalValueCell :row="row" field="plan_date" /></template>
        </el-table-column>
        <el-table-column prop="supplier" :label="t('arrival.supplier')" min-width="120" show-overflow-tooltip />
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
import { arrivalListApi, arrivalOrderStatusApi } from '@/api'
import ArrivalValueCell from '@/components/ArrivalValueCell.vue'
import EmptyState from '@/components/EmptyState.vue'

const props = defineProps({
  orderNo: { type: String, default: '' },
})

const { t } = useI18n()
const loading = ref(false)
const status = ref(null)
const lines = ref([])
const linesTotal = ref(0)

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

async function load() {
  const orderNo = (props.orderNo || '').trim()
  status.value = null
  lines.value = []
  linesTotal.value = 0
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
</script>

<style scoped>
.arrival-block {
  margin-bottom: 16px;
  padding: 12px 14px;
  border: 1px solid var(--erp-border);
  border-radius: 10px;
  background: #fafbfc;
}
.arrival-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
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
</style>
