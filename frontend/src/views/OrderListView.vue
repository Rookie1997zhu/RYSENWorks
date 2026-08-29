<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ t('order.list') }}</h2>
      <el-button v-if="auth.canManageOrders" type="primary" @click="openCreate">{{ t('order.create') }}</el-button>
    </div>

    <div ref="splitRef" class="split" :class="{ open: !!selectedOrderId, resizing: isResizing }" :style="splitStyle">
      <div class="list-pane panel" :style="listPaneStyle">
        <div class="tabs-row">
          <el-tabs v-model="listTab" class="order-tabs">
            <el-tab-pane :label="t('order.tabActive')" name="active" />
            <el-tab-pane :label="t('order.tabDone')" name="done" />
          </el-tabs>
          <SearchCapsule
            v-model="listSearch"
            :placeholder="t('common.search')"
            :button-label="t('common.search')"
            @search="listSearchQuery = $event"
          />
        </div>
        <div class="table-scroll">
          <el-table
            :data="filteredOrders"
            v-loading="loading"
            highlight-current-row
            :row-class-name="rowClassName"
            @row-click="selectOrder"
            @sort-change="onSortChange"
            style="cursor: pointer"
          >
            <el-table-column
              prop="order_no"
              sortable="custom"
              :label="t('order.orderNo')"
              min-width="160"
            >
              <template #default="{ row }">
                <span class="order-no-cell">
                  <span v-if="(row.unread_count || 0) > 0" class="unread-badge">
                    {{ row.unread_count > 99 ? '99+' : row.unread_count }}
                  </span>
                  {{ row.order_no }}
                </span>
              </template>
            </el-table-column>
            <el-table-column prop="name" sortable="custom" :label="t('order.name')" min-width="140">
              <template #default="{ row }">{{ row.name || row.order_no }}</template>
            </el-table-column>
            <el-table-column
              prop="delivery_date"
              sortable="custom"
              :label="t('order.deliveryDate')"
              width="120"
            />
            <el-table-column prop="customer" sortable="custom" :label="t('order.customer')" min-width="120">
              <template #default="{ row }">{{ row.customer_detail?.name }}</template>
            </el-table-column>
            <el-table-column prop="current_stage" sortable="custom" :label="t('order.stage')" width="100">
              <template #default="{ row }">{{ t(`order.stages.${row.current_stage}`) }}</template>
            </el-table-column>
            <el-table-column v-if="auth.isAdmin" :label="t('common.actions')" width="160" fixed="right">
              <template #default="{ row }">
                <el-button size="small" @click.stop="openEdit(row)">{{ t('order.edit') }}</el-button>
                <el-button size="small" type="danger" @click.stop="removeOrder(row)">{{ t('order.delete') }}</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </div>

      <div
        v-if="selectedOrderId"
        class="split-resizer"
        @mousedown.prevent="onResizeStart"
      />

      <div v-if="selectedOrderId" class="detail-pane">
        <OrderDetailPanel
          ref="detailPanelRef"
          :order-id="selectedOrderId"
          :initial-stage="selectedStage"
          :focus-stage="route.query.focusStage === '1'"
          @close="closeDetail"
          @changed="onDetailChanged"
          @loaded="onDetailLoaded"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="dialogTitle" class="responsive-dialog" width="480px">
      <el-form class="responsive-form" label-width="100px">
        <el-form-item :label="t('order.customer')">
          <template v-if="editingId">
            <el-input :model-value="customerLabel" disabled />
          </template>
          <el-select
            v-else
            v-model="form.customer"
            filterable
            style="width: 100%"
            :placeholder="t('order.customerPlaceholder')"
          >
            <el-option v-for="c in customers" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
          <p v-if="!editingId && !customers.length" class="muted start-hint">{{ t('order.customerEmptyHint') }}</p>
        </el-form-item>
        <el-form-item v-if="editingId" :label="t('order.orderNo')">
          <el-input
            v-model="form.order_no"
            maxlength="32"
            show-word-limit
          />
        </el-form-item>
        <el-form-item v-else :label="t('order.orderNo')">
          <el-input
            v-model="form.order_no"
            maxlength="32"
            show-word-limit
            :placeholder="t('order.orderNoPlaceholder')"
            :disabled="!form.customer"
          />
          <p v-if="form.customer" class="muted start-hint">{{ t('order.orderNoManualHint') }}</p>
        </el-form-item>
        <el-form-item :label="t('order.name')">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item :label="t('order.deliveryDate')">
          <el-date-picker v-model="form.delivery_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          <p v-if="!editingId" class="muted start-hint">{{ t('order.startDateAutoHint') }}</p>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">{{ t('common.confirm') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  customerListApi,
  notificationReadOrderApi,
  orderCreateApi,
  orderDeleteApi,
  orderListApi,
  orderUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import OrderDetailPanel from '@/components/OrderDetailPanel.vue'
import SearchCapsule from '@/components/SearchCapsule.vue'

const SPLIT_RATIO_KEY = 'erp.orderSplitRatio'
const SPLIT_MIN = 0.28
const SPLIT_MAX = 0.7
const SPLIT_DEFAULT = 0.4
const STAGE_SORT_ORDER = ['order', 'purchase', 'warehouse', 'production', 'shipping', 'done']
const STAGE_SORT_INDEX = Object.fromEntries(STAGE_SORT_ORDER.map((stage, index) => [stage, index]))

const { t, locale } = useI18n()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const orders = ref([])
const customers = ref([])
const listTab = ref('active')
const listSearch = ref('')
const listSearchQuery = ref('')
const sortProp = ref('')
const sortOrder = ref('')
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editingId = ref(null)
const editingCustomerName = ref('')
const selectedOrderId = ref(null)
const selectedStage = ref('')
const splitRef = ref(null)
const splitHeight = ref(null)
const isResizing = ref(false)
const splitRatio = ref(loadSplitRatio())
const detailPanelRef = ref(null)
const form = reactive({
  customer: null,
  order_no: '',
  name: '',
  delivery_date: '',
})

const dialogTitle = computed(() => (editingId.value ? t('order.edit') : t('order.create')))

const customerLabel = computed(() => {
  if (editingCustomerName.value) return editingCustomerName.value
  const found = customers.value.find((c) => c.id === form.customer)
  return found?.name || ''
})

function compareStrings(a, b) {
  const sa = (a ?? '').trim()
  const sb = (b ?? '').trim()
  if (!sa && !sb) return 0
  if (!sa) return 1
  if (!sb) return -1
  return sa.localeCompare(sb, locale.value === 'ko-KR' ? 'ko-KR' : 'zh-CN')
}

function compareOrderName(rowA, rowB) {
  return compareStrings(rowA.name || rowA.order_no, rowB.name || rowB.order_no)
}

function compareCustomer(rowA, rowB) {
  return compareStrings(rowA.customer_detail?.name, rowB.customer_detail?.name)
}

function compareStage(rowA, rowB) {
  const indexA = STAGE_SORT_INDEX[rowA.current_stage] ?? STAGE_SORT_ORDER.length
  const indexB = STAGE_SORT_INDEX[rowB.current_stage] ?? STAGE_SORT_ORDER.length
  return indexA - indexB
}

function sortOrders(rows) {
  if (!sortProp.value || !sortOrder.value) return rows
  const dir = sortOrder.value === 'ascending' ? 1 : -1
  return [...rows].sort((rowA, rowB) => {
    let cmp = 0
    switch (sortProp.value) {
      case 'order_no':
        cmp = compareStrings(rowA.order_no, rowB.order_no)
        break
      case 'name':
        cmp = compareOrderName(rowA, rowB)
        break
      case 'delivery_date':
        cmp = compareStrings(rowA.delivery_date, rowB.delivery_date)
        break
      case 'customer':
        cmp = compareCustomer(rowA, rowB)
        break
      case 'current_stage':
        cmp = compareStage(rowA, rowB)
        break
      default:
        return 0
    }
    return cmp * dir
  })
}

function onSortChange({ prop, order }) {
  sortProp.value = prop || ''
  sortOrder.value = order || ''
}

const filteredOrders = computed(() => {
  let rows = orders.value
  if (listTab.value === 'done') {
    rows = rows.filter((o) => o.current_stage === 'done')
  } else {
    rows = rows.filter((o) => o.current_stage !== 'done')
  }
  const q = listSearchQuery.value.trim().toLowerCase()
  if (q) {
    rows = rows.filter((o) => {
      const orderNo = (o.order_no || '').toLowerCase()
      const name = (o.name || '').toLowerCase()
      const customer = (o.customer_detail?.name || '').toLowerCase()
      const stage = t(`order.stages.${o.current_stage}`).toLowerCase()
      return orderNo.includes(q) || name.includes(q) || customer.includes(q) || stage.includes(q)
    })
  }
  return sortOrders(rows)
})

const listPaneStyle = computed(() => {
  if (!selectedOrderId.value) return undefined
  const pct = `${(splitRatio.value * 100).toFixed(2)}%`
  return {
    flex: `0 0 ${pct}`,
    maxWidth: pct,
    width: pct,
  }
})

const splitStyle = computed(() => {
  if (!selectedOrderId.value || !splitHeight.value) return undefined
  return { height: `${splitHeight.value}px` }
})

function updateSplitHeight() {
  if (!splitRef.value || !selectedOrderId.value || window.innerWidth <= 1024) {
    splitHeight.value = null
    return
  }
  const top = splitRef.value.getBoundingClientRect().top
  splitHeight.value = Math.max(320, window.innerHeight - top - 16)
}

function loadSplitRatio() {
  const raw = Number(localStorage.getItem(SPLIT_RATIO_KEY))
  if (Number.isFinite(raw) && raw >= SPLIT_MIN && raw <= SPLIT_MAX) return raw
  return SPLIT_DEFAULT
}

function clampRatio(v) {
  return Math.min(SPLIT_MAX, Math.max(SPLIT_MIN, v))
}

function onResizeStart() {
  if (window.innerWidth <= 1024) return
  isResizing.value = true
  window.addEventListener('mousemove', onResizeMove)
  window.addEventListener('mouseup', onResizeEnd)
}

function onResizeMove(event) {
  if (!isResizing.value || !splitRef.value) return
  const rect = splitRef.value.getBoundingClientRect()
  if (rect.width <= 0) return
  splitRatio.value = clampRatio((event.clientX - rect.left) / rect.width)
}

function onResizeEnd() {
  if (!isResizing.value) return
  isResizing.value = false
  window.removeEventListener('mousemove', onResizeMove)
  window.removeEventListener('mouseup', onResizeEnd)
  localStorage.setItem(SPLIT_RATIO_KEY, String(splitRatio.value))
}

onBeforeUnmount(() => {
  window.removeEventListener('mousemove', onResizeMove)
  window.removeEventListener('mouseup', onResizeEnd)
  window.removeEventListener('resize', updateSplitHeight)
})

watch(selectedOrderId, async () => {
  await nextTick()
  updateSplitHeight()
})

async function load() {
  loading.value = true
  try {
    const res = await orderListApi({ page_size: 100 })
    orders.value = res.data.items || res.data
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    loading.value = false
  }
}

async function ensureCustomersLoaded() {
  if (auth.isCustomer || customers.value.length) return
  const res = await customerListApi({ page_size: 100 })
  customers.value = res.data.items || res.data
}

function resetForm() {
  form.customer = null
  form.order_no = ''
  form.name = ''
  form.delivery_date = ''
}

async function openCreate() {
  editingId.value = null
  editingCustomerName.value = ''
  resetForm()
  try {
    await ensureCustomersLoaded()
  } catch (e) {
    ElMessage.error(e?.message || 'error')
    return
  }
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  editingCustomerName.value = row.customer_detail?.name || ''
  form.customer = row.customer
  form.order_no = row.order_no
  form.name = row.name || ''
  form.delivery_date = row.delivery_date
  dialogVisible.value = true
}

function rowClassName({ row }) {
  return row.id === selectedOrderId.value ? 'is-selected-row' : ''
}

async function selectOrder(row) {
  selectedOrderId.value = row.id
  selectedStage.value = 'order'
  await router.replace({
    name: 'orders',
    query: { order: String(row.id), stage: 'order' },
  })
  try {
    await notificationReadOrderApi(row.id)
    const target = orders.value.find((o) => o.id === row.id)
    if (target) {
      target.has_unread = false
      target.unread_count = 0
    }
  } catch {
    /* ignore */
  }
}

function closeDetail() {
  selectedOrderId.value = null
  selectedStage.value = ''
  router.replace({ name: 'orders', query: {} })
}

async function onDetailChanged(payload) {
  if (payload?.order) {
    const idx = orders.value.findIndex((o) => o.id === payload.order.id)
    if (idx >= 0) {
      orders.value[idx] = { ...orders.value[idx], ...payload.order }
    }
  }
  if (payload?.refreshList) {
    await load()
  }
}

function onDetailLoaded() {
  if (!selectedOrderId.value) return
  const pinning = route.query.focusStage === '1'
  if (pinning && selectedStage.value) {
    return
  }
  selectedStage.value = 'order'
  const query = { order: String(selectedOrderId.value), stage: 'order' }
  router.replace({ name: 'orders', query })
}

async function submitForm() {
  const isEdit = Boolean(editingId.value)
  if (isEdit) {
    if (!form.order_no.trim() || !form.name.trim() || !form.delivery_date) {
      ElMessage.warning(t('order.fillRequired'))
      return
    }
  } else if (!form.customer || !form.order_no.trim() || !form.name.trim() || !form.delivery_date) {
    ElMessage.warning(t('order.fillRequired'))
    return
  }

  const orderNo = form.order_no.trim()

  const payload = isEdit
    ? {
        order_no: orderNo,
        name: form.name.trim(),
        delivery_date: form.delivery_date,
      }
    : {
        customer: form.customer,
        order_no: orderNo,
        name: form.name.trim(),
        delivery_date: form.delivery_date,
      }
  saving.value = true
  try {
    if (editingId.value) {
      const editedId = editingId.value
      await orderUpdateApi(editedId, payload)
      dialogVisible.value = false
      await load()
      if (editedId === selectedOrderId.value) {
        await detailPanelRef.value?.reload()
      }
    } else {
      const res = await orderCreateApi(payload)
      dialogVisible.value = false
      await load()
      await selectOrder(res.data)
    }
  } catch (e) {
    const msg = e?.errors?.order_no?.[0] || e?.errors?.customer?.[0] || e?.message || 'error'
    ElMessage.error(msg)
  } finally {
    saving.value = false
  }
}

async function removeOrder(row) {
  try {
    await ElMessageBox.confirm(row.order_no, t('order.delete'))
    await orderDeleteApi(row.id)
    if (selectedOrderId.value === row.id) closeDetail()
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(e?.message || 'error')
  }
}

function applyQuerySelection() {
  const id = Number(route.query.order)
  if (id) {
    selectedOrderId.value = id
    selectedStage.value = typeof route.query.stage === 'string' ? route.query.stage : ''
  }
}

watch(
  () => route.query.order,
  () => {
    applyQuerySelection()
  },
)

onMounted(async () => {
  window.addEventListener('resize', updateSplitHeight)
  await load()
  applyQuerySelection()
  await nextTick()
  updateSplitHeight()
  if (selectedOrderId.value) {
    try {
      await notificationReadOrderApi(selectedOrderId.value)
      const target = orders.value.find((o) => o.id === selectedOrderId.value)
      if (target) {
      target.has_unread = false
      target.unread_count = 0
    }
    } catch {
      /* ignore */
    }
  }
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}
.split {
  display: flex;
  gap: 0;
  align-items: flex-start;
}
.split.open {
  align-items: stretch;
  overflow: hidden;
}
.split.resizing {
  user-select: none;
  cursor: col-resize;
}
.list-pane {
  flex: 1;
  min-width: 0;
  overflow: auto;
}
.split.open .list-pane {
  flex: 0 0 40%;
  max-width: 40%;
  min-height: 0;
  height: 100%;
  overflow-y: auto;
}
.split-resizer {
  flex: 0 0 6px;
  width: 6px;
  align-self: stretch;
  min-height: 120px;
  margin: 0 6px;
  cursor: col-resize;
  border-radius: 4px;
  background: transparent;
  position: relative;
  user-select: none;
}
.split-resizer::after {
  content: '';
  position: absolute;
  top: 12px;
  bottom: 12px;
  left: 2px;
  width: 2px;
  border-radius: 1px;
  background: var(--erp-border);
}
.split-resizer:hover::after,
.split.resizing .split-resizer::after {
  background: var(--erp-accent);
}
.detail-pane {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
}
.split.open .detail-pane {
  height: 100%;
}
.order-no-cell {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.red-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ef4444;
  flex-shrink: 0;
}
.unread-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: #dc2626;
  color: #fff;
  font-size: 11px;
  line-height: 1;
  flex-shrink: 0;
}
.order-tabs {
  flex: 1;
  min-width: 0;
}
.tabs-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}
.tabs-row .search-capsule {
  flex-shrink: 0;
}
.start-hint {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.4;
}
.order-tabs {
  margin-bottom: 8px;
}
.order-tabs :deep(.el-tabs__header) {
  margin-bottom: 0;
}

@media (max-width: 1024px) {
  .split {
    flex-direction: column;
    gap: 16px;
    height: auto !important;
  }
  .split.open .list-pane {
    flex: none !important;
    max-width: none !important;
    width: 100% !important;
  }
  .split-resizer {
    display: none;
  }
  .detail-pane {
    width: 100%;
    max-height: none;
  }
}

@media (max-width: 768px) {
  .split.open .list-pane {
    display: none;
  }
  .detail-pane {
    max-height: none;
  }
}

@media print {
  .split,
  .split.open {
    height: auto !important;
    overflow: visible !important;
  }
  .split.open .list-pane,
  .detail-pane {
    height: auto !important;
    overflow: visible !important;
    max-height: none !important;
    flex: none !important;
    max-width: none !important;
    width: auto !important;
  }
  .split-resizer {
    display: none;
  }
}
</style>
