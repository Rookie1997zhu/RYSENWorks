<template>
  <div class="page dashboard-page">
    <DashboardHeader
      :weather="weather"
      :exchange="exchange"
      :as-of="payload.as_of"
      :minimal="auth.isCustomer"
      :can-create="auth.canManageOrders"
      :weather-loading="weatherLoading"
      :exchange-loading="exchangeLoading"
      @create="createOrder"
    />

    <section v-if="!auth.isCustomer" class="workspace-summary" v-loading="workspaceLoading">
      <h2 class="block-title">{{ t('dashboard.workspaceSummary') }}</h2>
      <div class="metric-groups">
        <div
          v-for="group in workspaceMetricGroups"
          :key="group.key"
          class="metric-group"
          :class="group.tone"
        >
          <h4 class="metric-group-title">{{ group.title }}</h4>
          <div class="metric-group-grid">
            <div v-for="item in group.items" :key="item.key" class="metric-group-item">
              <span class="metric-group-label">{{ item.label }}</span>
              <b class="metric-group-value" :class="item.tone">{{ item.value }}<small v-if="item.sub" class="metric-group-sub">{{ item.sub }}</small></b>
            </div>
          </div>
        </div>
      </div>
    </section>

    <div class="metric-grid" v-loading="loading">
      <button
        v-for="card in metricCards"
        :key="card.key"
        type="button"
        class="metric-card"
        :class="[card.tone, { active: activeFilter === card.key, 'is-zero': !Number(card.value) }]"
        @click="setFilter(card.key)"
      >
        <div class="metric-value">{{ card.value }}</div>
        <div class="metric-label">{{ card.label }}</div>
      </button>
    </div>

    <div class="dash-columns">
      <div class="dash-col dash-left">
        <section class="card prio-card">
          <div class="card-head">
            <h2 class="card-title">
              <span>{{ todoSectionTitle }}</span>
              <span v-if="todoSectionCount" class="section-count">{{ todoSectionCount }}</span>
              <el-button v-if="activeFilter !== 'all'" link type="primary" @click="clearFilters">
                {{ t('dashboard.clearFilter') }}
              </el-button>
              <el-button v-if="isApprovalsFilter" link type="primary" @click="router.push({ name: 'approvals' })">
                {{ t('dashboard.openApprovals') }}
              </el-button>
              <el-button
                v-if="isArrivalsOpenFilter || isArrivalsChangedFilter"
                link
                type="primary"
                @click="router.push({ name: 'arrivals', query: { view: 'orders' } })"
              >
                {{ t('dashboard.openArrivals') }}
              </el-button>
              <el-button
                v-if="isNotificationsFilter || isMentionsFilter"
                link
                type="primary"
                @click="router.push({ name: 'notifications' })"
              >
                {{ t('dashboard.openNotifications') }}
              </el-button>
            </h2>
            <div class="card-tools">
              <el-radio-group
                v-if="!isSpecialListFilter"
                v-model="mustSeeMode"
                size="small"
                @change="persistMustSeeMode"
              >
                <el-radio-button value="urgent">{{ t('dashboard.mustSeeUrgent') }}</el-radio-button>
                <el-radio-button value="window">{{ t('dashboard.mustSeeWindow', { days: aheadDays }) }}</el-radio-button>
              </el-radio-group>
              <router-link class="head-link" :to="{ name: 'orders' }">{{ t('dashboard.viewAll') }}</router-link>
            </div>
          </div>

          <template v-if="isApprovalsFilter">
            <el-table
              :data="approvalRows"
              v-loading="approvalLoading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openApproval"
            >
              <el-table-column prop="doc_no" :label="t('approval.docNo')" min-width="160" />
              <el-table-column :label="t('approval.formType')" min-width="140">
                <template #default="{ row }">{{ t(`approval.types.${row.form_type}`) }}</template>
              </el-table-column>
              <el-table-column :label="t('approval.docTitle')" min-width="160" show-overflow-tooltip>
                <template #default="{ row }">{{ approvalDisplayTitle(row) }}</template>
              </el-table-column>
              <el-table-column :label="t('approval.applicant')" min-width="100">
                <template #default="{ row }">
                  {{ row.applicant?.first_name || row.applicant?.username || '—' }}
                </template>
              </el-table-column>
              <el-table-column :label="t('approval.submittedAt')" min-width="150">
                <template #default="{ row }">{{ formatApprovalDate(row.created_at) }}</template>
              </el-table-column>
            </el-table>
            <EmptyState
              v-if="!approvalLoading && !approvalRows.length"
              class="empty-hint"
              :text="t('dashboard.approvalsTodoEmpty')"
            />
          </template>

          <template v-else-if="isArrivalsOpenFilter || isArrivalsChangedFilter">
            <el-table
              :data="arrivalRows"
              v-loading="arrivalLoading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openArrivalRow"
            >
              <el-table-column prop="customer_order_no" :label="t('arrival.customerOrderNo')" min-width="180" />
              <el-table-column :label="t('dashboard.arrivalComplete')" min-width="160">
                <template #default="{ row }">
                  {{ t('arrival.progress', { complete: row.complete || 0, total: row.total || 0 }) }}
                </template>
              </el-table-column>
              <el-table-column :label="t('dashboard.arrivalPartial')" min-width="90">
                <template #default="{ row }">{{ row.partial || 0 }}</template>
              </el-table-column>
              <el-table-column :label="t('dashboard.arrivalPending')" min-width="90">
                <template #default="{ row }">{{ row.pending || 0 }}</template>
              </el-table-column>
              <el-table-column
                v-if="isArrivalsChangedFilter"
                :label="t('dashboard.arrivalChangedCount')"
                min-width="90"
              >
                <template #default="{ row }">{{ row.changed || 0 }}</template>
              </el-table-column>
            </el-table>
            <EmptyState
              v-if="!arrivalLoading && !arrivalRows.length"
              class="empty-hint"
              :text="
                isArrivalsChangedFilter
                  ? t('dashboard.arrivalsChangedEmpty')
                  : t('dashboard.arrivalsOpenEmpty')
              "
            />
          </template>

          <template v-else-if="isNotificationsFilter || isMentionsFilter">
            <el-table
              :data="notificationRows"
              v-loading="notificationLoading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openNotificationRow"
            >
              <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
              <el-table-column :label="t('order.stage')" min-width="100">
                <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
              </el-table-column>
              <el-table-column :label="t('dashboard.todoType')" min-width="120">
                <template #default="{ row }">
                  <span>{{ notificationEventLabel(row.event_type) }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="summary" :label="t('notification.title')" min-width="200" show-overflow-tooltip />
              <el-table-column :label="t('dashboard.uploadedAt')" min-width="150">
                <template #default="{ row }">{{ formatApprovalDate(row.created_at) }}</template>
              </el-table-column>
            </el-table>
            <EmptyState
              v-if="!notificationLoading && !notificationRows.length"
              class="empty-hint"
              :text="isMentionsFilter ? t('dashboard.mentionsEmpty') : t('dashboard.unreadEmpty')"
            />
          </template>


          <template v-else>
            <div class="chip-row">
              <span class="tag red">{{ t('dashboard.chipOverdue', { n: priorityChips.overdue }) }}</span>
              <span class="tag org">{{ t('dashboard.chipToday', { n: priorityChips.today }) }}</span>
              <span class="tag blu">{{ t('dashboard.chipSoon', { n: priorityChips.soon }) }}</span>
              <span class="muted sort-hint">{{ t('dashboard.sortByDelivery') }}</span>
            </div>
            <div v-loading="loading" class="table-wrap">
              <table v-if="priorityRows.length" class="prio-table">
                <thead>
                  <tr>
                    <th>{{ t('dashboard.colProduct') }}</th>
                    <th>{{ t('dashboard.colDelivery') }}</th>
                    <th>{{ t('dashboard.colStage') }}</th>
                    <th>{{ t('dashboard.colStatus') }}</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in priorityRows" :key="row.row_key" @click="openOrder(row)">
                    <td>
                      <div class="prod">
                        <span class="thumb">
                          <el-image v-if="row.cover_image_url" :src="row.cover_image_url" fit="cover" class="thumb-img" lazy />
                          <el-icon v-else><Picture /></el-icon>
                        </span>
                        <div class="prod-text">
                          <strong>{{ row.name || todoDetailLabel(row) }}</strong>
                          <small class="muted">{{ row.order_no }} · {{ row.customer_name || '—' }}</small>
                        </div>
                      </div>
                    </td>
                    <td>{{ shortDate(row.event_date) }}</td>
                    <td>
                      <span v-if="row.source === 'milestone'" class="tag">{{ todoTypeLabel(row) }}</span>
                      <span v-else class="tag" :class="STAGE_TONES[row.current_stage]">{{ stageLabel(row.current_stage) }}</span>
                    </td>
                    <td>
                      <span class="tag" :class="levelTone(row.level)">{{ formatAttentionOffset(t, row.offset_days) }}</span>
                    </td>
                    <td class="chev"><el-icon><ArrowRight /></el-icon></td>
                  </tr>
                </tbody>
              </table>
              <EmptyState v-else-if="!loading" class="empty-hint" :text="t('dashboard.todoEmpty')" />
            </div>
          </template>
        </section>

        <section class="card">
          <div class="card-head">
            <h2 class="card-title">{{ t('dashboard.orderFlow') }}</h2>
            <router-link class="head-link" :to="{ name: 'orders' }">{{ t('dashboard.orderFlowLink') }}</router-link>
          </div>
          <div class="flow-grid" v-loading="loading">
            <button
              v-for="s in flowStages"
              :key="s.stage"
              type="button"
              class="flow-tile"
              @click="openStage(s.stage)"
            >
              <span class="muted flow-label">{{ s.label }}</span>
              <span class="flow-num">{{ s.count }}</span>
              <span class="pg"><i :style="{ width: `${s.pct}%` }"></i></span>
            </button>
          </div>
        </section>
      </div>

      <div class="dash-col dash-right">
        <DeliveryPerformance v-if="workspaceSummary.delivery_performance" :data="workspaceSummary.delivery_performance" />

        <WeekSchedule
          v-loading="scheduleLoading"
          :days="weekDays"
          :selected="selectedDay"
          :others="otherDeliveries"
          @select="selectedDay = $event"
          @open="openOrder"
        />

        <section v-if="!auth.isCustomer" class="card staff-wall" v-loading="staffLoading">
          <div class="card-head">
            <h2 class="card-title">{{ t('dashboard.staffWall') }}</h2>
          </div>
          <EmptyState
            v-if="!staffLoading && !staffItems.length"
            class="empty-hint"
            :text="t('dashboard.staffWallEmpty')"
          />
          <ul v-else class="staff-wall-list">
            <li
              v-for="row in staffItems"
              :key="row.user_id"
              class="staff-wall-item"
              :class="{ 'is-on-leave': row.on_leave }"
            >
              <div class="staff-wall-main">
                <div class="staff-wall-name-row">
                  <strong>{{ row.display_name }}</strong>
                  <el-tag v-if="row.on_leave" size="small" type="warning" effect="dark">
                    {{ row.leave?.form_type === 'sick_leave' ? t('dashboard.onSickLeave') : t('dashboard.onLeave') }}
                  </el-tag>
                </div>
                <span class="staff-wall-balance">
                  {{ t('dashboard.leaveBalanceShort', { remaining: row.leave_remaining ?? '0', total: row.leave_total ?? '0' }) }}
                </span>
                <span class="staff-wall-status">{{ staffStatusText(row) }}</span>
              </div>
              <el-select
                v-if="canEditStaffStatus(row)"
                size="small"
                class="staff-status-select"
                :model-value="row.work_status"
                :disabled="staffSavingId === row.user_id"
                @change="(val) => updateStaffStatus(row, val)"
              >
                <el-option v-for="opt in workStatusOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
              </el-select>
            </li>
          </ul>
        </section>
      </div>
    </div>

    <AmountAnalysis v-if="workspaceSummary.amount_analysis" :data="workspaceSummary.amount_analysis" />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowRight, Picture } from '@element-plus/icons-vue'
import {
  approvalListApi,
  arrivalOrdersApi,
  notificationListApi,
  notificationReadApi,
  notificationUnreadApi,
  orderAttentionApi,
  orderScheduleApi,
  orderWorkspaceSummaryApi,
  workspaceExchangeRateApi,
  workspaceStaffStatusListApi,
  workspaceStaffStatusUpdateApi,
  workspaceWeatherApi,
} from '@/api'
import EmptyState from '@/components/EmptyState.vue'
import AmountAnalysis from '@/components/dashboard/AmountAnalysis.vue'
import DashboardHeader from '@/components/dashboard/DashboardHeader.vue'
import DeliveryPerformance from '@/components/dashboard/DeliveryPerformance.vue'
import WeekSchedule from '@/components/dashboard/WeekSchedule.vue'
import { refreshApprovalTodo, useApprovalTodo } from '@/composables/useApprovalTodo'
import { refreshArrivalUnread, useArrivalUnread } from '@/composables/useArrivalUnread'
import { isAuthHandledError } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import {
  ATTENTION_AHEAD_DAYS,
  attentionLevelFromOffset,
  attentionOffsetDays,
  formatAttentionOffset,
} from '@/utils/attention'

const MILESTONE_KIND_KEYS = {
  confirm_sample: 'confirmSample',
  pre_production_sample: 'preProductionSample',
  bulk_sample: 'bulkSample',
  checkpoint: 'checkpoint',
  other: 'other',
}

const MUST_SEE_MODE_KEY = 'dashboard.mustSeeMode'
const SPECIAL_FILTERS = new Set([
  'approvals_todo',
  'arrivals_open',
  'arrivals_changed',
  'notifications_unread',
  'notifications_mention',
])
const FLOW_STAGES = ['order', 'purchase', 'warehouse', 'production', 'shipping']
const STAGE_TONES = {
  purchase: 'blu',
  warehouse: 'org',
  production: 'pur',
  shipping: 'grn',
}
const WEEKDAY_KEYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const { todoCount } = useApprovalTodo()
const { unreadCount: arrivalUnread } = useArrivalUnread()

function toastLoadError(e, fallbackKey = 'common.loadFailed') {
  if (isAuthHandledError(e)) return
  ElMessage.error(e?.message || t(fallbackKey))
}

const APPROVAL_DEFAULT_TITLES = {
  leave: '休假申请书',
  sick_leave: '病假申请书',
  expense: '费用支出审批单',
}

function loadMustSeeMode() {
  try {
    const raw = localStorage.getItem(MUST_SEE_MODE_KEY)
    if (raw === 'urgent' || raw === 'window') return raw
  } catch {
    /* ignore */
  }
  return 'window'
}

const mustSeeMode = ref(loadMustSeeMode())
const aheadDays = ref(ATTENTION_AHEAD_DAYS)

function persistMustSeeMode() {
  try {
    localStorage.setItem(MUST_SEE_MODE_KEY, mustSeeMode.value)
  } catch {
    /* ignore */
  }
}

function stageLabel(stage) {
  if (!stage) return ''
  return t(`order.stages.${stage}`)
}

function milestoneLabel(row) {
  const key = MILESTONE_KIND_KEYS[row?.kind]
  const kindText = key ? t(`order.milestones.kinds.${key}`) : (row?.kind || '')
  const title = (row?.title || '').trim()
  if (title) return `${kindText} · ${title}`
  return kindText
}

function todoTypeLabel(row) {
  if (row.source === 'milestone') return t('dashboard.todoTypeMilestone')
  return t('dashboard.todoTypeDelivery')
}

function todoDetailLabel(row) {
  if (row.source === 'milestone') return milestoneLabel(row)
  return row.current_stage_label || stageLabel(row.current_stage) || '—'
}

function scheduleItemTypeLabel(item) {
  if (item.source === 'milestone') return t('dashboard.todoTypeMilestone')
  return t('dashboard.todoTypeDelivery')
}

function scheduleItemTitle(item) {
  const no = String(item?.order_no || '').trim()
  const name = String(item?.name || '').trim()
  if (no && name) return `${no} ${name}`
  return no || name || '—'
}

function formatLeaveRange(leave) {
  if (!leave?.start_date) return ''
  const start = String(leave.start_date).slice(5).replace('-', '/')
  const end = leave.end_date
    ? String(leave.end_date).slice(5).replace('-', '/')
    : start
  return start === end ? start : `${start}～${end}`
}

function staffStatusText(row) {
  const used = t('dashboard.usedLeaveDays', { days: row.used_leave_days ?? '0' })
  if (row.on_leave && row.leave) {
    const range = formatLeaveRange(row.leave)
    return range ? `${range} · ${used}` : used
  }
  const statusLabel = t(`dashboard.workStatus.${row.work_status || 'on_site'}`)
  const note = String(row.work_note || '').trim()
  const base = note ? `${statusLabel} · ${note}` : statusLabel
  return `${base} · ${used}`
}

function canEditStaffStatus(row) {
  if (!row?.user_id) return false
  if (auth.isAdmin) return true
  return Number(auth.user?.id) === Number(row.user_id)
}

function formatRatio(done, total) {
  const d = Number(done) || 0
  const n = Number(total) || 0
  if (n <= 0) return String(d)
  return `${d}/${n}`
}

function formatRate(rate) {
  if (rate == null || rate === '') return '—'
  return `${rate}%`
}

function formatDate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function addDays(date, days) {
  const next = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  next.setDate(next.getDate() + days)
  return next
}

const loading = ref(false)
const workspaceLoading = ref(false)
const weatherLoading = ref(false)
const staffLoading = ref(false)
const staffSavingId = ref(null)
const exchangeLoading = ref(false)
const scheduleLoading = ref(false)
const workspaceSummary = reactive({
  as_of: '',
  week_start: '',
  week_end: '',
  overview: {},
  shipping: {},
  materials: {},
  production_qc: {},
  approvals: null,
  delivery_performance: null,
  amount_analysis: null,
})
const weather = reactive({
  as_of: '',
  weekday: '',
  city: '',
  available: false,
  temperature_c: null,
  weather_code: null,
  weather_label: null,
  humidity_pct: null,
  temp_min_c: null,
  temp_max_c: null,
  forecast: [],
})
const exchange = reactive({ available: false })
const staffItems = ref([])

const workStatusOptions = computed(() => [
  { value: 'on_site', label: t('dashboard.workStatus.on_site') },
  { value: 'remote', label: t('dashboard.workStatus.remote') },
  { value: 'travel', label: t('dashboard.workStatus.travel') },
  { value: 'other', label: t('dashboard.workStatus.other') },
])

const approvalLoading = ref(false)
const arrivalLoading = ref(false)
const notificationLoading = ref(false)
const scheduleOrders = ref([])
const selectedDay = ref('')
const approvalRows = ref([])
const arrivalRows = ref([])
const notificationRows = ref([])
const arrivalOpenCount = ref(0)
const unreadCount = ref(0)
const mentionUnreadCount = ref(0)
const replyUnreadCount = ref(0)
const activeFilter = ref('all')
const isApprovalsFilter = computed(() => activeFilter.value === 'approvals_todo')
const isArrivalsOpenFilter = computed(() => activeFilter.value === 'arrivals_open')
const isArrivalsChangedFilter = computed(() => activeFilter.value === 'arrivals_changed')
const isNotificationsFilter = computed(() => activeFilter.value === 'notifications_unread')
const isMentionsFilter = computed(() => activeFilter.value === 'notifications_mention')
const isSpecialListFilter = computed(() => SPECIAL_FILTERS.has(activeFilter.value))
const mentionReplyCount = computed(
  () => (mentionUnreadCount.value || 0) + (replyUnreadCount.value || 0),
)

const payload = reactive({
  as_of: '',
  summary: {},
  stage_backlog: [],
  delivery: [],
  milestone: [],
})

const todoSectionTitle = computed(() => {
  if (isApprovalsFilter.value) return t('dashboard.approvalsTodoSection')
  if (isArrivalsOpenFilter.value) return t('dashboard.arrivalsOpenSection')
  if (isArrivalsChangedFilter.value) return t('dashboard.arrivalsChangedSection')
  if (isMentionsFilter.value) return t('dashboard.mentionsSection')
  if (isNotificationsFilter.value) return t('dashboard.unreadSection')
  return t('dashboard.priorityOrders')
})

const todoSectionCount = computed(() => {
  if (isApprovalsFilter.value) return approvalRows.value.length
  if (isArrivalsOpenFilter.value || isArrivalsChangedFilter.value) return arrivalRows.value.length
  if (isNotificationsFilter.value || isMentionsFilter.value) return notificationRows.value.length
  return filteredTodos.value.length
})

const mergedTodos = computed(() => {
  const deliveryRows = (payload.delivery || []).map((row) => ({
    ...row,
    source: 'delivery',
    row_key: `delivery-${row.order_id}`,
    event_date: row.delivery_date,
    sortKey: row.offset_days,
  }))
  const milestoneRows = (payload.milestone || []).map((row) => ({
    ...row,
    source: 'milestone',
    row_key: `milestone-${row.milestone_id}`,
    event_date: row.date,
    sortKey: row.offset_days,
    name: row.name || '',
    customer_name: row.customer_name || '',
  }))
  return deliveryRows.concat(milestoneRows).sort((a, b) => {
    if (a.sortKey !== b.sortKey) return a.sortKey - b.sortKey
    return String(a.order_no || '').localeCompare(String(b.order_no || ''))
  })
})

const filteredTodos = computed(() => {
  let rows = mergedTodos.value
  const filter = activeFilter.value
  if (filter === 'must_see') {
    if (mustSeeMode.value === 'window') {
      rows = rows.filter((row) =>
        row.level === 'overdue' || row.level === 'today' || row.level === 'soon',
      )
    } else {
      rows = rows.filter((row) => {
        if (row.source === 'delivery') return row.level === 'overdue' || row.level === 'today'
        return row.level === 'overdue'
      })
    }
  } else if (filter === 'delivery_overdue') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'overdue')
  } else if (filter === 'delivery_today') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'today')
  } else if (filter === 'delivery_soon') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'soon')
  } else if (filter === 'milestone_overdue') {
    rows = rows.filter((row) => row.source === 'milestone' && row.level === 'overdue')
  } else if (filter === 'milestone_soon') {
    rows = rows.filter((row) => row.source === 'milestone' && row.level === 'soon')
  }
  return rows
})

const workspaceMetricGroups = computed(() => {
  const o = workspaceSummary.overview || {}
  const ship = workspaceSummary.shipping || {}
  const mat = workspaceSummary.materials || {}
  const pq = workspaceSummary.production_qc || {}
  const groups = [
    {
      key: 'overview',
      tone: 'tone-overview',
      title: t('dashboard.groupOverview'),
      items: [
        {
          key: 'total_active',
          label: t('dashboard.metricTotalActive'),
          value: o.total_active ?? 0,
        },
        {
          key: 'week_orders',
          label: t('dashboard.metricWeekOrders'),
          value: o.week_order_count ?? 0,
        },
        // 后端只给管理员和采购返回金额，没返回就不显示
        ...(o.week_order_amount !== undefined
          ? [
              {
                key: 'week_amount',
                label: t('dashboard.metricWeekAmount'),
                value: o.week_order_amount,
              },
            ]
          : []),
        {
          key: 'purchase_complete',
          label: t('dashboard.metricPurchaseComplete'),
          value: o.purchase_complete_count ?? 0,
          sub: formatRate(o.purchase_complete_rate),
        },
        {
          key: 'warehouse_complete',
          label: t('dashboard.metricWarehouseComplete'),
          value: o.warehouse_complete_count ?? 0,
          sub: formatRate(o.warehouse_complete_rate),
        },
      ],
    },
    {
      key: 'shipping',
      tone: 'tone-shipping',
      title: t('dashboard.groupShipping'),
      items: [
        {
          key: 'ship_overdue',
          label: t('dashboard.metricDeliveryOverdue'),
          value: ship.overdue ?? 0,
          tone: ship.overdue ? 'danger' : '',
        },
        {
          key: 'ship_today',
          label: t('dashboard.metricDeliveryToday'),
          value: ship.today ?? 0,
        },
        {
          key: 'ship_soon',
          label: t('dashboard.metricDeliverySoon', { days: ship.ahead_days || 7 }),
          value: ship.soon ?? 0,
          tone: ship.soon ? 'warn' : '',
        },
        {
          key: 'ship_total',
          label: t('dashboard.metricShippingTotal'),
          value: ship.total ?? 0,
        },
      ],
    },
    {
      key: 'materials',
      tone: 'tone-materials',
      title: t('dashboard.groupMaterials'),
      items: [
        {
          key: 'mat_purchase',
          label: t('dashboard.metricPurchaseComplete'),
          value: formatRatio(mat.purchase_complete, mat.purchase_total),
        },
        {
          key: 'mat_warehouse',
          label: t('dashboard.metricWarehouseInbound'),
          value: formatRatio(mat.warehouse_complete, mat.warehouse_linked_total),
        },
        {
          key: 'mat_partial',
          label: t('dashboard.metricPartialInbound'),
          value: formatRatio(mat.partial_count, mat.partial_open_total),
        },
        {
          key: 'mat_updates',
          label: t('dashboard.metricArrivalsChanged'),
          value: mat.arrival_updates ?? 0,
        },
      ],
    },
    {
      key: 'production_qc',
      tone: 'tone-production',
      title: t('dashboard.groupProductionQc'),
      items: [
        {
          key: 'qc_incoming',
          label: t('dashboard.metricIncomingQc'),
          value: formatRatio(pq.incoming_qc_done, pq.incoming_qc_total),
        },
        {
          key: 'qc_finished',
          label: t('dashboard.metricFinishedQc'),
          value: formatRatio(pq.finished_qc_done, pq.finished_qc_total),
        },
        {
          key: 'prod_in',
          label: t('dashboard.metricProductionInProgress'),
          value: pq.production_in_progress ?? 0,
        },
        {
          key: 'prod_done',
          label: t('dashboard.metricProductionComplete'),
          value: pq.production_complete ?? 0,
        },
      ],
    },
  ]
  if (auth.isAdmin && workspaceSummary.approvals) {
    const ap = workspaceSummary.approvals
    groups.push({
      key: 'approvals',
      tone: 'tone-approvals',
      title: t('dashboard.groupApprovals'),
      items: [
        { key: 'ap_leave', label: t('dashboard.metricLeave'), value: ap.leave ?? 0 },
        { key: 'ap_todo', label: t('dashboard.metricApprovalsTodo'), value: ap.todo ?? 0 },
        { key: 'ap_done', label: t('dashboard.metricApprovalsDone'), value: ap.done ?? 0 },
      ],
    })
  }
  return groups
})

const metricCards = computed(() => {
  const s = payload.summary || {}
  const urgentMustSee =
    (s.delivery_overdue || 0) + (s.delivery_today || 0) + (s.milestone_overdue || 0)
  const windowMustSee =
    urgentMustSee + (s.delivery_soon || 0) + (s.milestone_soon || 0)
  const mustSee = mustSeeMode.value === 'window' ? windowMustSee : urgentMustSee
  const cards = [
    {
      key: 'must_see',
      value: mustSee,
      label: t('dashboard.metricMustSee'),
      tone: 'tone-must',
    },
  ]
  if (auth.isAdmin) {
    cards.push({
      key: 'approvals_todo',
      value: todoCount.value || 0,
      label: t('dashboard.metricApprovalsTodo'),
      tone: 'tone-approval',
    })
  }
  if (!auth.isCustomer) {
    cards.push({
      key: 'arrivals_open',
      value: arrivalOpenCount.value || 0,
      label: t('dashboard.metricArrivalsOpen'),
      tone: 'tone-warn',
    })
    cards.push({
      key: 'arrivals_changed',
      value: arrivalUnread.value || 0,
      label: t('dashboard.metricArrivalsChanged'),
      tone: 'tone-warn',
    })
  }
  cards.push({
    key: 'notifications_mention',
    value: mentionReplyCount.value || 0,
    label: t('dashboard.metricMentions'),
    tone: 'tone-must',
  })
  cards.push({
    key: 'notifications_unread',
    value: unreadCount.value || 0,
    label: t('dashboard.metricUnread'),
    tone: 'tone-info',
  })
  cards.push(
    {
      key: 'delivery_overdue',
      value: s.delivery_overdue || 0,
      label: t('dashboard.metricDeliveryOverdue'),
      tone: 'tone-danger',
    },
    {
      key: 'delivery_today',
      value: s.delivery_today || 0,
      label: t('dashboard.metricDeliveryToday'),
      tone: 'tone-warn',
    },
    {
      key: 'delivery_soon',
      value: s.delivery_soon || 0,
      label: t('dashboard.metricDeliverySoon', { days: aheadDays.value }),
      tone: 'tone-info',
    },
    {
      key: 'milestone_overdue',
      value: s.milestone_overdue || 0,
      label: t('dashboard.metricMilestoneOverdue'),
      tone: 'tone-danger',
    },
    {
      key: 'milestone_soon',
      value: s.milestone_soon || 0,
      label: t('dashboard.metricMilestoneSoon'),
      tone: 'tone-info',
    },
  )
  return cards
})

function setFilter(key) {
  if (!auth.isAdmin && key === 'approvals_todo') return
  if (auth.isCustomer && (key === 'arrivals_open' || key === 'arrivals_changed')) return
  const next = activeFilter.value === key ? 'all' : key
  activeFilter.value = next
  if (next === 'approvals_todo') loadApprovalsTodo()
  if (next === 'arrivals_open') loadArrivalsOpen({ withList: true })
  if (next === 'arrivals_changed') loadArrivalsChanged({ withList: true })
  if (next === 'notifications_unread') loadNotificationsUnread({ withList: true })
  if (next === 'notifications_mention') loadNotificationsMention({ withList: true })
}

// 订单流程：跳到订单管理，按该阶段列出全部订单（数量和卡片上的数字一致）
function openStage(stage) {
  router.push({ name: 'orders', query: { phase: stage } })
}

function clearFilters() {
  activeFilter.value = 'all'
}

function approvalDisplayTitle(row) {
  if (!row?.title || APPROVAL_DEFAULT_TITLES[row.form_type] === row.title) {
    return t(`approval.types.${row.form_type}`)
  }
  return row.title
}

function formatApprovalDate(value) {
  return value ? String(value).replace('T', ' ').slice(0, 16) : ''
}

async function loadApprovalsTodo() {
  if (!auth.isAdmin) return
  approvalLoading.value = true
  try {
    const res = await approvalListApi({
      scope: 'todo',
      page: 1,
      page_size: 20,
      ordering: '-created_at',
    })
    approvalRows.value = res.data?.items || []
  } catch (e) {
    approvalRows.value = []
    toastLoadError(e)
  } finally {
    approvalLoading.value = false
  }
}

function openApproval(row) {
  if (!row?.id) return
  router.push({ name: 'approval-detail', params: { id: row.id } })
}

async function loadArrivalsOpen({ withList = false } = {}) {
  if (auth.isCustomer) return
  arrivalLoading.value = true
  try {
    const res = await arrivalOrdersApi({
      bucket: 'open',
      page: 1,
      page_size: withList || activeFilter.value === 'arrivals_open' ? 20 : 1,
    })
    const data = res.data || {}
    arrivalOpenCount.value = data.pagination?.count || 0
    if (withList || activeFilter.value === 'arrivals_open') {
      arrivalRows.value = data.items || []
    }
  } catch (e) {
    arrivalOpenCount.value = 0
    if (withList || activeFilter.value === 'arrivals_open') arrivalRows.value = []
    toastLoadError(e)
  } finally {
    arrivalLoading.value = false
  }
}

async function loadArrivalsChanged({ withList = false } = {}) {
  if (auth.isCustomer) return
  if (!(withList || activeFilter.value === 'arrivals_changed')) return
  arrivalLoading.value = true
  try {
    const res = await arrivalOrdersApi({
      changed: '1',
      page: 1,
      page_size: 20,
    })
    arrivalRows.value = res.data?.items || []
  } catch (e) {
    arrivalRows.value = []
    toastLoadError(e)
  } finally {
    arrivalLoading.value = false
  }
}

async function loadUnreadCount() {
  try {
    const res = await notificationUnreadApi()
    const data = res.data || {}
    unreadCount.value = data.unread || 0
    mentionUnreadCount.value = data.mention_unread || 0
    replyUnreadCount.value = data.reply_unread || 0
  } catch {
    unreadCount.value = 0
    mentionUnreadCount.value = 0
    replyUnreadCount.value = 0
  }
}

async function loadNotificationRows(params) {
  notificationLoading.value = true
  try {
    await loadUnreadCount()
    const res = await notificationListApi({
      unread_only: 1,
      page: 1,
      page_size: 20,
      ...params,
    })
    notificationRows.value = res.data?.items || []
  } catch (e) {
    notificationRows.value = []
    toastLoadError(e)
  } finally {
    notificationLoading.value = false
  }
}

async function loadNotificationsUnread({ withList = false } = {}) {
  if (!withList && activeFilter.value !== 'notifications_unread') {
    await loadUnreadCount()
    return
  }
  await loadNotificationRows({})
}

async function loadNotificationsMention({ withList = false } = {}) {
  if (!withList && activeFilter.value !== 'notifications_mention') {
    await loadUnreadCount()
    return
  }
  await loadNotificationRows({ event_types: 'mention,reply' })
}

function openArrivalRow(row) {
  if (row?.order_id) {
    router.push({ name: 'orders', query: { order: String(row.order_id) } })
    return
  }
  router.push({ name: 'arrivals' })
}

function notificationEventLabel(type) {
  if (type === 'comment') return t('notification.comment')
  if (type === 'advance') return t('notification.advance')
  if (type === 'rollback') return t('notification.rollback')
  if (type === 'mention') return t('notification.mention')
  if (type === 'reply') return t('notification.reply')
  if (type === 'delivery_due') return t('notification.deliveryDue')
  if (type === 'milestone_due') return t('notification.milestoneDue')
  if (type === 'upload') return t('notification.upload')
  return type || '—'
}

async function openNotificationRow(row) {
  if (!row?.id) return
  try {
    await notificationReadApi(row.id)
  } catch {
    /* still navigate */
  }
  router.push({
    name: 'orders',
    query: {
      order: String(row.order),
      stage: row.stage || 'order',
      focusStage: '1',
    },
  })
  unreadCount.value = Math.max(0, (unreadCount.value || 0) - 1)
  if (row.event_type === 'mention') {
    mentionUnreadCount.value = Math.max(0, (mentionUnreadCount.value || 0) - 1)
  }
  if (row.event_type === 'reply') {
    replyUnreadCount.value = Math.max(0, (replyUnreadCount.value || 0) - 1)
  }
  notificationRows.value = notificationRows.value.filter((item) => item.id !== row.id)
}

async function load() {
  loading.value = true
  try {
    const res = await orderAttentionApi({
      limit: 50,
    })
    const data = res.data || {}
    payload.as_of = data.as_of || ''
    payload.summary = data.summary || {}
    payload.stage_backlog = data.stage_backlog || []
    payload.delivery = data.delivery || []
    payload.milestone = data.milestone || []
    if (data.ahead_days != null) aheadDays.value = Number(data.ahead_days) || ATTENTION_AHEAD_DAYS
  } catch (e) {
    toastLoadError(e)
  } finally {
    loading.value = false
  }
}

async function loadWorkspaceSummary() {
  if (auth.isCustomer) return
  workspaceLoading.value = true
  try {
    const res = await orderWorkspaceSummaryApi()
    const data = res.data || {}
    workspaceSummary.as_of = data.as_of || ''
    workspaceSummary.week_start = data.week_start || ''
    workspaceSummary.week_end = data.week_end || ''
    workspaceSummary.overview = data.overview || {}
    workspaceSummary.shipping = data.shipping || {}
    workspaceSummary.materials = data.materials || {}
    workspaceSummary.production_qc = data.production_qc || {}
    workspaceSummary.approvals = data.approvals || null
    workspaceSummary.delivery_performance = data.delivery_performance || null
    workspaceSummary.amount_analysis = data.amount_analysis || null
  } catch (e) {
    toastLoadError(e)
  } finally {
    workspaceLoading.value = false
  }
}

async function loadWeather() {
  if (auth.isCustomer) return
  weatherLoading.value = true
  try {
    const res = await workspaceWeatherApi()
    const data = res.data || {}
    weather.as_of = data.as_of || ''
    weather.weekday = data.weekday || ''
    weather.city = data.city || ''
    weather.available = Boolean(data.available)
    weather.temperature_c = data.temperature_c ?? null
    weather.weather_code = data.weather_code ?? null
    weather.weather_label = data.weather_label || null
    weather.humidity_pct = data.humidity_pct ?? null
    weather.temp_min_c = data.temp_min_c ?? null
    weather.temp_max_c = data.temp_max_c ?? null
    weather.forecast = Array.isArray(data.forecast) ? data.forecast : []
  } catch (e) {
    weather.available = false
    toastLoadError(e)
  } finally {
    weatherLoading.value = false
  }
}

async function loadStaffWall() {
  if (auth.isCustomer) return
  staffLoading.value = true
  try {
    const res = await workspaceStaffStatusListApi()
    const data = res.data || {}
    staffItems.value = Array.isArray(data.items) ? data.items : []
  } catch (e) {
    staffItems.value = []
    toastLoadError(e)
  } finally {
    staffLoading.value = false
  }
}

async function updateStaffStatus(row, status) {
  if (!canEditStaffStatus(row) || !status) return
  staffSavingId.value = row.user_id
  try {
    await workspaceStaffStatusUpdateApi(row.user_id, {
      status,
      note: row.work_note || '',
    })
    row.work_status = status
    ElMessage.success(t('common.saved'))
  } catch (e) {
    toastLoadError(e, 'common.saveFailed')
  } finally {
    staffSavingId.value = null
  }
}

async function loadExchange() {
  if (auth.isCustomer) return
  exchangeLoading.value = true
  try {
    const res = await workspaceExchangeRateApi()
    Object.assign(exchange, { available: false }, res.data || {})
  } catch {
    // 汇率只是参考信息，取不到不打扰用户
    exchange.available = false
  } finally {
    exchangeLoading.value = false
  }
}

function weekBounds() {
  const today = new Date()
  const monday = addDays(today, -((today.getDay() + 6) % 7))
  return { today: formatDate(today), monday, sunday: addDays(monday, 6) }
}

async function loadSchedule() {
  scheduleLoading.value = true
  try {
    const { today, monday, sunday } = weekBounds()
    const res = await orderScheduleApi({ from: formatDate(monday), to: formatDate(sunday) })
    scheduleOrders.value = Array.isArray(res.data) ? res.data : []
    if (!selectedDay.value) selectedDay.value = today
  } catch {
    scheduleOrders.value = []
  } finally {
    scheduleLoading.value = false
  }
}

function refreshAll() {
  const tasks = [
    load(),
    loadWorkspaceSummary(),
    loadWeather(),
    loadExchange(),
    loadStaffWall(),
    loadSchedule(),
    loadUnreadCount(),
  ]
  if (!auth.isCustomer) {
    tasks.push(refreshArrivalUnread())
    tasks.push(loadArrivalsOpen({ withList: activeFilter.value === 'arrivals_open' }))
    if (activeFilter.value === 'arrivals_changed') {
      tasks.push(loadArrivalsChanged({ withList: true }))
    }
  }
  if (auth.isAdmin) {
    tasks.push(refreshApprovalTodo())
    if (activeFilter.value === 'approvals_todo') tasks.push(loadApprovalsTodo())
  }
  if (activeFilter.value === 'notifications_unread') {
    tasks.push(loadNotificationsUnread({ withList: true }))
  }
  if (activeFilter.value === 'notifications_mention') {
    tasks.push(loadNotificationsMention({ withList: true }))
  }
  return Promise.all(tasks)
}

function openOrder(row) {
  if (!row?.order_id) return
  router.push({ name: 'orders', query: { order: String(row.order_id) } })
}

onMounted(refreshAll)

const orderCovers = computed(() => {
  const map = new Map()
  for (const row of payload.delivery || []) {
    if (row.cover_image_url) map.set(row.order_id, row.cover_image_url)
  }
  return map
})

function levelTone(level) {
  return level === 'soon' ? 'org' : 'red'
}

function shortDate(iso) {
  return iso ? String(iso).slice(5).replace('-', '/') : ''
}

function offsetTag(offset) {
  const level = attentionLevelFromOffset(offset, aheadDays.value)
  return level ? { text: formatAttentionOffset(t, offset), level } : null
}

// 优先处理订单：默认只看交期订单（按交货日期升序）；选了节点类筛选才混入节点
const priorityRows = computed(() => {
  if (activeFilter.value === 'all') return filteredTodos.value.filter((row) => row.source === 'delivery')
  return filteredTodos.value
})

const priorityChips = computed(() => {
  const s = payload.summary || {}
  return {
    overdue: s.delivery_overdue || 0,
    today: s.delivery_today || 0,
    soon: s.delivery_soon || 0,
  }
})

const flowStages = computed(() => {
  const counts = new Map((payload.stage_backlog || []).map((row) => [row.stage, row.count]))
  const total = FLOW_STAGES.reduce((sum, stage) => sum + (counts.get(stage) || 0), 0)
  return FLOW_STAGES.map((stage) => {
    const count = counts.get(stage) || 0
    return { stage, label: stageLabel(stage), count, pct: total ? Math.round((count / total) * 100) : 0 }
  })
})

const weekDays = computed(() => {
  const { today, monday } = weekBounds()
  const days = []
  for (let i = 0; i < 7; i += 1) {
    const date = formatDate(addDays(monday, i))
    days.push({ date, day: Number(date.slice(8)), weekday: WEEKDAY_KEYS[i], isToday: date === today, items: [] })
  }
  const byDate = new Map(days.map((d) => [d.date, d]))
  for (const order of scheduleOrders.value) {
    const base = {
      order_id: order.id,
      cover: orderCovers.value.get(order.id) || '',
      sub: `${order.order_no} · ${order.customer_name || '—'}`,
    }
    const dueDay = byDate.get(order.delivery_date)
    if (dueDay) {
      dueDay.items.push({
        ...base,
        key: `d-${order.id}`,
        title: order.name || order.order_no,
        tag: offsetTag(attentionOffsetDays(order.delivery_date, today)),
      })
    }
    for (const m of order.milestones || []) {
      const day = byDate.get(m.date)
      if (!day) continue
      day.items.push({
        ...base,
        key: `m-${m.id || `${order.id}-${m.date}`}`,
        title: milestoneLabel(m),
        tag: offsetTag(attentionOffsetDays(m.date, today)),
      })
    }
  }
  return days
})

// 其他交期：未处理的节点（确认样、产前样等），按日期升序
const otherDeliveries = computed(() =>
  (payload.milestone || [])
    .slice()
    .sort((a, b) => a.offset_days - b.offset_days)
    .slice(0, 6)
    .map((row) => ({
      key: `om-${row.milestone_id}`,
      order_id: row.order_id,
      title: `${milestoneLabel(row)} · ${row.order_no}`,
      tag: offsetTag(row.offset_days) || { text: formatAttentionOffset(t, row.offset_days), level: 'soon' },
    })),
)

function createOrder() {
  router.push({ name: 'orders', query: { create: '1' } })
}
</script>

<style scoped>
.dashboard-page {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.block-title {
  margin: 0 0 12px;
  font-size: 17px;
  font-weight: 800;
}
.card {
  background: #fff;
  border: 1px solid #e2e8e9;
  border-radius: 12px;
  box-shadow: 0 5px 20px rgba(19, 43, 49, 0.05);
  min-width: 0;
}
.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 15px 19px;
  border-bottom: 1px solid #e2e8e9;
}
.card-title {
  margin: 0;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 17px;
  font-weight: 800;
  letter-spacing: -0.3px;
}
.card-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.head-link {
  font-size: 13px;
  font-weight: 700;
  color: var(--erp-accent, #007e73);
  text-decoration: none;
}
.section-count {
  padding: 1px 9px;
  border-radius: 999px;
  background: #eceef3;
  font-size: 12px;
  font-weight: 600;
  color: #4a5468;
}
.workspace-summary {
  margin: 0;
}
.metric-groups {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 14px;
  align-items: stretch;
}
.metric-group {
  border: 1px solid #e2e8e9;
  border-radius: 12px;
  padding: 15px 17px;
  background: #fff;
  box-shadow: 0 5px 20px rgba(19, 43, 49, 0.05);
  min-width: 0;
}
.metric-group-title {
  margin: 0 0 13px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 800;
  color: #1b2b32;
}
.metric-group-title::before {
  content: '';
  width: 9px;
  height: 9px;
  border-radius: 3px;
  background: var(--group-dot, var(--erp-accent));
}
.metric-group-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 13px 10px;
}
.metric-group-item {
  min-width: 0;
}
.metric-group-label {
  display: block;
  font-size: 12px;
  line-height: 1.3;
  color: #5f7178;
  white-space: nowrap;
}
.metric-group-value {
  display: block;
  margin-top: 5px;
  font-size: 21px;
  font-weight: 800;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
  color: #1b2b32;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.metric-group-value.danger {
  color: #a52e41;
}
.metric-group-value.warn {
  color: #85500f;
}
.metric-group-sub {
  margin-left: 6px;
  font-size: 12px;
  font-weight: 500;
  color: #5f7178;
}
.metric-group.tone-overview {
  --group-dot: #2f7f71;
}
.metric-group.tone-shipping {
  --group-dot: #c9606c;
}
.metric-group.tone-materials {
  --group-dot: #d98a3d;
}
.metric-group.tone-production {
  --group-dot: #6f7fd0;
}
.metric-group.tone-approvals {
  --group-dot: #7d9299;
}
/* 计数条：一行显示，窄屏可横向滚动 */
.metric-grid {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(84px, 1fr);
  overflow-x: auto;
  background: #fff;
  border: 1px solid #e2e8e9;
  border-radius: 12px;
  box-shadow: 0 5px 20px rgba(19, 43, 49, 0.05);
}
.metric-card {
  border: 0;
  background: transparent;
  padding: 13px 6px;
  min-width: 0;
  text-align: center;
  font: inherit;
  cursor: pointer;
  --metric-tone: #0f5e54;
  box-shadow: inset 0 -2px 0 transparent;
  transition: background 0.15s ease, box-shadow 0.15s ease;
}
.metric-card + .metric-card {
  border-left: 1px solid #edf1f2;
}
.metric-card:hover {
  background: var(--erp-accent-softer, #f1f8f6);
}
.metric-card.active {
  background: var(--erp-accent-soft, #e0f1ed);
  box-shadow: inset 0 -2px 0 var(--erp-accent);
}
.metric-value {
  font-size: 22px;
  font-weight: 800;
  line-height: 1.25;
  font-variant-numeric: tabular-nums;
  color: var(--metric-tone);
}
.metric-label {
  margin-top: 4px;
  font-size: 12px;
  white-space: nowrap;
  color: #5f7178;
}
.tone-must,
.tone-danger {
  --metric-tone: #a52e41;
}
.tone-warn {
  --metric-tone: #b5561c;
}
.metric-card.is-zero {
  --metric-tone: #9aa9ae;
}
.dash-columns {
  display: flex;
  flex-wrap: wrap;
  gap: 17px;
  align-items: flex-start;
}
.dash-col {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 17px;
}
.dash-left {
  flex: 1.75 1 520px;
}
.dash-right {
  flex: 1 1 300px;
}
.chip-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
}
.sort-hint {
  margin-left: auto;
  font-size: 12px;
}
.tag {
  display: inline-block;
  border-radius: 5px;
  background: #e9eff1;
  color: #4d6067;
  padding: 4px 7px;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}
.tag.red {
  background: #fce8eb;
  color: #a52e41;
}
.tag.org {
  background: #fff1da;
  color: #85500f;
}
.tag.grn {
  background: #e0f3eb;
  color: #136a52;
}
.tag.blu {
  background: #e6effb;
  color: #2a5f9f;
}
.tag.pur {
  background: #eee8f8;
  color: #6546a0;
}
.table-wrap {
  max-height: 560px;
  overflow: auto;
}
.prio-table {
  width: 100%;
  min-width: 520px;
  border-collapse: collapse;
  font-size: 14px;
  white-space: nowrap;
  text-align: left;
}
.prio-table th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: #f8fafb;
  color: #5f7178;
  font-size: 12px;
  font-weight: 700;
  padding: 12px 14px;
  border-bottom: 1px solid #e2e8e9;
}
.prio-table td {
  padding: 12px 14px;
  border-bottom: 1px solid #edf1f2;
}
.prio-table tbody tr {
  cursor: pointer;
}
.prio-table tbody tr:hover {
  background: #f6faf9;
}
.prod {
  display: flex;
  align-items: center;
  gap: 12px;
}
.thumb {
  width: 44px;
  height: 44px;
  border-radius: 9px;
  background: #eef3f2;
  border: 1px solid #e2e8e9;
  display: grid;
  place-items: center;
  color: #7d9299;
  flex: none;
  overflow: hidden;
}
.thumb-img {
  width: 100%;
  height: 100%;
}
.prod-text {
  min-width: 0;
}
.prod-text strong {
  display: block;
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: 700;
}
.prod-text small {
  display: block;
  margin-top: 4px;
  font-size: 12px;
}
.chev {
  color: #7d9299;
  text-align: right;
}
.flow-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: 10px;
  padding: 16px 19px;
}
.flow-tile {
  font: inherit;
  text-align: left;
  border: 1px solid #e2e8e9;
  border-radius: 10px;
  padding: 12px;
  background: #fff;
  cursor: pointer;
}
.flow-tile:hover,
.flow-tile.active {
  border-color: var(--erp-accent);
  background: var(--erp-accent-softer, #f1f8f6);
}
.flow-label {
  display: block;
  font-size: 12px;
}
.flow-num {
  display: block;
  font-size: 22px;
  font-weight: 800;
  margin: 6px 0 10px;
}
.pg {
  display: block;
  height: 6px;
  border-radius: 99px;
  background: #e5ecec;
  overflow: hidden;
}
.pg i {
  display: block;
  height: 100%;
  border-radius: 99px;
  background: var(--erp-accent, #007e73);
}
.staff-wall .card-head {
  margin-bottom: 12px;
}
.staff-wall-list {
  list-style: none;
  margin: 0;
  padding: 0 19px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 320px;
  overflow: auto;
}
.staff-wall-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid transparent;
}
.staff-wall-item.is-on-leave {
  background: #fff7ed;
  border-color: #fdba74;
}
.staff-wall-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.staff-wall-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.staff-wall-main strong {
  font-size: 14px;
  color: #0f172a;
}
.staff-wall-balance {
  font-size: 15px;
  font-weight: 700;
  line-height: 1.2;
  color: #0f172a;
}
.staff-wall-item.is-on-leave .staff-wall-balance {
  color: #c2410c;
}
.staff-wall-status {
  font-size: 12px;
  line-height: 1.4;
  color: #64748b;
}
.staff-status-select {
  width: 100%;
}
.empty-hint {
  margin: 8px 19px 14px;
  font-size: 13px;
}
.prio-card :deep(.el-table) {
  --el-table-header-bg-color: #f8fafb;
}
@media (max-width: 900px) {
  .metric-groups {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 560px) {
  .metric-groups {
    grid-template-columns: 1fr;
  }
}
</style>
