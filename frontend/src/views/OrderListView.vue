<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ auth.isCustomer ? t('nav.myOrders') : t('order.list') }}<small class="page-sub">{{ t('pageSub.orders') }}</small></h2>
      <div class="header-tools">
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
          <el-tabs v-model="query.tab" class="order-tabs">
            <el-tab-pane :label="t('order.tabActive')" name="active" />
            <el-tab-pane :label="t('order.tabMaterialReady')" name="ready" />
            <el-tab-pane :label="t('order.tabProductionComplete')" name="production_complete" />
            <el-tab-pane :label="t('order.tabDone')" name="done" />
            <el-tab-pane
              v-if="canSeeSampleOrders"
              :label="t('order.tabSampleActive')"
              name="sample_active"
            />
            <el-tab-pane
              v-if="canSeeSampleOrders"
              :label="t('order.tabSampleDone')"
              name="sample_done"
            />
          </el-tabs>
          <div class="tabs-tools">
            <el-switch
              v-model="groupByCustomer"
              class="group-by-customer-switch"
              :active-text="t('order.groupByCustomer')"
              @change="onGroupByCustomerChange"
            />
            <el-select
              v-model="listSortField"
              class="sort-select"
              :placeholder="t('order.sortBy')"
              @change="onToolbarSortChange"
            >
              <el-option :label="t('order.sortOrderNo')" value="order_no" />
              <el-option :label="t('order.sortDeliveryDate')" value="delivery_date" />
            </el-select>
            <el-select
              v-model="listSortDir"
              class="sort-dir-select"
              @change="onToolbarSortDirChange"
            >
              <el-option :label="t('order.sortAsc')" value="ascending" />
              <el-option :label="t('order.sortDesc')" value="descending" />
            </el-select>
            <SearchCapsule
              v-model="listSearch"
              :placeholder="t('common.search')"
              :button-label="t('common.search')"
              @search="onOrderSearch"
            />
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
            :data="orders"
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
              :label="t('order.orderingCustomer')"
              min-width="120"
            >
              <template #default="{ row }">{{ row.customer_detail?.name || '—' }}</template>
            </el-table-column>
            <el-table-column prop="end_customer" :label="t('order.endCustomer')" min-width="120">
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
            <el-table-column v-if="!auth.isCustomer" :label="t('arrival.ready')" width="110">
              <template #default="{ row }">
                <el-tag v-if="arrivalBadge(row)?.kind === 'ready'" type="success" size="small">{{ t('arrival.ready') }}</el-tag>
                <el-tag v-else-if="arrivalBadge(row)?.kind === 'short'" type="warning" size="small">
                  {{ t('arrival.short', { count: arrivalBadge(row).count }) }}
                </el-tag>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
            <el-table-column
              v-if="auth.canEditOrders"
              :label="t('common.actions')"
              width="100"
              fixed="right"
            >
              <template #default="{ row }">
                <el-button size="small" @click.stop="openEdit(row)">{{ t('order.edit') }}</el-button>
              </template>
            </el-table-column>
          </el-table>

          <div v-else class="cover-grid">
            <article
              v-for="row in orders"
              :key="row.id"
              class="cover-card"
              :class="coverCardClass(row)"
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
                  <template v-if="!auth.isCustomer">
                    <span>·</span>
                    <el-tag v-if="arrivalBadge(row)?.kind === 'ready'" type="success" size="small">{{ t('arrival.ready') }}</el-tag>
                    <el-tag v-else-if="arrivalBadge(row)?.kind === 'short'" type="warning" size="small">
                      {{ t('arrival.short', { count: arrivalBadge(row).count }) }}
                    </el-tag>
                    <span v-else>—</span>
                  </template>
                </p>
                <div v-if="auth.canEditOrders" class="cover-actions">
                  <el-button size="small" @click.stop="openEdit(row)">{{ t('order.edit') }}</el-button>
                </div>
              </div>
            </article>
          </div>
        </div>
        <div class="list-pager">
          <el-pagination
            v-model:current-page="listPage"
            :page-size="PAGE_SIZE"
            :total="pagination.count"
            layout="total, prev, pager, next"
            background
            small
            @current-change="onListPageChange"
          />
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
          @request-duplicate="openDuplicate"
          @deleted="onDetailDeleted"
          :focus-stage="route.query.focusStage === '1'"
          @close="closeDetail"
          @changed="onDetailChanged"
          @loaded="onDetailLoaded"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="dialogTitle" class="responsive-dialog" width="520px" @closed="onOrderFormClosed">
      <p v-if="duplicateSourceId" class="muted start-hint" style="margin: 0 0 12px">{{ t('order.duplicateHint') }}</p>
      <el-form
        ref="orderFormRef"
        class="responsive-form"
        label-width="100px"
        :model="form"
        :rules="orderFormRules"
        scroll-to-error
        @submit.prevent="submitForm"
      >
        <el-form-item :label="t('order.orderingCustomer')" :prop="editingId ? undefined : 'customer'">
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
          <EmptyState
            v-if="!editingId && !customers.length"
            class="start-hint"
            size="inline"
            :text="t('order.customerEmptyHint')"
          />
        </el-form-item>
        <el-form-item v-if="canSeeSampleOrders && !editingId" :label="t('order.orderType')" prop="order_type">
          <el-select v-model="form.order_type" style="width: 100%">
            <el-option :label="t('order.typeProduction')" value="production" />
            <el-option :label="t('order.typeSample')" value="sample" />
          </el-select>
        </el-form-item>
        <template v-if="!isSampleForm">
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
            <EmptyState
              v-if="form.customer && !availableEndCustomers.length"
              class="start-hint"
              size="inline"
              :text="t('order.endCustomerEmptyHint')"
            />
          </el-form-item>
          <el-form-item :label="t('order.requirement')">
            <el-input v-model="form.requirement" type="textarea" :rows="2" />
          </el-form-item>
        </template>
        <el-form-item v-if="editingId && !duplicateSourceId" :label="t('order.orderNo')" prop="order_no">
          <el-input
            v-model="form.order_no"
            maxlength="32"
            show-word-limit
          />
        </el-form-item>
        <el-form-item v-else :label="t('order.orderNo')" prop="order_no">
          <el-input
            v-model="form.order_no"
            maxlength="32"
            show-word-limit
            :placeholder="t('order.orderNoPlaceholder')"
            :disabled="!form.customer"
          />
          <p v-if="form.customer" class="muted start-hint">{{ t('order.orderNoManualHint') }}</p>
        </el-form-item>
        <el-form-item :label="t('order.name')" prop="name">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item :label="isSampleForm ? t('order.sampleArrivalDate') : t('order.deliveryDate')" prop="delivery_date">
          <el-date-picker v-model="form.delivery_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          <p v-if="!editingId" class="muted start-hint">{{ t('order.startDateAutoHint') }}</p>
        </el-form-item>
        <template v-if="isSampleForm">
          <el-form-item :label="t('order.sampleCost')">
            <el-input-number
              v-model="form.sample_cost"
              :min="0"
              :precision="2"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item :label="t('order.sampleShippingFee')">
            <el-input-number
              v-model="form.sample_shipping_fee"
              :min="0"
              :precision="2"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item v-if="!editingId" :label="t('order.samplePhotos')">
            <el-upload
              multiple
              accept="image/*"
              :auto-upload="false"
              :file-list="samplePhotoFileList"
              :on-change="onSamplePhotoChange"
              :on-remove="onSamplePhotoRemove"
            >
              <el-button size="small">{{ t('order.samplePhotosPick') }}</el-button>
            </el-upload>
            <p class="muted start-hint">{{ t('order.samplePhotosHint') }}</p>
          </el-form-item>
        </template>
        <el-form-item
          v-if="deliveryDateChanged"
          :label="t('order.deliveryChange.reason')"
          prop="delivery_change_reason"
          required
        >
          <el-input
            v-model="form.delivery_change_reason"
            type="textarea"
            :rows="2"
            maxlength="200"
            show-word-limit
            :placeholder="t('order.deliveryChange.reasonPlaceholder')"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false" :disabled="saving">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" :disabled="saving" @click="submitForm">{{ t('common.confirm') }}</el-button>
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
  orderDuplicateApi,
  arrivalOrderStatusApi,
  orderListApi,
  orderUpdateApi,
  stageUploadApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import OrderDetailPanel from '@/components/OrderDetailPanel.vue'
import SearchCapsule from '@/components/SearchCapsule.vue'
import EmptyState from '@/components/EmptyState.vue'
import { extractFirstImageSrc } from '@/utils/orderCover'
import {
  fromOrderingParam,
  toOrderingParam,
  useListQuerySync,
} from '@/composables/useListQuerySync'

const SPLIT_RATIO_KEY = 'erp.orderSplitRatio'
const VIEW_MODE_KEY = 'erp.orderListViewMode'
const SORT_KEY = 'erp.orderListSort'
const GROUP_BY_CUSTOMER_KEY = 'erp.orderListGroupByCustomer'
const ATTENTION_BANNER_DISMISS_KEY = 'erp.attention.banner.dismissed'
const TOOLBAR_SORT_FIELDS = new Set(['order_no', 'delivery_date'])
const ORDER_SORT_FIELDS = new Set([
  'order_no',
  'name',
  'delivery_date',
  'requirement',
  'current_stage',
  'created_at',
])
const SPLIT_MIN = 0.28
const SPLIT_MAX = 0.7
const SPLIT_DEFAULT = 0.4

function loadViewMode() {
  try {
    const raw = localStorage.getItem(VIEW_MODE_KEY)
    if (raw === 'cover' || raw === 'table') return raw
  } catch {
    /* ignore */
  }
  return 'table'
}

function loadGroupByCustomer() {
  try {
    const raw = localStorage.getItem(GROUP_BY_CUSTOMER_KEY)
    if (raw === '0' || raw === 'false') return false
    if (raw === '1' || raw === 'true') return true
  } catch {
    /* ignore */
  }
  return true
}

function persistGroupByCustomer(enabled) {
  try {
    localStorage.setItem(GROUP_BY_CUSTOMER_KEY, enabled ? '1' : '0')
  } catch {
    /* ignore */
  }
}

function defaultOrderForField(field) {
  return field === 'delivery_date' ? 'descending' : 'ascending'
}

function stripCustomerOrdering(sortValue) {
  const parts = String(sortValue || '')
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
    .filter((part) => part.replace(/^-/, '') !== 'customer')
  return parts.join(',')
}

/** Migrate legacy JSON sort preference into ordering string once. */
function migrateLegacySortStorage() {
  try {
    const raw = localStorage.getItem(SORT_KEY)
    if (!raw || raw.startsWith('-') || (!raw.includes('{') && ORDER_SORT_FIELDS.has(raw))) return
    const parsed = JSON.parse(raw)
    const field = parsed?.field
    const order = parsed?.order
    if (!ORDER_SORT_FIELDS.has(field)) {
      localStorage.removeItem(SORT_KEY)
      return
    }
    if (order !== 'ascending' && order !== 'descending') {
      localStorage.removeItem(SORT_KEY)
      return
    }
    localStorage.setItem(SORT_KEY, toOrderingParam(field, order, ORDER_SORT_FIELDS))
  } catch {
    try {
      localStorage.removeItem(SORT_KEY)
    } catch {
      /* ignore */
    }
  }
}

migrateLegacySortStorage()

const { t } = useI18n()
const auth = useAuthStore()
const canSeeSampleOrders = computed(() => auth.isAdmin || auth.isPurchase)
const route = useRoute()
const router = useRouter()
const { state: query, patchReserved } = useListQuerySync({
  keys: {
    q: { type: 'string', default: '' },
    tab: {
      type: 'enum',
      values: ['active', 'ready', 'production_complete', 'done', 'sample_active', 'sample_done'],
      default: 'active',
    },
    sort: { type: 'string', default: '', storageKey: SORT_KEY },
  },
  reservedKeys: ['order', 'stage', 'focusStage'],
})
const PAGE_SIZE = 10
const orders = ref([])
const arrivalStatusMap = ref({})
const customers = ref([])
const listSearch = ref(query.q || '')
const listViewMode = ref(loadViewMode())
const groupByCustomer = ref(loadGroupByCustomer())
const orderTableRef = ref(null)
const listPage = ref(1)
const pagination = reactive({
  count: 0,
})
let listRequestId = 0
function secondaryOrderingFromSort(sortValue) {
  const raw = String(sortValue || '')
  const parts = raw.split(',').map((part) => part.trim()).filter(Boolean)
  const secondary = parts.find((part) => part.replace(/^-/, '') !== 'customer') || ''
  return fromOrderingParam(secondary)
}

function buildListOrdering(field, order, grouped = groupByCustomer.value) {
  const secondary = toOrderingParam(field, order, ORDER_SORT_FIELDS)
  if (!secondary) {
    return grouped ? 'customer,-delivery_date' : '-delivery_date'
  }
  return grouped ? `customer,${secondary}` : secondary
}

const listSortField = computed({
  get() {
    const { prop } = secondaryOrderingFromSort(query.sort)
    return TOOLBAR_SORT_FIELDS.has(prop) ? prop : 'delivery_date'
  },
  set(field) {
    const nextField = TOOLBAR_SORT_FIELDS.has(field) ? field : 'delivery_date'
    const { order } = secondaryOrderingFromSort(query.sort)
    query.sort = buildListOrdering(
      nextField,
      order === 'ascending' || order === 'descending' ? order : defaultOrderForField(nextField),
    )
  },
})

const listSortDir = computed({
  get() {
    const { order } = secondaryOrderingFromSort(query.sort)
    if (order === 'ascending' || order === 'descending') return order
    return defaultOrderForField(listSortField.value)
  },
  set(order) {
    const dir = order === 'ascending' ? 'ascending' : 'descending'
    query.sort = buildListOrdering(listSortField.value, dir)
  },
})
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editingId = ref(null)
const duplicateSourceId = ref(null)
const editingCustomerName = ref('')
const orderFormRef = ref(null)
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
  order_type: 'production',
  order_no: '',
  name: '',
  delivery_date: '',
  delivery_change_reason: '',
  sample_cost: null,
  sample_shipping_fee: null,
  sample_currency: 'CNY',
})
const samplePhotoFiles = ref([])
const samplePhotoFileList = ref([])
const isSampleForm = computed(
  () => canSeeSampleOrders.value && form.order_type === 'sample',
)
const originalDeliveryDate = ref('')
const deliveryDateChanged = computed(() => {
  if (!editingId.value) return false
  return String(form.delivery_date || '') !== String(originalDeliveryDate.value || '')
})
const requiredMsg = () => t('order.fillRequired')
const orderFormRules = computed(() => {
  const rules = {
    order_no: [
      {
        required: true,
        trigger: 'blur',
        validator: (_rule, value, callback) => {
          if (!String(value || '').trim()) callback(new Error(requiredMsg()))
          else callback()
        },
      },
    ],
    name: [
      {
        required: true,
        trigger: 'blur',
        validator: (_rule, value, callback) => {
          if (!String(value || '').trim()) callback(new Error(requiredMsg()))
          else callback()
        },
      },
    ],
    delivery_date: [{ required: true, message: requiredMsg(), trigger: 'change' }],
  }
  if (!editingId.value) {
    rules.customer = [{ required: true, message: requiredMsg(), trigger: 'change' }]
  }
  if (deliveryDateChanged.value) {
    rules.delivery_change_reason = [
      {
        required: true,
        trigger: 'blur',
        validator: (_rule, value, callback) => {
          if (!String(value || '').trim()) callback(new Error(t('order.deliveryChange.reasonRequired')))
          else callback()
        },
      },
    ]
  }
  return rules
})

function onOrderFormClosed() {
  orderFormRef.value?.clearValidate()
  duplicateSourceId.value = null
}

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

const dialogTitle = computed(() => {
  if (duplicateSourceId.value) return t('order.duplicateTitle')
  if (editingId.value) return t('order.edit')
  return t('order.create')
})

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

function syncTableSortIndicator() {
  if (listViewMode.value !== 'table') return
  nextTick(() => {
    const { prop, order } = secondaryOrderingFromSort(query.sort)
    if (!prop || !order || !ORDER_SORT_FIELDS.has(prop)) {
      orderTableRef.value?.clearSort()
      return
    }
    orderTableRef.value?.sort(prop, order)
  })
}

function onToolbarSortChange(field) {
  listSortField.value = field || 'delivery_date'
}

function onToolbarSortDirChange(order) {
  listSortDir.value = order || 'descending'
}

function onGroupByCustomerChange(enabled) {
  const next = Boolean(enabled)
  groupByCustomer.value = next
  persistGroupByCustomer(next)
  const { prop, order } = secondaryOrderingFromSort(query.sort)
  const field = TOOLBAR_SORT_FIELDS.has(prop) ? prop : 'delivery_date'
  const dir = order === 'ascending' || order === 'descending' ? order : defaultOrderForField(field)
  query.sort = buildListOrdering(field, dir, next)
}

function onSortChange({ prop, order }) {
  if (!order || !ORDER_SORT_FIELDS.has(prop)) return
  if (TOOLBAR_SORT_FIELDS.has(prop)) {
    query.sort = buildListOrdering(prop, order)
    return
  }
  const secondary = toOrderingParam(prop, order, ORDER_SORT_FIELDS)
  query.sort = groupByCustomer.value && secondary ? `customer,${secondary}` : secondary
}

function onOrderSearch(searchQuery) {
  query.q = searchQuery
}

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

let listQueryReady = false

watch(
  () => [query.q, query.tab, query.sort],
  () => {
    listSearch.value = query.q || ''
    if (!listQueryReady) return
    listPage.value = 1
    load()
    syncTableSortIndicator()
  },
)

function onListPageChange(page) {
  load({ page: Number(page) || 1 })
}

function arrivalBadge(row) {
  const item = arrivalStatusMap.value[row.order_no]
  if (!item) return null
  const missing = Number(item.partial || 0) + Number(item.pending || 0)
  if (missing === 0) return { kind: 'ready', count: 0 }
  return { kind: 'short', count: missing }
}

async function loadArrivalStatus(items) {
  if (auth.isCustomer) {
    arrivalStatusMap.value = {}
    return
  }
  const nos = [...new Set(items.map((row) => row.order_no).filter(Boolean))]
  arrivalStatusMap.value = {}
  if (!nos.length) return
  try {
    const res = await arrivalOrderStatusApi(nos.join(','))
    arrivalStatusMap.value = res.data?.items || {}
  } catch {
    /* 来料状态查询失败时不打断订单列表 */
  }
}

async function load({ page } = {}) {
  if (loading.value) return
  const requestId = ++listRequestId
  const targetPage = Number(page) > 0 ? Number(page) : listPage.value || 1
  loading.value = true
  try {
    const params = {
      page: targetPage,
      page_size: PAGE_SIZE,
      stage: query.tab,
    }
    const q = (query.q || '').trim()
    if (q) params.search = q
    if (query.sort) {
      const secondary = stripCustomerOrdering(query.sort)
      const { prop, order } = secondaryOrderingFromSort(secondary || query.sort)
      const field = ORDER_SORT_FIELDS.has(prop) ? prop : 'delivery_date'
      const dir = order === 'ascending' || order === 'descending' ? order : defaultOrderForField(field)
      params.ordering = buildListOrdering(field, dir)
    } else {
      params.ordering = buildListOrdering('delivery_date', defaultOrderForField('delivery_date'))
    }
    const res = await orderListApi(params)
    if (requestId !== listRequestId) return
    const payload = res.data || {}
    const items = Array.isArray(payload.items) ? payload.items : (Array.isArray(payload) ? payload : [])
    orders.value = items
    listPage.value = targetPage
    await loadArrivalStatus(items)
    if (requestId !== listRequestId) return
    const meta = payload.pagination || {}
    pagination.count = Number(meta.count ?? orders.value.length)
  } catch (e) {
    if (requestId !== listRequestId) return
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    if (requestId === listRequestId) {
      loading.value = false
    }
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
  form.order_type = 'production'
  form.order_no = ''
  form.name = ''
  form.delivery_date = ''
  form.delivery_change_reason = ''
  form.sample_cost = null
  form.sample_shipping_fee = null
  form.sample_currency = 'CNY'
  samplePhotoFiles.value = []
  samplePhotoFileList.value = []
  originalDeliveryDate.value = ''
}

function onSamplePhotoChange(_file, fileList) {
  samplePhotoFileList.value = fileList
  samplePhotoFiles.value = fileList.map((item) => item.raw).filter(Boolean)
}

function onSamplePhotoRemove(_file, fileList) {
  samplePhotoFileList.value = fileList
  samplePhotoFiles.value = fileList.map((item) => item.raw).filter(Boolean)
}

async function uploadSamplePhotos(orderId) {
  const files = samplePhotoFiles.value.slice()
  if (!orderId || !files.length) return { ok: true, failed: 0 }
  let failed = 0
  for (const file of files) {
    try {
      await stageUploadApi(orderId, 'order', file, 'panel')
    } catch {
      failed += 1
    }
  }
  return { ok: failed === 0, failed }
}

async function openCreate() {
  editingId.value = null
  duplicateSourceId.value = null
  editingCustomerName.value = ''
  resetForm()
  try {
    await ensureCustomersLoaded(true)
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
    return
  }
  dialogVisible.value = true
}

async function openDuplicate(row) {
  editingId.value = null
  duplicateSourceId.value = row.id
  editingCustomerName.value = ''
  form.customer = row.customer
  form.end_customer = row.order_type === 'sample' ? null : row.end_customer || null
  form.requirement = row.order_type === 'sample' ? '' : row.requirement || ''
  form.order_type = row.order_type === 'sample' ? 'sample' : 'production'
  form.order_no = ''
  form.name = row.name || ''
  form.delivery_date = row.delivery_date || ''
  form.delivery_change_reason = ''
  form.sample_cost = row.sample_cost != null ? Number(row.sample_cost) : null
  form.sample_shipping_fee = row.sample_shipping_fee != null ? Number(row.sample_shipping_fee) : null
  form.sample_currency = row.sample_currency || 'CNY'
  samplePhotoFiles.value = []
  samplePhotoFileList.value = []
  originalDeliveryDate.value = ''
  try {
    await ensureCustomersLoaded(true)
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
    return
  }
  dialogVisible.value = true
}

async function openEdit(row) {
  editingId.value = row.id
  duplicateSourceId.value = null
  editingCustomerName.value = row.customer_detail?.name || ''
  form.customer = row.customer
  form.end_customer = row.order_type === 'sample' ? null : row.end_customer || null
  form.requirement = row.order_type === 'sample' ? '' : row.requirement || ''
  form.order_type = row.order_type === 'sample' ? 'sample' : 'production'
  form.order_no = row.order_no
  form.name = row.name || ''
  form.delivery_date = row.delivery_date
  form.delivery_change_reason = ''
  form.sample_cost = row.sample_cost != null ? Number(row.sample_cost) : null
  form.sample_shipping_fee = row.sample_shipping_fee != null ? Number(row.sample_shipping_fee) : null
  form.sample_currency = row.sample_currency || 'CNY'
  samplePhotoFiles.value = []
  samplePhotoFileList.value = []
  originalDeliveryDate.value = row.delivery_date || ''
  try {
    await ensureCustomersLoaded(true)
  } catch {
    /* ignore: still allow edit with current end_customer id */
  }
  dialogVisible.value = true
}

function isCustomerGroupStart(row, rowIndex) {
  if (!groupByCustomer.value) return false
  if (rowIndex <= 0) return true
  return orders.value[rowIndex - 1]?.customer !== row.customer
}

function rowClassName({ row, rowIndex }) {
  const classes = [`stage-tone-${row.current_stage || 'order'}`]
  if (row.id === selectedOrderId.value) classes.push('is-selected-row')
  if (row.border_tone) classes.push(`border-tone-${row.border_tone}`)
  if (isCustomerGroupStart(row, rowIndex)) classes.push('customer-group-start')
  return classes.join(' ')
}

function coverCardClass(row) {
  const index = orders.value.findIndex((item) => item.id === row.id)
  const classes = [`stage-tone-${row.current_stage || 'order'}`]
  if (row.id === selectedOrderId.value) classes.push('selected')
  if (row.border_tone) classes.push(`border-tone-${row.border_tone}`)
  if (isCustomerGroupStart(row, index)) classes.push('customer-group-start')
  return classes
}

function onDetailDeleted() {
  closeDetail()
  load()
}

async function selectOrder(row) {
  selectedOrderId.value = row.id
  selectedStage.value = 'order'
  await patchReserved({ order: String(row.id), stage: 'order' })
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
  patchReserved({ order: '', stage: '', focusStage: '' })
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
  patchReserved({ order: String(selectedOrderId.value), stage: 'order' })
}

async function submitForm() {
  if (saving.value) return
  const isEdit = Boolean(editingId.value)
  const isDuplicate = Boolean(duplicateSourceId.value)
  try {
    await orderFormRef.value?.validate()
  } catch {
    return
  }

  const orderNo = form.order_no.trim()

  const sampleMode = isSampleForm.value
  const sampleFields = sampleMode
    ? {
        sample_cost: form.sample_cost,
        sample_shipping_fee: form.sample_shipping_fee,
        sample_currency: form.sample_currency || 'CNY',
      }
    : {}
  const payload = isEdit
    ? {
        order_no: orderNo,
        name: form.name.trim(),
        delivery_date: form.delivery_date,
        end_customer: sampleMode ? null : form.end_customer || null,
        requirement: sampleMode ? '' : (form.requirement || '').trim(),
        ...sampleFields,
        ...(deliveryDateChanged.value
          ? { delivery_change_reason: form.delivery_change_reason.trim() }
          : {}),
      }
    : {
        customer: form.customer,
        order_no: orderNo,
        name: form.name.trim(),
        delivery_date: form.delivery_date,
        end_customer: sampleMode ? null : form.end_customer || null,
        requirement: sampleMode ? '' : (form.requirement || '').trim(),
        ...sampleFields,
        ...(canSeeSampleOrders.value ? { order_type: form.order_type || 'production' } : {}),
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
    } else if (isDuplicate) {
      const sourceId = duplicateSourceId.value
      const res = await orderDuplicateApi(sourceId, payload)
      const created = res?.data
      if (!created?.id) {
        ElMessage.error(t('common.error'))
        return
      }
      const uploadResult = sampleMode ? await uploadSamplePhotos(created.id) : { ok: true }
      dialogVisible.value = false
      ElMessage.success(t('order.duplicateSuccess'))
      if (!uploadResult.ok) {
        ElMessage.warning(t('order.samplePhotosUploadPartial'))
      }
      await load()
      await selectOrder(created)
    } else {
      const res = await orderCreateApi(payload)
      const created = res.data
      const uploadResult = sampleMode ? await uploadSamplePhotos(created?.id) : { ok: true }
      dialogVisible.value = false
      if (!uploadResult.ok) {
        ElMessage.warning(t('order.samplePhotosUploadPartial'))
      }
      await load()
      await selectOrder(created)
    }
  } catch (e) {
    const msg = e?.errors?.order_no?.[0] || e?.errors?.customer?.[0] || e?.message || t('common.error')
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
    if (e !== 'cancel') ElMessage.error(e?.message || t('common.error'))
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
  await Promise.all([load({ page: 1 }), loadAttentionBanner()])
  listQueryReady = true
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
  border: 1px solid var(--erp-level-overdue-border, #fecaca);
  background: linear-gradient(
    90deg,
    var(--erp-level-overdue-bg, #fff5f5) 0%,
    var(--erp-level-today-bg, #fff7ed) 100%
  );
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
.sort-select {
  width: 150px;
  flex-shrink: 0;
}
.list-pager {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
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
  border-radius: var(--erp-radius-pill, 999px);
  background: var(--erp-level-overdue, #dc2626);
  color: #fff;
  font-size: 11px;
  line-height: 1;
  flex-shrink: 0;
}
.unread-hints {
  display: inline-flex;
  align-items: center;
  gap: 0;
  color: var(--erp-level-overdue, #dc2626);
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
  white-space: nowrap;
}
.cover-unread-hints {
  margin: 0 0 4px;
  color: var(--erp-level-overdue, #dc2626);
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
.tabs-tools :deep(.search-capsule) {
  flex-shrink: 0;
}
.cover-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
  padding: 4px 2px 12px;
}
.split.open .cover-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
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
  box-shadow: var(--erp-shadow-md, 0 4px 14px rgba(15, 23, 42, 0.06));
}
.cover-card.selected {
  border-color: var(--erp-accent);
  background: var(--erp-accent-softer, #f1f8f6);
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
  border-radius: var(--erp-radius-pill, 999px);
  background: var(--erp-level-overdue, #dc2626);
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
.sort-dir-select {
  width: 100px;
}
.group-by-customer-switch {
  flex-shrink: 0;
}
.group-by-customer-switch :deep(.el-switch__label) {
  color: var(--erp-muted, #64748b);
  font-size: 13px;
}
.group-by-customer-switch :deep(.el-switch__label.is-active) {
  color: var(--erp-text, #0f172a);
}
:deep(.customer-group-start td) {
  border-top: 3px solid #334155 !important;
}
:deep(tr.border-tone-overdue > td) {
  background: #fff1f1;
}
:deep(tr.border-tone-due_soon > td) {
  background: #fff6ea;
}
:deep(tr.border-tone-early_ship > td) {
  background: #eef8ee;
}
:deep(.stage-tone-order .el-tag),
.cover-card.stage-tone-order {
  --stage-tone: #64748b;
}
:deep(.stage-tone-purchase .el-tag),
.cover-card.stage-tone-purchase {
  --stage-tone: #2563eb;
}
:deep(.stage-tone-warehouse .el-tag),
.cover-card.stage-tone-warehouse {
  --stage-tone: #7c3aed;
}
:deep(.stage-tone-production .el-tag),
.cover-card.stage-tone-production {
  --stage-tone: #d97706;
}
:deep(.stage-tone-shipping .el-tag),
.cover-card.stage-tone-shipping {
  --stage-tone: #0f766e;
}
:deep(.stage-tone-done .el-tag),
.cover-card.stage-tone-done {
  --stage-tone: #16a34a;
}
:deep(tr.stage-tone-order td:nth-child(1)),
:deep(tr.stage-tone-purchase td:nth-child(1)),
:deep(tr.stage-tone-warehouse td:nth-child(1)),
:deep(tr.stage-tone-production td:nth-child(1)),
:deep(tr.stage-tone-shipping td:nth-child(1)),
:deep(tr.stage-tone-done td:nth-child(1)) {
  box-shadow: inset 4px 0 0 var(--stage-tone, transparent);
}
.cover-card.customer-group-start {
  border-top: 3px solid #334155;
}
.cover-card.border-tone-overdue {
  box-shadow: 0 0 0 3px #c62828;
}
.cover-card.border-tone-due_soon {
  box-shadow: 0 0 0 3px #ef6c00;
}
.cover-card.border-tone-early_ship {
  box-shadow: 0 0 0 3px #2e7d32;
}
/* 封面不加阶段左边色条；表格行 stage-tone 侧色与交期粗框仍保留 */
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
  .cover-grid,
  .split.open .cover-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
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
