<template>
  <AppPage>
    <view v-if="bootError" class="pad">
      <PageState
        :title="t('common.loadFailed')"
        :message="bootError"
        :retry-label="t('common.retry')"
        @retry="reload"
      />
    </view>

    <template v-else>
      <view class="metrics">
        <view
          v-for="card in metricCards"
          :key="card.key"
          class="metric"
          :class="[card.tone, { active: activeFilter === card.key }]"
          @click="activeFilter = card.key"
        >
          <text class="metric-value">{{ card.value }}</text>
          <text class="metric-label">{{ card.label }}</text>
        </view>
      </view>

      <view class="section">
        <text class="section-title">{{ t('workbench.todoTitle') }}</text>
        <view v-if="loading && !filteredTodos.length" class="empty">{{ t('common.loading') }}</view>
        <PageState
          v-else-if="!filteredTodos.length"
          :title="t('workbench.todoEmpty')"
          :message="t('workbench.todoEmptyHint')"
        />
        <view
          v-for="row in filteredTodos"
          :key="row.key"
          class="card todo"
          @click="openOrder(row.order_id)"
        >
          <view class="todo-top">
            <text class="todo-no">{{ row.order_no || '—' }}</text>
            <text class="level" :class="row.level">{{ levelLabel(row.level) }}</text>
          </view>
          <text class="todo-name">{{ row.title }}</text>
          <view class="todo-meta">
            <text>{{ row.subtitle }}</text>
            <text>{{ row.date }}</text>
          </view>
        </view>
      </view>

      <view v-if="quickLinks.length" class="section">
        <text class="section-title">{{ t('workbench.quickTitle') }}</text>
        <view class="card">
          <view
            v-for="link in quickLinks"
            :key="link.key"
            class="row clickable"
            @click="link.go()"
          >
            <text class="label">{{ link.label }}</text>
            <view class="entry-side">
              <text v-if="link.badge" class="badge">{{ link.badge }}</text>
              <text class="chevron">></text>
            </view>
          </view>
        </view>
      </view>

      <view class="section">
        <view class="section-head">
          <text class="section-title">{{ t('workbench.scheduleTitle') }}</text>
          <text class="link" @click="goSchedule">{{ t('workbench.moreSchedule') }}</text>
        </view>
        <view v-if="scheduleLoading && !scheduleDays.length" class="empty">{{ t('common.loading') }}</view>
        <PageState
          v-else-if="!scheduleDays.length"
          :title="t('workbench.scheduleEmpty')"
        />
        <view v-for="day in scheduleDays" :key="day.date" class="card day">
          <view class="day-head" @click="toggleDay(day.date)">
            <text class="day-date">{{ day.date }}</text>
            <text class="day-count">{{ t('workbench.dayCount', { count: day.orders.length }) }}</text>
          </view>
          <view v-if="expandedDays[day.date]">
            <view
              v-for="order in day.orders"
              :key="order.id"
              class="day-order"
              @click="openOrder(order.id)"
            >
              <text class="todo-no">{{ order.order_no || '—' }}</text>
              <text class="todo-name">{{ order.name || '—' }}</text>
            </view>
          </view>
        </view>
      </view>
    </template>
  </AppPage>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onLoad, onPullDownRefresh, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  approvalSummaryApi,
  arrivalOrdersApi,
  arrivalUnreadApi,
  notificationUnreadCountApi,
  orderAttentionApi,
  orderScheduleApi,
} from '../../api/index.js'
import AppPage from '../../components/app/AppPage.vue'
import PageState from '../../components/app/PageState.vue'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { isCustomer } from '../../utils/permissions.js'

const { t } = useI18n()

const loading = ref(false)
const scheduleLoading = ref(false)
const bootError = ref('')
const activeFilter = ref('must_see')
const summary = ref({})
const delivery = ref([])
const milestone = ref([])
const approvalTodo = ref(0)
const arrivalOpen = ref(0)
const arrivalChanged = ref(0)
const notifyUnread = ref(0)
const scheduleOrders = ref([])
const expandedDays = reactive({})

const user = computed(() => getUser())
const showStaffBlocks = computed(() => user.value && !isCustomer(user.value))

const mergedTodos = computed(() => {
  const deliveryRows = (delivery.value || []).map((row) => ({
    key: `d-${row.order_id}`,
    source: 'delivery',
    order_id: row.order_id,
    order_no: row.order_no,
    title: row.name || row.order_no || '—',
    subtitle: row.customer_name || row.current_stage_label || '',
    date: row.delivery_date,
    level: row.level,
    sortKey: Number(row.offset_days) || 0,
  }))
  const milestoneRows = (milestone.value || []).map((row) => ({
    key: `m-${row.milestone_id || row.order_id}-${row.date}`,
    source: 'milestone',
    order_id: row.order_id,
    order_no: row.order_no,
    title: row.title || row.kind_label || t('workbench.milestone'),
    subtitle: row.order_no || '',
    date: row.date,
    level: row.level,
    sortKey: Number(row.offset_days) || 0,
  }))
  return deliveryRows.concat(milestoneRows).sort((a, b) => {
    if (a.sortKey !== b.sortKey) return a.sortKey - b.sortKey
    return String(a.order_no || '').localeCompare(String(b.order_no || ''))
  })
})

const filteredTodos = computed(() => {
  const filter = activeFilter.value
  let rows = mergedTodos.value
  if (filter === 'must_see') {
    rows = rows.filter(
      (row) => row.level === 'overdue' || row.level === 'today' || row.level === 'soon',
    )
  } else if (filter === 'delivery_overdue') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'overdue')
  } else if (filter === 'delivery_today') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'today')
  } else if (filter === 'delivery_soon') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'soon')
  }
  return rows.slice(0, 40)
})

const metricCards = computed(() => {
  const s = summary.value || {}
  const mustSee =
    Number(s.delivery_overdue || 0) +
    Number(s.delivery_today || 0) +
    Number(s.delivery_soon || 0) +
    Number(s.milestone_overdue || 0) +
    Number(s.milestone_soon || 0)
  return [
    {
      key: 'must_see',
      value: mustSee,
      label: t('workbench.metricMustSee'),
      tone: 'tone-must',
    },
    {
      key: 'delivery_overdue',
      value: Number(s.delivery_overdue || 0),
      label: t('workbench.metricOverdue'),
      tone: 'tone-danger',
    },
    {
      key: 'delivery_today',
      value: Number(s.delivery_today || 0),
      label: t('workbench.metricToday'),
      tone: 'tone-warn',
    },
    {
      key: 'delivery_soon',
      value: Number(s.delivery_soon || 0),
      label: t('workbench.metricSoon'),
      tone: 'tone-info',
    },
  ]
})

const quickLinks = computed(() => {
  if (!showStaffBlocks.value) return []
  const links = []
  const role = user.value?.role
  if (role === 'admin' || role === 'purchase') {
    links.push({
      key: 'approvals',
      label: t('workbench.linkApprovals'),
      badge: formatBadge(approvalTodo.value),
      go: () => uni.navigateTo({ url: '/pages/approvals/index' }),
    })
  }
  links.push({
    key: 'arrivals',
    label: t('workbench.linkArrivals'),
    badge: formatBadge(Math.max(arrivalOpen.value, arrivalChanged.value)),
    go: () => uni.switchTab({ url: '/pages/arrivals/index' }),
  })
  links.push({
    key: 'notifications',
    label: t('workbench.linkNotifications'),
    badge: formatBadge(notifyUnread.value),
    go: () => uni.navigateTo({ url: '/pages/notifications/index' }),
  })
  return links
})

const scheduleDays = computed(() => {
  const map = {}
  const today = formatDate(new Date())
  for (let i = 0; i < 7; i += 1) {
    const d = addDays(new Date(), i)
    const key = formatDate(d)
    map[key] = { date: key, orders: [] }
  }
  ;(scheduleOrders.value || []).forEach((order) => {
    const start = order.start_date || order.delivery_date
    const end = order.delivery_date || order.start_date
    if (!start || !end) return
    Object.keys(map).forEach((date) => {
      if (date >= start && date <= end) {
        map[date].orders.push(order)
      }
    })
  })
  return Object.values(map).filter((day) => day.orders.length > 0 || day.date === today)
})

function formatBadge(count) {
  const n = Number(count) || 0
  if (n <= 0) return ''
  return n > 99 ? '99+' : String(n)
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

function levelLabel(level) {
  if (level === 'overdue') return t('workbench.levelOverdue')
  if (level === 'today') return t('workbench.levelToday')
  if (level === 'soon') return t('workbench.levelSoon')
  return level || ''
}

function openOrder(orderId) {
  if (!orderId) return
  uni.navigateTo({ url: `/pages/order-detail/index?id=${orderId}` })
}

function goSchedule() {
  uni.switchTab({ url: '/pages/schedule/index' })
}

function toggleDay(date) {
  expandedDays[date] = !expandedDays[date]
}

async function loadAttention() {
  const res = await orderAttentionApi({ limit: 50 })
  const data = res.data || {}
  summary.value = data.summary || {}
  delivery.value = data.delivery || []
  milestone.value = data.milestone || []
}

async function loadQuick() {
  if (!showStaffBlocks.value) return
  const tasks = [
    notificationUnreadCountApi()
      .then((res) => {
        notifyUnread.value = Number(res.data?.unread) || 0
      })
      .catch(() => {
        notifyUnread.value = 0
      }),
    arrivalUnreadApi()
      .then((res) => {
        arrivalChanged.value = Number(res.data?.unread) || 0
      })
      .catch(() => {
        arrivalChanged.value = 0
      }),
    arrivalOrdersApi({ bucket: 'open', page: 1, page_size: 1 })
      .then((res) => {
        const pagination = res.data?.pagination || {}
        arrivalOpen.value = Number(pagination.total_count ?? pagination.count ?? res.data?.count) || 0
      })
      .catch(() => {
        arrivalOpen.value = 0
      }),
  ]
  const role = user.value?.role
  if (role === 'admin' || role === 'purchase') {
    tasks.push(
      approvalSummaryApi()
        .then((res) => {
          approvalTodo.value = Number(res.data?.todo_count) || 0
        })
        .catch(() => {
          approvalTodo.value = 0
        }),
    )
  }
  await Promise.all(tasks)
}

async function loadSchedule() {
  scheduleLoading.value = true
  try {
    const from = formatDate(new Date())
    const to = formatDate(addDays(new Date(), 6))
    const res = await orderScheduleApi({ from, to })
    scheduleOrders.value = Array.isArray(res.data) ? res.data : res.data?.items || []
    const first = scheduleDays.value[0]?.date
    if (first && expandedDays[first] == null) expandedDays[first] = true
  } finally {
    scheduleLoading.value = false
  }
}

async function reload() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (isCustomer(getUser())) {
    uni.showToast({ title: t('common.noPermission'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
    return
  }
  loading.value = true
  bootError.value = ''
  try {
    await Promise.all([loadAttention(), loadQuick(), loadSchedule()])
  } catch (err) {
    bootError.value = err?.message || t('common.loadFailed')
  } finally {
    loading.value = false
    try {
      uni.stopPullDownRefresh()
    } catch {
      /* ignore */
    }
  }
}

onLoad(() => {
  setNavTitle('workbench.title')
  reload()
})

onShow(() => {
  if (!bootError.value) {
    loadQuick().catch(() => {})
  }
})

onPullDownRefresh(() => {
  reload()
})
</script>

<style scoped>
.pad {
  padding: 24rpx;
}
.metrics {
  display: flex;
  gap: 12rpx;
  padding: 20rpx 20rpx 0;
}
.metric {
  flex: 1;
  background: #fff;
  border-radius: 12rpx;
  padding: 18rpx 8rpx;
  text-align: center;
  border: 2rpx solid transparent;
}
.metric.active {
  border-color: #126b62;
}
.metric-value {
  display: block;
  font-size: 34rpx;
  font-weight: 700;
  color: #1a3a4a;
}
.metric-label {
  display: block;
  margin-top: 6rpx;
  font-size: 20rpx;
  color: #667;
}
.tone-must .metric-value { color: #126b62; }
.tone-danger .metric-value { color: #c45c4a; }
.tone-warn .metric-value { color: #a15c07; }
.tone-info .metric-value { color: #2a6f7a; }
.section {
  padding: 20rpx 20rpx 0;
}
.section-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12rpx;
}
.section-title {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 12rpx;
}
.section-head .section-title {
  margin-bottom: 0;
}
.link {
  font-size: 24rpx;
  color: #126b62;
}
.card {
  background: #fff;
  border-radius: 12rpx;
  padding: 20rpx 24rpx;
  margin-bottom: 12rpx;
}
.todo-top,
.todo-meta,
.day-head,
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12rpx;
}
.todo-no {
  font-size: 24rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.todo-name {
  display: block;
  margin-top: 8rpx;
  font-size: 28rpx;
  color: #222;
}
.todo-meta {
  margin-top: 8rpx;
  font-size: 22rpx;
  color: #889;
}
.level {
  font-size: 20rpx;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
  background: #eef2f5;
  color: #667;
}
.level.overdue { background: #fceceb; color: #c45c4a; }
.level.today { background: #fff5df; color: #a15c07; }
.level.soon { background: #e7f3f1; color: #126b62; }
.row {
  padding: 22rpx 0;
  border-bottom: 1px solid #eef2f5;
}
.row:last-child {
  border-bottom: none;
}
.row.clickable:active {
  opacity: 0.75;
}
.label {
  font-size: 28rpx;
  color: #1a3a4a;
}
.entry-side {
  display: flex;
  align-items: center;
  gap: 10rpx;
}
.badge {
  min-width: 36rpx;
  padding: 0 10rpx;
  height: 36rpx;
  line-height: 36rpx;
  text-align: center;
  border-radius: 18rpx;
  background: #c45c4a;
  color: #fff;
  font-size: 20rpx;
}
.chevron {
  color: #889;
  font-size: 28rpx;
}
.day-date {
  font-size: 26rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.day-count {
  font-size: 22rpx;
  color: #889;
}
.day-order {
  padding: 16rpx 0;
  border-top: 1px solid #eef2f5;
}
.empty {
  text-align: center;
  padding: 32rpx;
  color: #889;
  font-size: 26rpx;
}
</style>
