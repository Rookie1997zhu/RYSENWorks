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
            <el-tab-pane
              v-for="tab in listTabs"
              :key="tab.name"
              :label="tab.name === query.tab && !loading ? `${tab.label} ${pagination.count}` : tab.label"
              :name="tab.name"
            />
          </el-tabs>
          <div class="view-toggle">
            <button
              type="button"
              class="view-btn"
              :class="{ on: listViewMode === 'table' }"
              @click="setListViewMode('table')"
            >
              <el-icon><List /></el-icon>{{ t('order.viewList') }}
            </button>
            <button
              type="button"
              class="view-btn"
              :class="{ on: listViewMode === 'cover' }"
              @click="setListViewMode('cover')"
            >
              <el-icon><Grid /></el-icon>{{ t('order.viewCover') }}
            </button>
          </div>
        </div>
        <div class="filter-row">
          <SearchCapsule
            v-model="listSearch"
            :placeholder="t('order.listSearchPlaceholder')"
            :button-label="t('common.search')"
            @search="onOrderSearch"
          />
          <select
            v-if="showPhaseFilter"
            class="filter-select"
            :value="phaseValue"
            :aria-label="t('order.filter.stageLabel')"
            @change="onPhaseChange($event.target.value)"
          >
            <option v-for="opt in phaseOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <select
            v-if="showDueFilter"
            v-model="query.due"
            class="filter-select"
            :aria-label="t('order.filter.dueLabel')"
          >
            <option v-for="opt in dueOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <el-switch
            v-model="groupByCustomer"
            class="group-by-customer-switch"
            :active-text="t('order.groupByCustomer')"
            @change="onGroupByCustomerChange"
          />
          <div class="sort-tools">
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
          </div>
        </div>
        <div class="table-scroll" v-loading="loading">
          <el-table
            v-if="listViewMode === 'table'"
            ref="orderTableRef"
            :key="isCompact ? 'compact' : 'full'"
            :data="orders"
            highlight-current-row
            :row-class-name="rowClassName"
            @row-click="selectOrder"
            @sort-change="onSortChange"
            class="order-table"
          >
            <el-table-column
              prop="name"
              sortable="custom"
              :label="t('order.productOrder')"
              :min-width="isCompact ? 180 : 260"
            >
              <template #default="{ row }">
                <div class="product-cell">
                  <div class="thumb" @click.stop="row.cover_image_url ? null : selectOrder(row)">
                    <el-image
                      v-if="row.cover_image_url"
                      :src="row.cover_image_url"
                      :preview-src-list="[row.cover_image_url]"
                      preview-teleported
                      fit="cover"
                      lazy
                    />
                    <el-icon v-else><Picture /></el-icon>
                  </div>
                  <div class="product-text">
                    <strong>{{ row.name || row.order_no }}</strong>
                    <span class="sub">
                      <span v-if="(row.unread_count || 0) > 0" class="unread-badge">
                        {{ row.unread_count > 99 ? '99+' : row.unread_count }}
                      </span>
                      {{ row.order_no }}
                    </span>
                    <span v-if="row.has_unread_mention || row.has_unread_reply" class="unread-hints">
                      <span v-if="row.has_unread_mention">{{ t('order.unreadMentionHint') }}</span>
                      <span v-if="row.has_unread_mention && row.has_unread_reply"> · </span>
                      <span v-if="row.has_unread_reply">{{ t('order.unreadReplyHint') }}</span>
                    </span>
                    <span v-if="row.requirement && !isCompact" class="sub requirement" :title="row.requirement">
                      {{ row.requirement }}
                    </span>
                  </div>
                </div>
              </template>
            </el-table-column>
            <el-table-column
              v-if="!isCompact"
              :label="auth.isCustomer ? t('order.endCustomer') : t('order.customerPair')"
              min-width="170"
            >
              <template #default="{ row }">
                <div class="product-text">
                  <template v-if="!auth.isCustomer">
                    <strong>{{ row.customer_detail?.name || '—' }}</strong>
                    <span class="sub">{{ row.end_customer_detail?.name || '—' }}</span>
                  </template>
                  <strong v-else>{{ row.end_customer_detail?.name || '—' }}</strong>
                </div>
              </template>
            </el-table-column>
            <el-table-column
              v-if="!isCompact"
              prop="delivery_date"
              sortable="custom"
              :label="t('order.deliveryDate')"
              width="125"
            />
            <el-table-column
              v-if="!isCompact"
              prop="current_stage"
              sortable="custom"
              :label="t('order.stage')"
              width="120"
            >
              <template #default="{ row }">
                <span class="erp-pill" :class="`stage-${row.current_stage}`">
                  {{ t(`order.stages.${row.current_stage}`) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column v-if="!isCompact && !auth.isCustomer" :label="t('order.readyRate')" width="170">
              <template #default="{ row }">
                <div v-if="readyRate(row) != null" class="erp-meter" :title="arrivalText(row)">
                  <span class="erp-meter-track">
                    <span
                      class="erp-meter-fill"
                      :class="{ low: readyRate(row) < 80 }"
                      :style="{ width: `${readyRate(row)}%` }"
                    />
                  </span>
                  <b>{{ readyRate(row) }}%</b>
                </div>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
            <el-table-column v-if="!isCompact && showDocColumn" :label="t('order.documents')" width="216">
              <template #default="{ row }">
                <div v-if="docFlags(row).length" class="doc-chips">
                  <span v-for="doc in docFlags(row)" :key="doc.name" class="doc-chip" :class="doc.tone">
                    {{ doc.name }} {{ doc.mark }}
                  </span>
                </div>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
            <el-table-column :label="t('order.deliveryStatus')" :width="isCompact ? 110 : 130">
              <template #default="{ row }">
                <span class="erp-pill" :class="deliveryStatus(row).tone">{{ deliveryStatus(row).text }}</span>
              </template>
            </el-table-column>
            <el-table-column v-if="auth.canEditOrders" width="70" align="right">
              <template #default="{ row }">
                <el-button link type="primary" @click.stop="openEdit(row)">{{ t('order.edit') }}</el-button>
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
                  <strong>{{ row.name || row.order_no }}</strong>
                </p>
                <p class="cover-meta muted">
                  <span>{{ row.order_no }}</span>
                  <template v-if="!auth.isCustomer">
                    <span>·</span>
                    <span>{{ row.customer_detail?.name || '—' }}</span>
                  </template>
                  <template v-if="row.end_customer_detail?.name">
                    <span>·</span>
                    <span>{{ row.end_customer_detail.name }}</span>
                  </template>
                  <span>·</span>
                  <span>{{ row.delivery_date || '—' }}</span>
                </p>
                <div class="cover-tags">
                  <span class="erp-pill" :class="`stage-${row.current_stage}`">
                    {{ t(`order.stages.${row.current_stage}`) }}
                  </span>
                  <span class="erp-pill" :class="deliveryStatus(row).tone">{{ deliveryStatus(row).text }}</span>
                </div>
                <div v-if="!auth.isCustomer && readyRate(row) != null" class="erp-meter" :title="arrivalText(row)">
                  <span class="erp-meter-track">
                    <span
                      class="erp-meter-fill"
                      :class="{ low: readyRate(row) < 80 }"
                      :style="{ width: `${readyRate(row)}%` }"
                    />
                  </span>
                  <b>{{ readyRate(row) }}%</b>
                </div>
                <div v-if="showDocColumn && docFlags(row).length" class="doc-chips cover-docs">
                  <small class="muted">{{ t('order.documents') }}</small>
                  <span v-for="doc in docFlags(row)" :key="doc.name" class="doc-chip" :class="doc.tone">
                    {{ doc.name }} {{ doc.mark }}
                  </span>
                </div>
                <div v-if="auth.canEditOrders" class="cover-actions">
                  <el-button size="small" @click.stop="openEdit(row)">{{ t('order.edit') }}</el-button>
                </div>
              </div>
            </article>
          </div>
        </div>
        <div class="list-pager">
          <span class="muted">
            {{ t('order.pagerSummary', { count: pagination.count, page: listPage, pages: pageCount }) }}
          </span>
          <el-pagination
            v-model:current-page="listPage"
            :page-size="PAGE_SIZE"
            :total="pagination.count"
            layout="prev, pager, next"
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
import { Grid, List, Picture } from '@element-plus/icons-vue'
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
import { formatAttentionOffset } from '@/utils/attention'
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
const TABLE_SORT_COLUMNS = new Set(['name', 'delivery_date', 'current_stage'])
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
    phase: { type: 'enum', values: ['order', 'purchase', 'warehouse', 'production', 'shipping'], default: '' },
    due: { type: 'enum', values: ['attention', 'overdue', 'today', 'week', 'material_short'], default: '' },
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
    orderTableRef.value?.clearSort()
    if (!prop || !order || !TABLE_SORT_COLUMNS.has(prop)) return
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

watch(selectedOrderId, async (id, prev) => {
  // 分栏开合会重建表格，需要补回排序箭头
  if (!id !== !prev) syncTableSortIndicator()
  await nextTick()
  updateSplitHeight()
})

let listQueryReady = false

watch(
  () => [query.q, query.tab, query.sort, query.phase, query.due],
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

const listTabs = computed(() => {
  const tabs = [
    { name: 'active', label: t('order.tabActive') },
    { name: 'ready', label: t('order.tabMaterialReady') },
    { name: 'production_complete', label: t('order.tabProductionComplete') },
    { name: 'done', label: t('order.tabDone') },
  ]
  if (canSeeSampleOrders.value) {
    tabs.push(
      { name: 'sample_active', label: t('order.tabSampleActive') },
      { name: 'sample_done', label: t('order.tabSampleDone') },
    )
  }
  return tabs
})
const isCompact = computed(() => !!selectedOrderId.value)

// 样品单没有生产阶段；已完成页签里交期筛选没有意义
const showPhaseFilter = computed(() => !query.tab.startsWith('sample_'))
const showDueFilter = computed(() => !['done', 'sample_done'].includes(query.tab))
const phaseValue = computed(() => (query.tab === 'done' ? 'done' : query.phase))
const phaseOptions = computed(() => [
  { value: '', label: t('order.filter.allStages') },
  ...['order', 'purchase', 'warehouse', 'production', 'shipping', 'done'].map((value) => ({
    value,
    label: value === 'production' ? t('order.filter.productionQc') : t(`order.stages.${value}`),
  })),
])
const dueOptions = computed(() => {
  const values = ['attention', 'overdue', 'today', 'week']
  if (!auth.isCustomer) values.push('material_short')
  return [
    { value: '', label: t('order.filter.allDue') },
    ...values.map((value) => ({ value, label: t(`order.filter.due.${value}`) })),
  ]
})

// 完成的订单只在“已完成”页签里，所以选“完成”时切换页签
function onPhaseChange(value) {
  if (value === 'done') {
    query.phase = ''
    query.tab = 'done'
    return
  }
  if (query.tab === 'done') query.tab = 'active'
  query.phase = value
}

const showDocColumn = computed(() => ['ordersheet', 'pi', 'bom', 'shipment'].some((code) => auth.can(`${code}.view`)))

/** 四张单据状态：已确认 ✓ / 草稿 / 缺；无查看权限时后端返回 null，样品单不走这些单据 */
const DOC_STATES = {
  done: { mark: () => '✓', tone: 'is-ready' },
  draft: { mark: () => t('order.docDraft'), tone: 'is-draft' },
  missing: { mark: () => t('order.docMissing'), tone: 'is-missing' },
}
function docFlags(row) {
  if (row.order_type === 'sample') return []
  return [
    ['ORDERSHEET', row.ordersheet_state],
    ['PI', row.pi_state],
    ['BOM', row.bom_state],
    [t('order.docShipment'), row.shipment_state],
  ]
    .filter(([, state]) => DOC_STATES[state])
    .map(([name, state]) => ({ name, mark: DOC_STATES[state].mark(), tone: DOC_STATES[state].tone }))
}
const pageCount = computed(() => Math.max(1, Math.ceil(pagination.count / PAGE_SIZE)))

function readyRate(row) {
  const item = arrivalStatusMap.value[row.order_no]
  const total = Number(item?.total || 0)
  if (!total) return null
  const missing = Number(item.partial || 0) + Number(item.pending || 0)
  return Math.round(((total - missing) / total) * 100)
}

function arrivalText(row) {
  const badge = arrivalBadge(row)
  if (!badge) return ''
  return badge.kind === 'ready' ? t('arrival.ready') : t('arrival.short', { count: badge.count })
}

function deliveryStatus(row) {
  if (row.current_stage === 'done') return { tone: 'grn', text: t('order.stages.done') }
  const offset = row.delivery_offset_days
  if (row.order_type === 'sample' || offset == null) return { tone: 'plain', text: '—' }
  let tone = 'plain'
  if (row.border_tone === 'early_ship') tone = 'grn'
  else if (row.border_tone === 'overdue' || offset <= 0) tone = 'red'
  else if (row.border_tone === 'due_soon') tone = 'org'
  return { tone, text: formatAttentionOffset(t, offset) }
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
    if (showPhaseFilter.value && query.tab !== 'done' && query.phase) params.phase = query.phase
    if (showDueFilter.value && query.due) params.due = query.due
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
  const classes = []
  if (row.id === selectedOrderId.value) classes.push('is-selected-row')
  if (isCustomerGroupStart(row, rowIndex)) classes.push('customer-group-start')
  return classes.join(' ')
}

function coverCardClass(row) {
  const index = orders.value.findIndex((item) => item.id === row.id)
  const classes = []
  if (row.id === selectedOrderId.value) classes.push('selected')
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
  // 从工作台点“新建订单”进来：直接打开新建对话框，并把参数清掉，刷新页面不会再弹
  if (route.query.create === '1') {
    const { create: _create, ...rest } = route.query
    router.replace({ query: rest })
    if (auth.canManageOrders) await openCreate()
  }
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
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 20px;
  font-size: 13px;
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
  color: var(--erp-level-overdue, #dc2626);
  font-size: 12px;
  font-weight: 600;
}
.cover-unread-hints {
  margin: 0 0 4px;
  color: var(--erp-level-overdue, #dc2626);
  font-size: 12px;
  font-weight: 600;
}
.list-pane.panel {
  padding: 0;
}
.tabs-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 20px;
  border-bottom: 1px solid var(--erp-border);
}
.order-tabs {
  flex: 1;
  min-width: 0;
}
.order-tabs :deep(.el-tabs__header) {
  margin: 0;
}
.order-tabs :deep(.el-tabs__content),
.order-tabs :deep(.el-tabs__active-bar),
.order-tabs :deep(.el-tabs__nav-wrap::after) {
  display: none;
}
.order-tabs :deep(.el-tabs__item) {
  height: 34px;
  padding: 0 12px !important;
  border-radius: 7px;
  font-size: 13px;
  font-weight: 700;
  color: var(--erp-muted);
}
.order-tabs :deep(.el-tabs__item.is-active) {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
}
.view-toggle {
  display: flex;
  gap: 4px;
}
.view-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--erp-muted);
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.view-btn.on {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
}
.filter-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 20px;
  border-bottom: 1px solid var(--erp-border);
}
.filter-row :deep(.search-capsule) {
  flex: 1 1 220px;
  max-width: 320px;
}
.filter-select {
  flex: 0 1 130px;
  height: 32px;
  padding: 0 8px;
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  background: #fff;
  color: #1b2b32;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.filter-select:focus-visible {
  outline: 3px solid rgba(0, 126, 115, 0.45);
  outline-offset: 1px;
}
.sort-tools {
  display: flex;
  gap: 8px;
  margin-left: auto;
}
.order-table {
  width: 100%;
  cursor: pointer;
}
.order-table :deep(th.el-table__cell:first-child .cell),
.order-table :deep(td.el-table__cell:first-child .cell) {
  padding-left: 20px;
}
.product-cell {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.thumb {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 46px;
  height: 46px;
  flex-shrink: 0;
  overflow: hidden;
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  background: #eef2f2;
  color: #8a9b9f;
  font-size: 18px;
}
.thumb :deep(.el-image) {
  width: 100%;
  height: 100%;
}
.product-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.5;
}
.product-text .sub {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--erp-muted);
  font-size: 12px;
}
.product-text .requirement {
  display: block;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.cover-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
  padding: 16px 20px;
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
.cover-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.doc-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.cover-docs {
  margin-top: 8px;
}
.cover-docs small {
  font-size: 12px;
}
.doc-chip {
  padding: 2px 7px;
  border: 1px solid transparent;
  border-radius: 5px;
  font-size: 12px;
  font-weight: 700;
  line-height: 18px;
  white-space: nowrap;
}
.doc-chip.is-ready {
  background: #e3f3ec;
  color: #0c6b4a;
}
.doc-chip.is-draft {
  background: #fdf0da;
  color: #9a5b00;
}
.doc-chip.is-missing {
  border: 1px dashed #e3a5af;
  background: #fff;
  color: #a52e41;
}
.cover-card.customer-group-start {
  border-top: 3px solid #334155;
}
@media (max-width: 1024px) {
  .split {
    flex-direction: column;
    align-items: stretch;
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
  /* 手机上订单标签单独占一行，视图切换换到下一行 */
  .tabs-row .order-tabs {
    flex: 1 0 100%;
    min-width: 0;
  }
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
