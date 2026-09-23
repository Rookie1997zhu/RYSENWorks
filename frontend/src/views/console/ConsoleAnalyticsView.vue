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
  consoleAnalyticsEventListApi,
  consoleAnalyticsOverviewApi,
  consoleAnalyticsRankingApi,
} from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

const RANGE_OPTIONS = [1, 7, 30, 90]
const TREND_METRICS = ['users', 'pageviews', 'actions', 'searches', 'errors']
const DIMENSIONS = ['page', 'action', 'search', 'api', 'error', 'rage_click', 'user', 'client']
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

const showUserCount = computed(() => !['user', 'client'].includes(dimension.value))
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
  if (dimension.value === 'action') return actionLabel(row.key)
  if (dimension.value === 'client') return t(`console.analytics.client.${row.key}`)
  return row.key || '-'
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
