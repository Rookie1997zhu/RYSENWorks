<template>
  <div class="page console-page">
    <div class="toolbar">
      <el-radio-group v-model="days" size="small" @change="reloadAll">
        <el-radio-button v-for="option in RANGE_OPTIONS" :key="option" :value="option">
          {{ t('console.analytics.rangeDays', { n: option }) }}
        </el-radio-button>
      </el-radio-group>
      <el-button size="small" :loading="overviewLoading" @click="reloadAll">{{ t('common.refresh') }}</el-button>
    </div>

    <section class="stat-grid" v-loading="overviewLoading">
      <div v-for="card in statCards" :key="card.key" class="stat-card" :class="card.tone">
        <span class="stat-label">{{ t(`console.analytics.stat.${card.key}`) }}</span>
        <span class="stat-value">{{ card.today }}</span>
        <span class="stat-sub">{{ t('console.analytics.rangeTotal', { n: days }) }} {{ card.total }}</span>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">{{ t('console.analytics.trend') }}</h3>
        <el-radio-group v-model="trendMetric" size="small">
          <el-radio-button v-for="metric in TREND_METRICS" :key="metric" :value="metric">
            {{ t(`console.analytics.stat.${metric}`) }}
          </el-radio-button>
        </el-radio-group>
      </div>
      <div class="trend">
        <div v-for="point in trendPoints" :key="point.date" class="trend-col">
          <span class="trend-num">{{ point.label }}</span>
          <div class="trend-bar-wrap">
            <div class="trend-bar" :style="{ height: `${point.ratio * 100}%` }" />
          </div>
          <span class="trend-date">{{ point.date.slice(5) }}</span>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">{{ t('console.analytics.ranking') }}</h3>
      </div>
      <el-tabs v-model="dimension" @tab-change="loadRanking">
        <el-tab-pane
          v-for="dim in DIMENSIONS"
          :key="dim"
          :name="dim"
          :label="t(`console.analytics.dimension.${dim}`)"
        />
      </el-tabs>
      <div class="table-scroll">
        <el-table :data="rankingItems" v-loading="rankingLoading" size="small" :empty-text="t('console.common.noData')">
          <el-table-column type="index" width="50" />
          <el-table-column v-if="dimension === 'cold'" :label="t('console.analytics.col.kind')" width="90">
            <template #default="{ row }">{{ t(`console.analytics.coldKind.${row.kind}`) }}</template>
          </el-table-column>
          <el-table-column :label="t(`console.analytics.dimension.${dimension}`)" min-width="260">
            <template #default="{ row }">{{ rankingLabel(row) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.count')" prop="count" width="110" sortable />
          <el-table-column
            v-if="showUserCount"
            :label="t('console.analytics.col.userCount')"
            prop="user_count"
            width="110"
            sortable
          />
          <el-table-column
            v-if="showErrorCount"
            :label="t('console.analytics.col.errorCount')"
            prop="error_count"
            width="110"
            sortable
          />
          <el-table-column
            v-if="showDuration"
            :label="t(dimension === 'page' ? 'console.analytics.col.avgStay' : 'console.analytics.col.avgDuration')"
            prop="avg_duration_ms"
            width="130"
            sortable
          >
            <template #default="{ row }">{{ formatDuration(row.avg_duration_ms) }}</template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.analytics.stagesTitle') }}</h3>
      <p class="muted">{{ t('console.analytics.stagesHint') }}</p>
      <div class="table-scroll">
        <el-table :data="stageRows" v-loading="insightLoading" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.analytics.col.stage')" min-width="100">
            <template #default="{ row }">{{ t(`order.stages.${row.stage}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.completed')" prop="count" width="110" />
          <el-table-column :label="t('console.analytics.col.avgDays')" width="110">
            <template #default="{ row }">{{ formatDays(row.avg_days) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.medianDays')" width="110">
            <template #default="{ row }">{{ formatDays(row.median_days) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.p90Days')" width="110">
            <template #default="{ row }">{{ formatDays(row.p90_days) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.currentCount')" prop="current_count" width="120" />
        </el-table>
      </div>
      <h4 class="sub-title">{{ t('console.analytics.longestCurrent') }}</h4>
      <div class="table-scroll">
        <el-table :data="longestCurrent" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.analytics.col.order')" min-width="140">
            <template #default="{ row }">
              <router-link :to="{ name: 'order-detail', params: { id: row.order_id } }">{{ row.order_no }}</router-link>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.customer')" prop="customer_name" min-width="160" />
          <el-table-column :label="t('console.analytics.col.stage')" width="100">
            <template #default="{ row }">{{ t(`order.stages.${row.stage}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.stayedDays')" prop="days" width="120" />
        </el-table>
      </div>
    </section>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.analytics.usersTitle') }}</h3>
      <div class="table-scroll">
        <el-table
          :data="userRows"
          v-loading="insightLoading"
          size="small"
          :empty-text="t('console.common.noData')"
          :default-sort="{ prop: 'active_days', order: 'ascending' }"
        >
          <el-table-column :label="t('console.analytics.col.user')" min-width="140">
            <template #default="{ row }">{{ row.display_name }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.activeDays')" prop="active_days" width="110" sortable />
          <el-table-column :label="t('console.analytics.col.pageviews')" prop="pageviews" width="110" sortable />
          <el-table-column :label="t('console.analytics.col.actions')" prop="actions" width="110" sortable />
          <el-table-column :label="t('console.analytics.col.lastActive')" min-width="170">
            <template #default="{ row }">{{ row.last_active_at ? formatDateTime(row.last_active_at, locale) : '-' }}</template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.analytics.approvalsTitle') }}</h3>
      <div class="stat-grid compact">
        <div class="stat-card">
          <span class="stat-label">{{ t('console.analytics.pendingCount') }}</span>
          <span class="stat-value">{{ approvalSummary.pending_count }}</span>
        </div>
        <div class="stat-card">
          <span class="stat-label">{{ t('console.analytics.avgDecision') }}</span>
          <span class="stat-value">{{ formatDecision(approvalSummary.avg_decision_seconds) }}</span>
        </div>
        <div class="stat-card">
          <span class="stat-label">{{ t('console.analytics.oldestPending') }}</span>
          <span class="stat-value stat-small">
            {{ approvalSummary.oldest_pending_at ? formatDateTime(approvalSummary.oldest_pending_at, locale) : '-' }}
          </span>
        </div>
      </div>
      <div class="table-scroll">
        <el-table :data="approvalRows" v-loading="insightLoading" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.analytics.col.formType')" min-width="140">
            <template #default="{ row }">{{ t(`approval.types.${row.form_type}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.status')" width="120">
            <template #default="{ row }">{{ t(`approval.statuses.${row.status}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.count')" prop="count" width="100" />
        </el-table>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">{{ t('console.analytics.events') }}</h3>
        <div class="filters">
          <el-select
            v-model="eventFilter.event_type"
            clearable
            size="small"
            style="width: 150px"
            :placeholder="t('console.analytics.eventType')"
            @change="reloadEvents"
          >
            <el-option
              v-for="type in EVENT_TYPES"
              :key="type"
              :value="type"
              :label="t(`console.analytics.type.${type}`)"
            />
          </el-select>
          <el-input
            v-model="eventFilter.search"
            clearable
            size="small"
            style="width: 220px"
            :placeholder="t('console.analytics.eventSearch')"
            @keyup.enter="reloadEvents"
            @clear="reloadEvents"
          />
        </div>
      </div>
      <div class="table-scroll">
        <el-table :data="events" v-loading="eventsLoading" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.analytics.col.time')" width="170">
            <template #default="{ row }">{{ formatDateTime(row.created_at, locale) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.user')" prop="username" width="120" />
          <el-table-column :label="t('console.analytics.eventType')" width="120">
            <template #default="{ row }">{{ t(`console.analytics.type.${row.event_type}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.route')" prop="route" min-width="180" show-overflow-tooltip />
          <el-table-column :label="t('console.analytics.col.target')" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">{{ targetLabel(row) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.status')" prop="status_code" width="80" />
          <el-table-column :label="t('console.analytics.col.duration')" width="100">
            <template #default="{ row }">{{ row.duration_ms == null ? '-' : formatDuration(row.duration_ms) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.client')" width="90">
            <template #default="{ row }">{{ t(`console.analytics.client.${row.client}`) }}</template>
          </el-table-column>
        </el-table>
      </div>
      <el-pagination
        class="pager"
        layout="total, prev, pager, next"
        :total="eventTotal"
        :page-size="EVENT_PAGE_SIZE"
        :current-page="eventPage"
        @current-change="onEventPageChange"
      />
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  consoleAnalyticsApprovalApi,
  consoleAnalyticsEventListApi,
  consoleAnalyticsOrderStageApi,
  consoleAnalyticsOverviewApi,
  consoleAnalyticsRankingApi,
  consoleAnalyticsUserActivityApi,
} from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'
import { ACTION_PATTERNS } from '@/utils/tracker'

const RANGE_OPTIONS = [1, 7, 30, 90]
const TREND_METRICS = ['users', 'pageviews', 'actions', 'searches', 'errors']
const DIMENSIONS = ['page', 'action', 'search', 'api', 'error', 'rage_click', 'user', 'client', 'cold']
const BUSINESS_PAGES = [
  'dashboard',
  'orders',
  'schedule',
  'orders/:id',
  'inventory',
  'notifications',
  'help',
  'profile',
  'customers',
  'approvals',
  'approvals/new/:type',
  'approvals/:id',
]
const ACTION_NAMES = ACTION_PATTERNS.map((row) => row[2])
const EVENT_TYPES = [
  'pageview',
  'page_stay',
  'action',
  'search',
  'api',
  'error',
  'rage_click',
  'server_slow',
  'server_error',
]
const EVENT_PAGE_SIZE = 20

const { t, te, locale } = useI18n()

const days = ref(7)
const overview = ref(null)
const overviewLoading = ref(false)
const trendMetric = ref('pageviews')

const dimension = ref('page')
const rankingItems = ref([])
const rankingLoading = ref(false)
const insightLoading = ref(false)
const stageRows = ref([])
const longestCurrent = ref([])
const userRows = ref([])
const approvalRows = ref([])
const approvalSummary = ref({ pending_count: 0, avg_decision_seconds: null, oldest_pending_at: null })

const eventFilter = reactive({ event_type: '', search: '' })
const events = ref([])
const eventTotal = ref(0)
const eventPage = ref(1)
const eventsLoading = ref(false)

const statCards = computed(() => {
  const today = overview.value?.today || {}
  const totals = overview.value?.totals || {}
  const card = (key, tone = '') => ({ key, tone, today: today[key] ?? 0, total: totals[key] ?? 0 })
  return [
    { ...card('users'), total: overview.value?.range_active_users ?? 0 },
    card('pageviews'),
    {
      key: 'avg_stay_ms',
      tone: '',
      today: formatDuration(today.avg_stay_ms || 0),
      total: formatDuration(totals.avg_stay_ms || 0),
    },
    card('actions'),
    card('searches'),
    card('errors', 'warn'),
    card('api_issues', 'warn'),
    card('server_slow', 'warn'),
    card('server_errors', 'danger'),
    card('rage_clicks', 'warn'),
  ]
})

const trendPoints = computed(() => {
  const trend = overview.value?.trend || []
  const max = Math.max(1, ...trend.map((point) => point[trendMetric.value] || 0))
  return trend.map((point) => {
    const value = point[trendMetric.value] || 0
    return { date: point.date, label: value, ratio: value / max }
  })
})

const showUserCount = computed(() => !['user', 'client', 'cold'].includes(dimension.value))
const showErrorCount = computed(() => ['api', 'user'].includes(dimension.value))
const showDuration = computed(() => ['page', 'api', 'user'].includes(dimension.value))

function formatDuration(ms) {
  if (!ms) return '0s'
  if (ms < 1000) return `${ms}ms`
  const seconds = Math.round(ms / 1000)
  if (seconds < 60) return `${seconds}s`
  return `${Math.floor(seconds / 60)}m${seconds % 60}s`
}

function actionLabel(key) {
  const path = `console.analytics.actionName.${key}`
  return te(path) ? t(path) : key
}

function rankingLabel(row) {
  if (dimension.value === 'user') return row.label || row.key
  if (dimension.value === 'action' || (dimension.value === 'cold' && row.kind === 'action')) return actionLabel(row.key)
  if (dimension.value === 'cold') return pageLabel(row.key)
  if (dimension.value === 'client') return t(`console.analytics.client.${row.key}`)
  return row.key || '-'
}

const PAGE_LABEL_KEYS = {
  dashboard: 'dashboard',
  orders: 'orders',
  schedule: 'schedule',
  'orders/:id': 'orderDetail',
  inventory: 'inventory',
  notifications: 'notifications',
  help: 'help',
  profile: 'profile',
  customers: 'customers',
  approvals: 'approvals',
  'approvals/new/:type': 'approvalNew',
  'approvals/:id': 'approvalDetail',
}

function pageLabel(key) {
  const token = PAGE_LABEL_KEYS[key] || key
  const path = `console.analytics.pageName.${token}`
  return te(path) ? t(path) : key
}

function formatDays(value) {
  return value == null ? '-' : value
}

function formatDecision(seconds) {
  if (seconds == null) return '-'
  if (seconds < 3600) return t('console.analytics.minutes', { n: Math.max(1, Math.round(seconds / 60)) })
  if (seconds < 86400) return t('console.analytics.hours', { n: (seconds / 3600).toFixed(1) })
  return t('console.analytics.days', { n: (seconds / 86400).toFixed(1) })
}

function targetLabel(row) {
  if (row.event_type === 'action') return actionLabel(row.target)
  return row.target || row.meta?.error || '-'
}

function showError(error) {
  ElMessage.error(error?.message || t('common.loadFailed'))
}

async function loadOverview() {
  overviewLoading.value = true
  try {
    const res = await consoleAnalyticsOverviewApi({ days: days.value })
    overview.value = res.data
  } catch (error) {
    showError(error)
  } finally {
    overviewLoading.value = false
  }
}

async function loadRanking() {
  if (dimension.value === 'cold') {
    await loadCold()
    return
  }
  rankingLoading.value = true
  try {
    const res = await consoleAnalyticsRankingApi({ days: days.value, dimension: dimension.value, limit: 50 })
    rankingItems.value = res.data.items
  } catch (error) {
    showError(error)
  } finally {
    rankingLoading.value = false
  }
}

async function loadCold() {
  rankingLoading.value = true
  try {
    const [pages, actions] = await Promise.all([
      consoleAnalyticsRankingApi({ days: days.value, dimension: 'page', limit: 500 }),
      consoleAnalyticsRankingApi({ days: days.value, dimension: 'action', limit: 500 }),
    ])
    const pageMap = new Map((pages.data.items || []).map((item) => [item.key, item.count]))
    const actionMap = new Map((actions.data.items || []).map((item) => [item.key, item.count]))
    const pageRows = BUSINESS_PAGES.map((key) => ({ key, kind: 'page', count: pageMap.get(key) || 0 }))
    const actionRows = ACTION_NAMES.map((key) => ({ key, kind: 'action', count: actionMap.get(key) || 0 }))
    rankingItems.value = [...pageRows, ...actionRows].sort((a, b) => a.count - b.count || String(a.key).localeCompare(String(b.key)))
  } catch (error) {
    showError(error)
  } finally {
    rankingLoading.value = false
  }
}

async function loadInsights() {
  insightLoading.value = true
  try {
    const [stages, users, approvals] = await Promise.all([
      consoleAnalyticsOrderStageApi({ days: days.value }),
      consoleAnalyticsUserActivityApi({ days: days.value }),
      consoleAnalyticsApprovalApi({ days: days.value }),
    ])
    stageRows.value = stages.data.stages || []
    longestCurrent.value = stages.data.longest_current || []
    userRows.value = users.data.items || []
    approvalRows.value = approvals.data.by_type_status || []
    approvalSummary.value = {
      pending_count: approvals.data.pending_count || 0,
      avg_decision_seconds: approvals.data.avg_decision_seconds,
      oldest_pending_at: approvals.data.oldest_pending_at,
    }
  } catch (error) {
    showError(error)
  } finally {
    insightLoading.value = false
  }
}

async function loadEvents() {
  eventsLoading.value = true
  try {
    const res = await consoleAnalyticsEventListApi({
      days: days.value,
      page: eventPage.value,
      page_size: EVENT_PAGE_SIZE,
      event_type: eventFilter.event_type || undefined,
      search: eventFilter.search.trim() || undefined,
    })
    events.value = res.data.items
    eventTotal.value = res.data.pagination.count
  } catch (error) {
    showError(error)
  } finally {
    eventsLoading.value = false
  }
}

function reloadEvents() {
  eventPage.value = 1
  loadEvents()
}

function onEventPageChange(page) {
  eventPage.value = page
  loadEvents()
}

function reloadAll() {
  loadOverview()
  loadRanking()
  loadInsights()
  reloadEvents()
}

onMounted(reloadAll)
</script>

<style scoped>
.console-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px;
}
.stat-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 16px;
  background: #fff;
  border: 1px solid var(--erp-border);
  border-left: 3px solid var(--erp-accent);
  border-radius: var(--erp-radius-md);
}
.stat-card.warn {
  border-left-color: #d97706;
}
.stat-card.danger {
  border-left-color: #dc2626;
}
.stat-label {
  font-size: 12px;
  color: var(--erp-muted);
}
.stat-value {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.stat-small {
  font-size: 14px;
}
.sub-title {
  margin: 14px 0 8px;
  font-size: 13px;
  font-weight: 600;
}
.stat-sub {
  font-size: 12px;
  color: var(--erp-muted);
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.panel-title {
  margin: 0;
  font-size: 15px;
}
.filters {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.trend {
  display: flex;
  align-items: stretch;
  gap: 4px;
  height: 180px;
  overflow-x: auto;
}
.trend-col {
  flex: 1;
  min-width: 18px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}
.trend-num {
  font-size: 11px;
  color: var(--erp-muted);
  font-variant-numeric: tabular-nums;
}
.trend-bar-wrap {
  flex: 1;
  width: 100%;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}
.trend-bar {
  width: 70%;
  max-width: 36px;
  min-height: 2px;
  background: var(--erp-accent);
  border-radius: 3px 3px 0 0;
}
.trend-date {
  font-size: 11px;
  color: var(--erp-muted);
}
.pager {
  margin-top: 12px;
  justify-content: flex-end;
}
</style>
