<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ auth.isCustomer ? t('nav.myOrders') : t('order.list') }}</h2>
      <div class="header-tools">
        <el-select
          v-model="listSortField"
          clearable
          class="sort-select"
          :placeholder="t('order.sortBy')"
          @change="onToolbarSortChange"
        >
          <el-option :label="t('order.sortOrderNo')" value="order_no" />
          <el-option v-if="!auth.isCustomer" :label="t('order.sortCustomer')" value="customer" />
          <el-option :label="t('order.sortDeliveryDate')" value="delivery_date" />
        </el-select>
        <SearchCapsule
          v-model="listSearch"
          :placeholder="t('common.search')"
          :button-label="t('common.search')"
          @search="onOrderSearch"
        />
        <el-button v-if="auth.canManageOrders" type="primary" @click="openCreate">{{ t('order.create') }}</el-button>
      </div>
    </div>

    <div
      v-if="showAttentionBanner"
      class="attention-banner"
      role="button"
      tabindex="0"
      @click="goDashboard"
      @keydown.enter.prevent="goDashboard"
    >
      <span class="attention-banner-text">
        {{
          t('dashboard.bannerText', {
            overdue: attentionSummary.delivery_overdue || 0,
            today: attentionSummary.delivery_today || 0,
          })
        }}
      </span>
      <span class="attention-banner-cta">{{ t('dashboard.bannerCta') }}</span>
      <button type="button" class="attention-banner-close" @click.stop="dismissAttentionBanner">
        {{ t('dashboard.bannerDismiss') }}
      </button>
    </div>

    <div ref="splitRef" class="split" :class="{ open: !!selectedOrderId, resizing: isResizing }" :style="splitStyle">
      <div class="list-pane panel" :style="listPaneStyle">
        <div class="tabs-row">
          <el-tabs v-model="listTab" class="order-tabs">
            <el-tab-pane :label="t('order.tabActive')" name="active" />
            <el-tab-pane :label="t('order.tabDone')" name="done" />
          </el-tabs>
          <div class="tabs-tools">
            <el-button-group class="view-toggle">
              <el-tooltip :content="t('order.viewList')" placement="top">
                <el-button
                  :type="listViewMode === 'table' ? 'primary' : 'default'"
                  @click="setListViewMode('table')"
                >
                  <el-icon><List /></el-icon>
                </el-button>
              </el-tooltip>
              <el-tooltip :content="t('order.viewCover')" placement="top">
                <el-button
                  :type="listViewMode === 'cover' ? 'primary' : 'default'"
                  @click="setListViewMode('cover')"
                >
                  <el-icon><Grid /></el-icon>
                </el-button>
              </el-tooltip>
            </el-button-group>
          </div>
        </div>
        <div class="table-scroll" v-loading="loading">
          <el-table
            v-if="listViewMode === 'table'"
            ref="orderTableRef"
            :data="filteredOrders"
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
                  <span v-if="row.has_unread_mention || row.has_unread_reply" class="unread-hints">
                    <span v-if="row.has_unread_mention">{{ t('order.unreadMentionHint') }}</span>
                    <span v-if="row.has_unread_mention && row.has_unread_reply"> · </span>
                    <span v-if="row.has_unread_reply">{{ t('order.unreadReplyHint') }}</span>
                  </span>
                  {{ row.order_no }}
                </span>
              </template>
            </el-table-column>
            <el-table-column
              prop="requirement"
              sortable="custom"
              :label="t('order.condition')"
              min-width="120"
              show-overflow-tooltip
            >
              <template #default="{ row }">{{ row.requirement || '—' }}</template>
            </el-table-column>
            <el-table-column
              v-if="!auth.isCustomer"
              prop="customer"
              sortable="custom"
              :label="t('order.orderingCustomer')"
              min-width="120"
            >
              <template #default="{ row }">{{ row.customer_detail?.name || '—' }}</template>
            </el-table-column>
            <el-table-column prop="end_customer" sortable="custom" :label="t('order.endCustomer')" min-width="120">
              <template #default="{ row }">{{ row.end_customer_detail?.name || '—' }}</template>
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

          <div v-else class="cover-grid">
            <article
              v-for="row in filteredOrders"
              :key="row.id"
              class="cover-card"
              :class="{ selected: row.id === selectedOrderId }"
              @click="selectOrder(row)"
            >
              <div class="cover-media">
                <el-image
                  v-if="row.cover_image_url"
                  :src="row.cover_image_url"
                  fit="cover"
                  class="cover-img"
                  lazy
                />
                <div v-else class="cover-placeholder">{{ t('order.noCover') }}</div>
                <span v-if="(row.unread_count || 0) > 0" class="cover-unread">
                  {{ row.unread_count > 99 ? '99+' : row.unread_count }}
                </span>
              </div>
              <div class="cover-body">
                <p
                  v-if="row.has_unread_mention || row.has_unread_reply"
                  class="cover-unread-hints"
                >
                  <span v-if="row.has_unread_mention">{{ t('order.unreadMentionHint') }}</span>
                  <span v-if="row.has_unread_mention && row.has_unread_reply"> · </span>
                  <span v-if="row.has_unread_reply">{{ t('order.unreadReplyHint') }}</span>
                </p>
                <p class="cover-title" :title="`${row.order_no} ${row.name || ''}`">
                  <strong>{{ row.order_no }}</strong>
                  <span v-if="row.name"> · {{ row.name }}</span>
                </p>
                <p class="cover-meta muted">
                  <template v-if="!auth.isCustomer">
                    <span>{{ row.customer_detail?.name || '—' }}</span>
                    <span v-if="row.end_customer_detail?.name">·</span>
                  </template>
                  <span v-if="row.end_customer_detail?.name">{{ row.end_customer_detail.name }}</span>
                  <span v-if="row.end_customer_detail?.name">·</span>
                  <span>{{ row.delivery_date || '—' }}</span>
                  <span>·</span>
                  <span>{{ t(`order.stages.${row.current_stage}`) }}</span>
                </p>
                <div v-if="auth.isAdmin" class="cover-actions">
                  <el-button size="small" @click.stop="openEdit(row)">{{ t('order.edit') }}</el-button>
                  <el-button size="small" type="danger" @click.stop="removeOrder(row)">{{ t('order.delete') }}</el-button>
                </div>
              </div>
            </article>
          </div>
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

    <el-dialog v-model="dialogVisible" :title="dialogTitle" class="responsive-dialog" width="520px">
      <el-form class="responsive-form" label-width="100px">
        <el-form-item :label="t('order.orderingCustomer')">
          <template v-if="editingId">
            <el-input :model-value="customerLabel" disabled />
          </template>
          <el-select
            v-else
            v-model="form.customer"
            filterable
            style="width: 100%"
            :placeholder="t('order.customerPlaceholder')"
            @change="onOrderingCustomerChange"
          >
            <el-option v-for="c in customers" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
          <p v-if="!editingId && !customers.length" class="muted start-hint">{{ t('order.customerEmptyHint') }}</p>
        </el-form-item>
        <el-form-item :label="t('order.endCustomer')">
          <el-select
            v-model="form.end_customer"
            filterable
            clearable
            style="width: 100%"
            :placeholder="t('order.endCustomerPlaceholder')"
            :disabled="!form.customer"
          >
            <el-option
              v-for="ec in availableEndCustomers"
              :key="ec.id"
              :label="ec.name"
              :value="ec.id"
            />
          </el-select>
          <p
            v-if="form.customer && !availableEndCustomers.length"
            class="muted start-hint"
          >
            {{ t('order.endCustomerEmptyHint') }}
          </p>
        </el-form-item>
        <el-form-item :label="t('order.requirement')">
          <el-input v-model="form.requirement" type="textarea" :rows="2" />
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
import { Grid, List } from '@element-plus/icons-vue'
import {
  customerListApi,
  notificationReadOrderApi,
  orderAttentionApi,
  orderCreateApi,
  orderDeleteApi,
  orderListApi,
  orderUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import OrderDetailPanel from '@/components/OrderDetailPanel.vue'
import SearchCapsule from '@/components/SearchCapsule.vue'
import { extractFirstImageSrc } from '@/utils/orderCover'

const SPLIT_RATIO_KEY = 'erp.orderSplitRatio'
const VIEW_MODE_KEY = 'erp.orderListViewMode'
const SORT_KEY = 'erp.orderListSort'
const ATTENTION_BANNER_DISMISS_KEY = 'erp.attention.banner.dismissed'
const TOOLBAR_SORT_FIELDS = new Set(['order_no', 'customer', 'delivery_date'])
const SPLIT_MIN = 0.28
const SPLIT_MAX = 0.7
const SPLIT_DEFAULT = 0.4
const STAGE_SORT_ORDER = ['order', 'purchase', 'warehouse', 'production', 'shipping', 'done']
const STAGE_SORT_INDEX = Object.fromEntries(STAGE_SORT_ORDER.map((stage, index) => [stage, index]))

function loadViewMode() {
  try {
    const raw = localStorage.getItem(VIEW_MODE_KEY)
    if (raw === 'cover' || raw === 'table') return raw
  } catch {
    /* ignore */
  }
  return 'table'
}

function defaultOrderForField(field) {
  return field === 'delivery_date' ? 'descending' : 'ascending'
}

function loadSortPreference() {
  try {
    const raw = localStorage.getItem(SORT_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    const field = parsed?.field
    const order = parsed?.order
    if (!TOOLBAR_SORT_FIELDS.has(field)) return null
    if (order !== 'ascending' && order !== 'descending') return null
    return { field, order }
  } catch {
    return null
  }
}

function saveSortPreference(field, order) {
  if (!field || !order) {
    try {
      localStorage.removeItem(SORT_KEY)
    } catch {
      /* ignore */
    }
    return
  }
  try {
    localStorage.setItem(SORT_KEY, JSON.stringify({ field, order }))
  } catch {
    /* ignore */
  }
}

const { t, locale } = useI18n()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const orders = ref([])
const customers = ref([])
const listTab = ref('active')
const listSearch = ref('')
const listSearchQuery = ref('')
const listViewMode = ref(loadViewMode())
const sortProp = ref('')
const sortOrder = ref('')
const listSortField = ref('')
const orderTableRef = ref(null)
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
const attentionSummary = ref({ delivery_overdue: 0, delivery_today: 0 })
const attentionBannerDismissedToday = ref(isAttentionBannerDismissedToday())
const showAttentionBanner = computed(() => {
  if (auth.isCustomer) return false
  if (attentionBannerDismissedToday.value) return false
  const overdue = Number(attentionSummary.value.delivery_overdue || 0)
  return overdue > 0
})
const form = reactive({
  customer: null,
  end_customer: null,
  requirement: '',
  order_no: '',
  name: '',
  delivery_date: '',
})

function todayLocalKey() {
  const d = new Date()
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function isAttentionBannerDismissedToday() {
  try {
    return localStorage.getItem(ATTENTION_BANNER_DISMISS_KEY) === todayLocalKey()
  } catch {
    return false
  }
}

async function loadAttentionBanner() {
  if (auth.isCustomer) return
  try {
    const res = await orderAttentionApi({ ahead: 7, overdue: 30, limit: 0 })
    const summary = res.data?.summary || {}
    attentionSummary.value = {
      delivery_overdue: Number(summary.delivery_overdue || 0),
      delivery_today: Number(summary.delivery_today || 0),
    }
  } catch {
    /* 横幅失败不影响主列表 */
  }
}

function dismissAttentionBanner() {
  const key = todayLocalKey()
  try {
    localStorage.setItem(ATTENTION_BANNER_DISMISS_KEY, key)
  } catch {
    /* ignore */
  }
  attentionBannerDismissedToday.value = true
}

function goDashboard() {
  router.push({ name: 'dashboard' })
}

function setListViewMode(mode) {
  if (mode !== 'table' && mode !== 'cover') return
  listViewMode.value = mode
  try {
    localStorage.setItem(VIEW_MODE_KEY, mode)
  } catch {
    /* ignore */
  }
  if (mode === 'table') {
    syncTableSortIndicator()
  }
}

const dialogTitle = computed(() => (editingId.value ? t('order.edit') : t('order.create')))

const customerLabel = computed(() => {
  if (editingCustomerName.value) return editingCustomerName.value
  const found = customers.value.find((c) => c.id === form.customer)
  return found?.name || ''
})

const availableEndCustomers = computed(() => {
  if (!form.customer) return []
  const found = customers.value.find((c) => c.id === form.customer)
  return found?.end_customers || []
})

function onOrderingCustomerChange() {
  form.end_customer = null
}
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
      case 'requirement':
        cmp = compareStrings(rowA.requirement, rowB.requirement)
        break
      case 'end_customer':
        cmp = compareStrings(rowA.end_customer_detail?.name, rowB.end_customer_detail?.name)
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

function syncTableSortIndicator() {
  if (listViewMode.value !== 'table') return
  nextTick(() => {
    if (!sortProp.value || !sortOrder.value) {
      orderTableRef.value?.clearSort()
      return
    }
    orderTableRef.value?.sort(sortProp.value, sortOrder.value)
  })
}

function applySort(prop, order, { persist = true, syncToolbar = true } = {}) {
  sortProp.value = prop || ''
  sortOrder.value = order || ''
  if (syncToolbar) {
    listSortField.value = prop && TOOLBAR_SORT_FIELDS.has(prop) ? prop : ''
  }
  if (persist) {
    saveSortPreference(sortProp.value, sortOrder.value)
  }
  syncTableSortIndicator()
}

function onToolbarSortChange(field) {
  if (!field) {
    applySort('', '')
    return
  }
  applySort(field, defaultOrderForField(field))
}

function onSortChange({ prop, order }) {
  sortProp.value = prop || ''
  sortOrder.value = order || ''
  listSortField.value = prop && TOOLBAR_SORT_FIELDS.has(prop) && order ? prop : ''
  saveSortPreference(sortProp.value, sortOrder.value)
}

const filteredOrders = computed(() => sortOrders(orders.value))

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

watch(listTab, () => {
  load()
})

function onOrderSearch(query) {
  listSearchQuery.value = query
  load()
}

async function load() {
  loading.value = true
  try {
    const params = {
      page_size: 100,
      stage: listTab.value,
    }
    const q = listSearchQuery.value.trim()
    if (q) params.search = q
    const res = await orderListApi(params)
    orders.value = res.data.items || res.data
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    loading.value = false
  }
}

async function ensureCustomersLoaded(force = false) {
  if (auth.isCustomer) return
  if (!force && customers.value.length) return
  const res = await customerListApi({ page_size: 100 })
  customers.value = res.data.items || res.data
}

function resetForm() {
  form.customer = null
  form.end_customer = null
  form.requirement = ''
  form.order_no = ''
  form.name = ''
  form.delivery_date = ''
}

async function openCreate() {
  editingId.value = null
  editingCustomerName.value = ''
  resetForm()
  try {
    await ensureCustomersLoaded(true)
  } catch (e) {
    ElMessage.error(e?.message || 'error')
    return
  }
  dialogVisible.value = true
}

async function openEdit(row) {
  editingId.value = row.id
  editingCustomerName.value = row.customer_detail?.name || ''
  form.customer = row.customer
  form.end_customer = row.end_customer || null
  form.requirement = row.requirement || ''
  form.order_no = row.order_no
  form.name = row.name || ''
  form.delivery_date = row.delivery_date
  try {
    await ensureCustomersLoaded(true)
  } catch {
    /* ignore: still allow edit with current end_customer id */
  }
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
      target.has_unread_mention = false
      target.has_unread_reply = false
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
      const next = { ...orders.value[idx], ...payload.order }
      if (Object.prototype.hasOwnProperty.call(payload.order, 'image_html')) {
        next.cover_image_url = extractFirstImageSrc(payload.order.image_html || '')
      }
      orders.value[idx] = next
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
        end_customer: form.end_customer || null,
        requirement: (form.requirement || '').trim(),
      }
    : {
        customer: form.customer,
        order_no: orderNo,
        name: form.name.trim(),
        delivery_date: form.delivery_date,
        end_customer: form.end_customer || null,
        requirement: (form.requirement || '').trim(),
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
  const savedSort = loadSortPreference()
  if (savedSort) {
    applySort(savedSort.field, savedSort.order, { persist: false })
  }
  await Promise.all([load(), loadAttentionBanner()])
  applyQuerySelection()
  await nextTick()
  syncTableSortIndicator()
  updateSplitHeight()
  if (selectedOrderId.value) {
    try {
      await notificationReadOrderApi(selectedOrderId.value)
      const target = orders.value.find((o) => o.id === selectedOrderId.value)
      if (target) {
      target.has_unread = false
      target.unread_count = 0
      target.has_unread_mention = false
      target.has_unread_reply = false
    }
    } catch {
      /* ignore */
    }
  }
})
</script>

<style scoped>
.attention-banner {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 10px;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid #fecaca;
  background: linear-gradient(90deg, #fef2f2 0%, #fff7ed 100%);
  color: #7f1d1d;
  cursor: pointer;
}
.attention-banner-text {
  font-weight: 650;
  flex: 1 1 auto;
}
.attention-banner-cta {
  font-size: 13px;
  color: #b91c1c;
  text-decoration: underline;
}
.attention-banner-close {
  border: none;
  background: transparent;
  color: #9a3412;
  cursor: pointer;
  font-size: 13px;
  padding: 2px 6px;
}
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}
.header-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-left: auto;
}
.header-tools :deep(.search-capsule) {
  flex-shrink: 0;
}
.sort-select {
  width: 150px;
  flex-shrink: 0;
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
.unread-hints {
  display: inline-flex;
  align-items: center;
  gap: 0;
  color: #dc2626;
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
  white-space: nowrap;
}
.cover-unread-hints {
  margin: 0 0 4px;
  color: #dc2626;
  font-size: 12px;
  font-weight: 600;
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
.tabs-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
  flex-wrap: wrap;
}
.view-toggle :deep(.el-button) {
  padding: 8px 10px;
}
.tabs-row .search-capsule {
  flex-shrink: 0;
}
.cover-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 14px;
  padding: 4px 2px 12px;
}
.split.open .cover-grid {
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
}
.cover-card {
  display: flex;
  flex-direction: column;
  background: #fff;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  overflow: hidden;
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background 0.15s ease;
}
.cover-card:hover {
  border-color: var(--erp-accent);
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
}
.cover-card.selected {
  border-color: var(--erp-accent);
  background: #f0fdfa;
}
.cover-media {
  position: relative;
  aspect-ratio: 4 / 3;
  background: #f1f5f9;
}
.cover-img {
  width: 100%;
  height: 100%;
  display: block;
}
.cover-img :deep(img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.cover-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  color: #94a3b8;
  font-size: 13px;
}
.cover-unread {
  position: absolute;
  top: 8px;
  right: 8px;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: #dc2626;
  color: #fff;
  font-size: 11px;
  line-height: 20px;
  text-align: center;
}
.cover-body {
  padding: 10px 12px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.cover-title {
  margin: 0;
  font-size: 13px;
  line-height: 1.4;
  color: var(--erp-ink);
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
.cover-meta {
  margin: 0;
  font-size: 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 6px;
}
.cover-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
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
