<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ t('notification.title') }}<small class="page-sub">{{ t('pageSub.notifications') }}</small></h2>
      <el-button @click="markAll">{{ t('notification.markAllRead') }}</el-button>
    </div>
    <div class="panel notif-panel" v-loading="loading">
      <div class="tab-bar notif-tabs">
        <el-radio-group v-model="filter" class="pill-tabs" @change="onFilterChange">
          <el-radio-button value="all">{{ t('notification.tabAll') }}<span v-if="counts.total" class="tab-count">{{ counts.total }}</span></el-radio-button>
          <el-radio-button value="unread">{{ t('notification.tabUnread') }}<span v-if="counts.unread" class="tab-count">{{ counts.unread }}</span></el-radio-button>
        </el-radio-group>
      </div>
      <EmptyState v-if="!loading && items.length === 0" :text="t('notification.empty')" />
      <div
        v-for="n in items"
        :key="n.id"
        class="notif-item"
        :class="{ unread: !n.is_read }"
        @click="open(n)"
      >
        <i class="notif-dot" aria-hidden="true" />
        <div class="notif-body">
          <div class="line">
            <strong class="order-no">{{ n.order_no }}</strong>
            <span class="event-tag">{{ eventLabel(n.event_type) }}</span>
            <span class="meta">{{ stageLabel(n.stage) }} · {{ n.actor_name }}</span>
            <span class="time">{{ formatTime(n.created_at) }}</span>
          </div>
          <div class="summary">{{ n.summary }}</div>
        </div>
      </div>
      <div v-if="pagination.count > 0" class="pager">
        <el-pagination
          v-model:current-page="page"
          background
          layout="total, prev, pager, next"
          :page-size="PAGE_SIZE"
          :total="pagination.count"
          @current-change="onPageChange"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { notificationListApi, notificationReadAllApi, notificationReadApi, notificationUnreadApi } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'
import EmptyState from '@/components/EmptyState.vue'

const PAGE_SIZE = 20

const { t, locale } = useI18n()
const router = useRouter()
const items = ref([])
const page = ref(1)
const loading = ref(false)
const filter = ref('all')
const counts = reactive({ total: 0, unread: 0 })
const pagination = reactive({
  count: 0,
})

function formatTime(v) {
  return formatDateTime(v, locale.value)
}

function stageLabel(s) {
  return t(`order.stages.${s}`)
}

function eventLabel(type) {
  if (type === 'comment') return t('notification.comment')
  if (type === 'advance') return t('notification.advance')
  if (type === 'rollback') return t('notification.rollback')
  if (type === 'mention') return t('notification.mention')
  if (type === 'reply') return t('notification.reply')
  if (type === 'delivery_due') return t('notification.deliveryDue')
  if (type === 'milestone_due') return t('notification.milestoneDue')
  return t('notification.upload')
}

async function load({ page: targetPage } = {}) {
  const nextPage = Number(targetPage) > 0 ? Number(targetPage) : page.value || 1
  loading.value = true
  try {
    const res = await notificationListApi({
      page: nextPage,
      page_size: PAGE_SIZE,
      ...(filter.value === 'unread' ? { unread_only: 1 } : {}),
    })
    const payload = res.data || {}
    items.value = Array.isArray(payload.items) ? payload.items : (Array.isArray(payload) ? payload : [])
    page.value = nextPage
    pagination.count = Number(payload.pagination?.count ?? items.value.length)
  } catch (e) {
    ElMessage.error(e?.message || t('common.loadFailed'))
  } finally {
    loading.value = false
  }
}

async function loadCounts() {
  try {
    const res = await notificationUnreadApi()
    counts.total = Number(res.data?.total || 0)
    counts.unread = Number(res.data?.unread || 0)
  } catch {
    /* 计数失败不影响列表 */
  }
}

function onFilterChange() {
  load({ page: 1 })
}

function onPageChange(next) {
  load({ page: Number(next) || 1 })
}

async function markAll() {
  try {
    await notificationReadAllApi()
    page.value = 1
    await Promise.all([load({ page: 1 }), loadCounts()])
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

async function open(n) {
  await notificationReadApi(n.id)
  router.push({
    name: 'orders',
    query: {
      order: String(n.order),
      stage: n.stage || 'order',
      focusStage: '1',
    },
  })
}

onMounted(() => {
  load({ page: 1 })
  loadCounts()
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.header-row {
  margin-bottom: 16px;
}
.header-row .page-title {
  margin: 0;
}
.notif-panel {
  padding: 0;
  overflow: hidden;
}
.notif-tabs {
  margin: 0;
  padding: 12px 16px;
  border-bottom: 1px solid #eceef3;
}
.tab-count {
  margin-left: 6px;
  font-variant-numeric: tabular-nums;
}
.notif-item {
  display: flex;
  gap: 12px;
  padding: 14px 20px;
  border-bottom: 1px solid #eceef3;
  cursor: pointer;
  transition: background-color 0.15s;
}
.notif-item:hover {
  background: var(--erp-accent-softer);
}
.notif-dot {
  flex-shrink: 0;
  width: 8px;
  height: 8px;
  margin-top: 7px;
  border-radius: 50%;
  background: transparent;
}
.notif-item.unread .notif-dot {
  background: var(--erp-accent);
}
.notif-body {
  flex: 1;
  min-width: 0;
}
.line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
}
.order-no {
  font-weight: 600;
  color: #4a5468;
}
.notif-item.unread .order-no {
  font-weight: 700;
  color: var(--erp-ink);
}
.event-tag {
  padding: 1px 9px;
  border-radius: 999px;
  background: #eceef3;
  color: #4a5468;
  font-size: 12px;
  font-weight: 600;
}
.notif-item.unread .event-tag {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
}
.meta {
  font-size: 12px;
  color: var(--erp-muted);
}
.time {
  margin-left: auto;
  font-size: 12px;
  color: var(--erp-muted);
  font-variant-numeric: tabular-nums;
}
.summary {
  margin-top: 4px;
  color: var(--erp-muted);
  overflow-wrap: anywhere;
}
.notif-item.unread .summary {
  color: var(--erp-ink);
}
.pager {
  padding: 12px 16px;
  display: flex;
  justify-content: flex-end;
}
</style>
