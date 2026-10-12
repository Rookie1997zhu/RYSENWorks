<template>
  <div class="page dashboard-page">
    <div class="header-row">
      <h2 class="page-title">{{ t('dashboard.title') }}</h2>
      <div class="header-tools">
        <el-button @click="router.push({ name: 'schedule' })">{{ t('dashboard.openCalendar') }}</el-button>
        <el-button :loading="loading || otherLoading" @click="refreshAll">{{ t('common.refresh') }}</el-button>
      </div>
    </div>

    <p class="muted as-of" v-if="payload.as_of">{{ t('dashboard.asOf', { date: payload.as_of }) }}</p>

    <div class="metric-grid" v-loading="loading">
      <button
        v-for="card in metricCards"
        :key="card.key"
        type="button"
        class="metric-card"
        :class="card.tone"
        @click="scrollTo(card.anchor)"
      >
        <div class="metric-value">{{ card.value }}</div>
        <div class="metric-label">{{ card.label }}</div>
      </button>
    </div>

    <div v-if="payload.stage_backlog?.length" class="panel backlog-panel">
      <h3 class="section-title">{{ t('dashboard.stageBacklog') }}</h3>
      <div class="backlog-chips">
        <span v-for="row in payload.stage_backlog" :key="row.stage" class="backlog-chip">
          {{ stageLabel(row.stage) }} · {{ row.count }}
        </span>
      </div>
    </div>

    <div ref="deliverySection" class="panel">
      <div class="section-head">
        <h3 class="section-title">{{ t('dashboard.deliverySection') }}</h3>
        <el-button-group class="view-toggle">
          <el-tooltip :content="t('order.viewList')" placement="top">
            <el-button :type="listViewMode === 'table' ? 'primary' : 'default'" @click="setListViewMode('table')">
              <el-icon><List /></el-icon>
            </el-button>
          </el-tooltip>
          <el-tooltip :content="t('order.viewCover')" placement="top">
            <el-button :type="listViewMode === 'cover' ? 'primary' : 'default'" @click="setListViewMode('cover')">
              <el-icon><Grid /></el-icon>
            </el-button>
          </el-tooltip>
        </el-button-group>
      </div>
      <el-table
        v-if="listViewMode === 'table'"
        :data="payload.delivery || []"
        v-loading="loading"
        :empty-text="t('common.emptyDash')"
        highlight-current-row
        style="cursor: pointer"
        @row-click="openOrder"
      >
        <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
        <el-table-column prop="name" :label="t('order.name')" min-width="160" show-overflow-tooltip />
        <el-table-column prop="customer_name" :label="t('order.customer')" min-width="140" show-overflow-tooltip />
        <el-table-column :label="t('order.stage')" min-width="100">
          <template #default="{ row }">
            {{ stageLabel(row.current_stage) }}
          </template>
        </el-table-column>
        <el-table-column prop="delivery_date" :label="t('order.deliveryDate')" min-width="120" />
        <el-table-column :label="t('dashboard.urgency')" min-width="120">
          <template #default="{ row }">
            <span class="level-tag" :class="row.level">{{ formatAttentionOffset(t, row.offset_days) }}</span>
          </template>
        </el-table-column>
      </el-table>
      <div v-else class="cover-grid">
        <article
          v-for="row in payload.delivery || []"
          :key="row.order_id"
          class="cover-card"
          @click="openOrder(row)"
        >
          <div class="cover-media">
            <el-image v-if="row.cover_image_url" :src="row.cover_image_url" fit="cover" class="cover-img" lazy />
            <div v-else class="cover-placeholder">{{ t('order.noCover') }}</div>
          </div>
          <div class="cover-body">
            <p class="cover-title" :title="`${row.order_no} ${row.name || ''}`">
              <strong>{{ row.order_no }}</strong>
              <span v-if="row.name"> · {{ row.name }}</span>
            </p>
            <p class="cover-meta muted">
              <span>{{ row.customer_name || '—' }}</span>
              <span>·</span>
              <span>{{ stageLabel(row.current_stage) || '—' }}</span>
              <span>·</span>
              <span>{{ row.delivery_date || '—' }}</span>
            </p>
            <span class="level-tag" :class="row.level">{{ formatAttentionOffset(t, row.offset_days) }}</span>
          </div>
        </article>
      </div>
      <EmptyState
        v-if="!loading && !(payload.delivery || []).length"
        class="empty-hint"
        :text="t('dashboard.deliveryEmpty')"
      />
    </div>

    <div ref="milestoneSection" class="panel">
      <div class="section-head">
        <h3 class="section-title">{{ t('dashboard.milestoneSection') }}</h3>
        <el-button-group class="view-toggle">
          <el-tooltip :content="t('order.viewList')" placement="top">
            <el-button :type="listViewMode === 'table' ? 'primary' : 'default'" @click="setListViewMode('table')">
              <el-icon><List /></el-icon>
            </el-button>
          </el-tooltip>
          <el-tooltip :content="t('order.viewCover')" placement="top">
            <el-button :type="listViewMode === 'cover' ? 'primary' : 'default'" @click="setListViewMode('cover')">
              <el-icon><Grid /></el-icon>
            </el-button>
          </el-tooltip>
        </el-button-group>
      </div>
      <el-table
        v-if="listViewMode === 'table'"
        :data="payload.milestone || []"
        v-loading="loading"
        :empty-text="t('common.emptyDash')"
        highlight-current-row
        style="cursor: pointer"
        @row-click="openOrder"
      >
        <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
        <el-table-column :label="t('dashboard.milestoneKind')" min-width="140">
          <template #default="{ row }">
            {{ milestoneLabel(row) }}
          </template>
        </el-table-column>
        <el-table-column prop="date" :label="t('dashboard.milestoneDate')" min-width="120" />
        <el-table-column :label="t('dashboard.urgency')" min-width="120">
          <template #default="{ row }">
            <span class="level-tag" :class="row.level">{{ formatAttentionOffset(t, row.offset_days) }}</span>
          </template>
        </el-table-column>
      </el-table>
      <div v-else class="cover-grid">
        <article
          v-for="row in payload.milestone || []"
          :key="row.milestone_id"
          class="cover-card"
          @click="openOrder(row)"
        >
          <div class="cover-media">
            <el-image v-if="row.cover_image_url" :src="row.cover_image_url" fit="cover" class="cover-img" lazy />
            <div v-else class="cover-placeholder">{{ t('order.noCover') }}</div>
          </div>
          <div class="cover-body">
            <p class="cover-title" :title="row.order_no">
              <strong>{{ row.order_no }}</strong>
            </p>
            <p class="cover-meta muted">
              <span>{{ milestoneLabel(row) }}</span>
              <span>·</span>
              <span>{{ row.date || '—' }}</span>
            </p>
            <span class="level-tag" :class="row.level">{{ formatAttentionOffset(t, row.offset_days) }}</span>
          </div>
        </article>
      </div>
      <EmptyState
        v-if="!loading && !(payload.milestone || []).length"
        class="empty-hint"
        :text="t('dashboard.milestoneEmpty')"
      />
    </div>

    <div class="panel">
      <div class="section-head">
        <h3 class="section-title section-title-row">
          <span>{{ t('dashboard.otherDeliverySection') }}</span>
          <span v-if="otherPagination.count" class="section-count">{{ otherPagination.count }}</span>
        </h3>
        <el-button-group class="view-toggle">
          <el-tooltip :content="t('order.viewList')" placement="top">
            <el-button :type="listViewMode === 'table' ? 'primary' : 'default'" @click="setListViewMode('table')">
              <el-icon><List /></el-icon>
            </el-button>
          </el-tooltip>
          <el-tooltip :content="t('order.viewCover')" placement="top">
            <el-button :type="listViewMode === 'cover' ? 'primary' : 'default'" @click="setListViewMode('cover')">
              <el-icon><Grid /></el-icon>
            </el-button>
          </el-tooltip>
        </el-button-group>
      </div>
      <el-table
        v-if="listViewMode === 'table'"
        :data="otherItems"
        v-loading="otherLoading"
        :empty-text="t('common.emptyDash')"
        highlight-current-row
        style="cursor: pointer"
        @row-click="openOrder"
      >
        <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
        <el-table-column prop="name" :label="t('order.name')" min-width="160" show-overflow-tooltip />
        <el-table-column prop="customer_name" :label="t('order.customer')" min-width="140" show-overflow-tooltip />
        <el-table-column :label="t('order.stage')" min-width="100">
          <template #default="{ row }">
            {{ stageLabel(row.current_stage) }}
          </template>
        </el-table-column>
        <el-table-column prop="delivery_date" :label="t('order.deliveryDate')" min-width="120" />
        <el-table-column :label="t('dashboard.urgency')" min-width="120">
          <template #default="{ row }">
            <span class="level-tag soon">{{ formatAttentionOffset(t, row.offset_days) }}</span>
          </template>
        </el-table-column>
      </el-table>
      <div v-else class="cover-grid">
        <article
          v-for="row in otherItems"
          :key="row.order_id"
          class="cover-card"
          @click="openOrder(row)"
        >
          <div class="cover-media">
            <el-image v-if="row.cover_image_url" :src="row.cover_image_url" fit="cover" class="cover-img" lazy />
            <div v-else class="cover-placeholder">{{ t('order.noCover') }}</div>
          </div>
          <div class="cover-body">
            <p class="cover-title" :title="`${row.order_no} ${row.name || ''}`">
              <strong>{{ row.order_no }}</strong>
              <span v-if="row.name"> · {{ row.name }}</span>
            </p>
            <p class="cover-meta muted">
              <span>{{ row.customer_name || '—' }}</span>
              <span>·</span>
              <span>{{ stageLabel(row.current_stage) || '—' }}</span>
              <span>·</span>
              <span>{{ row.delivery_date || '—' }}</span>
            </p>
            <span class="level-tag soon">{{ formatAttentionOffset(t, row.offset_days) }}</span>
          </div>
        </article>
      </div>
      <EmptyState
        v-if="!otherLoading && !otherItems.length"
        class="empty-hint"
        :text="t('dashboard.otherDeliveryEmpty')"
      />
      <div ref="otherSentinel" class="list-sentinel">
        <span v-if="otherLoadingMore" class="muted">{{ t('common.loading') }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { Grid, List } from '@element-plus/icons-vue'
import { orderAttentionApi, orderOtherDeliveryApi } from '@/api'
import EmptyState from '@/components/EmptyState.vue'
import { ATTENTION_AHEAD_DAYS, formatAttentionOffset } from '@/utils/attention'

const MILESTONE_KIND_KEYS = {
  confirm_sample: 'confirmSample',
  pre_production_sample: 'preProductionSample',
  bulk_sample: 'bulkSample',
  checkpoint: 'checkpoint',
  other: 'other',
}

const VIEW_MODE_KEY = 'erp.dashboardAttentionViewMode'

const { t } = useI18n()
const router = useRouter()

function loadViewMode() {
  try {
    const raw = localStorage.getItem(VIEW_MODE_KEY)
    if (raw === 'cover' || raw === 'table') return raw
  } catch {
    /* ignore */
  }
  return 'table'
}

const listViewMode = ref(loadViewMode())

function setListViewMode(mode) {
  if (mode !== 'table' && mode !== 'cover') return
  listViewMode.value = mode
  try {
    localStorage.setItem(VIEW_MODE_KEY, mode)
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
const loading = ref(false)
const otherLoading = ref(false)
const otherLoadingMore = ref(false)
const deliverySection = ref(null)
const milestoneSection = ref(null)
const otherSentinel = ref(null)
const otherItems = ref([])
const otherPagination = reactive({
  page: 1,
  page_size: 20,
  count: 0,
})
let otherRequestId = 0
let otherObserver = null

const hasMoreOther = computed(() => otherItems.value.length < otherPagination.count)
const payload = reactive({
  as_of: '',
  summary: {},
  stage_backlog: [],
  delivery: [],
  milestone: [],
})

const metricCards = computed(() => {
  const s = payload.summary || {}
  return [
    {
      key: 'delivery_overdue',
      value: s.delivery_overdue || 0,
      label: t('dashboard.metricDeliveryOverdue'),
      tone: 'tone-danger',
      anchor: 'delivery',
    },
    {
      key: 'delivery_today',
      value: s.delivery_today || 0,
      label: t('dashboard.metricDeliveryToday'),
      tone: 'tone-warn',
      anchor: 'delivery',
    },
    {
      key: 'delivery_soon',
      value: s.delivery_soon || 0,
      label: t('dashboard.metricDeliverySoon', { days: ATTENTION_AHEAD_DAYS }),
      tone: 'tone-info',
      anchor: 'delivery',
    },
    {
      key: 'milestone_overdue',
      value: s.milestone_overdue || 0,
      label: t('dashboard.metricMilestoneOverdue'),
      tone: 'tone-danger',
      anchor: 'milestone',
    },
    {
      key: 'milestone_soon',
      value: s.milestone_soon || 0,
      label: t('dashboard.metricMilestoneSoon'),
      tone: 'tone-info',
      anchor: 'milestone',
    },
  ]
})

async function load() {
  loading.value = true
  try {
    const res = await orderAttentionApi({
      ahead: ATTENTION_AHEAD_DAYS,
      overdue: 30,
      limit: 50,
    })
    const data = res.data || {}
    payload.as_of = data.as_of || ''
    payload.summary = data.summary || {}
    payload.stage_backlog = data.stage_backlog || []
    payload.delivery = data.delivery || []
    payload.milestone = data.milestone || []
  } catch (e) {
    ElMessage.error(e?.message || t('common.loadFailed'))
  } finally {
    loading.value = false
  }
}

async function loadOtherDelivery({ append = false } = {}) {
  if (append && (otherLoading.value || otherLoadingMore.value || !hasMoreOther.value)) return
  const requestId = ++otherRequestId
  const page = append ? otherPagination.page + 1 : 1
  if (append) otherLoadingMore.value = true
  else otherLoading.value = true
  try {
    const res = await orderOtherDeliveryApi({
      ahead: ATTENTION_AHEAD_DAYS,
      page,
      page_size: otherPagination.page_size,
    })
    if (requestId !== otherRequestId) return
    const data = res.data || {}
    const items = Array.isArray(data.items) ? data.items : []
    const pg = data.pagination || {}
    if (append) {
      const seen = new Set(otherItems.value.map((row) => row.order_id))
      const fresh = items.filter((row) => !seen.has(row.order_id))
      otherItems.value = otherItems.value.concat(fresh)
      otherPagination.page = page
      otherPagination.count = fresh.length ? (pg.count || 0) : otherItems.value.length
    } else {
      otherItems.value = items
      otherPagination.page = 1
      otherPagination.count = pg.count || 0
    }
    otherPagination.page_size = pg.page_size || otherPagination.page_size
  } catch (e) {
    if (requestId !== otherRequestId) return
    ElMessage.error(e?.message || t('common.loadFailed'))
  } finally {
    if (requestId === otherRequestId) {
      otherLoading.value = false
      otherLoadingMore.value = false
      nextTick(() => maybeLoadMoreOther())
    }
  }
}

function maybeLoadMoreOther() {
  const el = otherSentinel.value
  if (!el || otherLoading.value || otherLoadingMore.value || !hasMoreOther.value) return
  const rect = el.getBoundingClientRect()
  if (rect.top <= window.innerHeight + 120) loadOtherDelivery({ append: true })
}

function setupOtherObserver() {
  if (otherObserver) otherObserver.disconnect()
  if (!otherSentinel.value) return
  otherObserver = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        loadOtherDelivery({ append: true })
      }
    },
    { root: null, rootMargin: '120px' },
  )
  otherObserver.observe(otherSentinel.value)
}

function refreshAll() {
  return Promise.all([load(), loadOtherDelivery()])
}

function scrollTo(anchor) {
  const el = anchor === 'milestone' ? milestoneSection.value : deliverySection.value
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function openOrder(row) {
  if (!row?.order_id) return
  router.push({ name: 'orders', query: { order: String(row.order_id) } })
}

onMounted(async () => {
  await refreshAll()
  await nextTick()
  setupOtherObserver()
})

onBeforeUnmount(() => {
  if (otherObserver) otherObserver.disconnect()
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.header-tools {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.as-of {
  margin: 0 0 12px;
  font-size: 13px;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.metric-card {
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: var(--erp-radius-lg, 12px);
  background: #fff;
  padding: 14px 12px;
  text-align: left;
  cursor: pointer;
  transition: box-shadow 0.15s ease, transform 0.15s ease;
}
.metric-card:hover {
  box-shadow: var(--erp-shadow-lg, 0 6px 18px rgba(15, 23, 42, 0.08));
  transform: translateY(-1px);
}
.metric-value {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
  color: #0f172a;
}
.metric-label {
  margin-top: 6px;
  font-size: 13px;
  color: var(--erp-muted, #6b7280);
}
.tone-danger {
  border-color: var(--erp-level-overdue-border, #fecaca);
  background: linear-gradient(180deg, var(--erp-level-overdue-bg, #fff5f5) 0%, #fff 70%);
}
.tone-danger .metric-value {
  color: var(--erp-level-overdue, #dc2626);
}
.tone-warn {
  border-color: var(--erp-level-today-border, #fed7aa);
  background: linear-gradient(180deg, var(--erp-level-today-bg, #fff7ed) 0%, #fff 70%);
}
.tone-warn .metric-value {
  color: var(--erp-level-today, #ea580c);
}
.tone-info {
  border-color: var(--erp-level-soon-border, #bfdbfe);
  background: linear-gradient(180deg, var(--erp-level-soon-bg, #eff6ff) 0%, #fff 70%);
}
.tone-info .metric-value {
  color: var(--erp-level-soon, #2563eb);
}
.panel {
  margin-bottom: 16px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.section-head .section-title {
  margin: 0;
}
.view-toggle :deep(.el-button) {
  padding: 8px 10px;
}
.section-title {
  margin: 0 0 12px;
  font-size: 16px;
  font-weight: 650;
}
.cover-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 14px;
  padding: 4px 2px 12px;
}
.cover-card {
  display: flex;
  flex-direction: column;
  background: #fff;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 12px;
  overflow: hidden;
  cursor: pointer;
}
.cover-card:hover {
  border-color: var(--erp-accent, #0f766e);
  box-shadow: var(--erp-shadow-md, 0 4px 14px rgba(15, 23, 42, 0.06));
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
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cover-meta {
  margin: 0;
  font-size: 12px;
  line-height: 1.4;
}
.section-title-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.section-count {
  font-size: 13px;
  font-weight: 500;
  color: var(--erp-muted, #6b7280);
}
.backlog-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.backlog-chip {
  display: inline-flex;
  padding: 4px 10px;
  border-radius: var(--erp-radius-pill, 999px);
  background: #f1f5f9;
  color: #334155;
  font-size: 13px;
}
.level-tag {
  font-weight: 600;
}
.level-tag.overdue {
  color: var(--erp-level-overdue, #dc2626);
}
.level-tag.today {
  color: var(--erp-level-today, #ea580c);
}
.level-tag.soon {
  color: var(--erp-level-soon, #2563eb);
}
.empty-hint {
  margin-top: 8px;
  font-size: 13px;
}
.list-sentinel {
  min-height: 24px;
  margin-top: 8px;
  text-align: center;
  font-size: 13px;
}
@media (max-width: 1100px) {
  .metric-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 768px) {
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
