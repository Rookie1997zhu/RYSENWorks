<template>
  <AppPage tab>
    <view class="toolbar">
      <view class="tabs-row">
        <view class="tab" :class="{ active: viewMode === 'week' }" @click="setMode('week')">{{ t('schedule.weekView') }}</view>
        <view class="tab" :class="{ active: viewMode === 'month' }" @click="setMode('month')">{{ t('schedule.monthView') }}</view>
      </view>
      <AppButton variant="text" size="mini" @click="legendOpen = !legendOpen">{{ t('schedule.legend') }}</AppButton>
    </view>

    <view v-if="legendOpen" class="legend">
      <text class="legend-hint">{{ t('schedule.legendHint') }}</text>
      <view class="legend-items">
        <view v-for="key in LEGEND_STAGE_KEYS" :key="key" class="legend-item">
          <view class="legend-swatch" :style="{ backgroundColor: STAGE_COLORS[key] }" />
          <text>{{ stageLabel(key) }}</text>
        </view>
      </view>
    </view>

    <WeekAgenda
      v-if="viewMode === 'week'"
      :days="weekDays"
      :selected-date="selectedDate"
      :week-range-label="weekRangeLabel"
      :today-label="t('schedule.today')"
      @select="onSelectDate"
      @today="goToday"
    />

    <MonthCalendar
      v-else
      :month-label="monthLabel"
      :prev-label="t('schedule.prevMonth')"
      :next-label="t('schedule.nextMonth')"
      :loading-label="t('common.loading')"
      :weekdays="weekdays"
      :cells="calendarCells"
      :selected-date="selectedDate"
      :loading="loading"
      :stage-color-fn="stageColor"
      @prev="prevMonth"
      @next="nextMonth"
      @select="onSelectDate"
    />

    <DayOrderList
      :selected-date="selectedDate"
      :title="t('schedule.dayOrders')"
      :empty-label="t('schedule.emptyDay')"
      :leaves-title="t('schedule.dayLeaves')"
      :leave-kind-label="t('schedule.eventLeave')"
      :range-kind-label="t('schedule.eventRange')"
      :delivery-kind-label="t('schedule.eventDelivery')"
      :delivery-label="t('orderDetail.delivery')"
      :unnamed-label="t('orders.unnamed')"
      :holiday-type-label="holidayTypeLabel"
      :holiday="selectedHoliday"
      :leaves="selectedLeaves"
      :orders="selectedOrders"
      :leave-title-fn="leaveTitle"
      :stage-label-fn="stageLabel"
      :stage-color-fn="stageColor"
      :stage-bg-fn="stageBg"
      @open-order="openOrder"
      @open-leave="openLeave"
    />
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { approvalCalendarApi, holidayListApi, orderScheduleApi } from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import DayOrderList from '../../components/schedule/DayOrderList.vue'
import MonthCalendar from '../../components/schedule/MonthCalendar.vue'
import WeekAgenda from '../../components/schedule/WeekAgenda.vue'
import { setNavTitle, syncTabBarLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { isCustomer } from '../../utils/permissions.js'

const STAGE_COLORS = {
  order: '#0f766e',
  purchase: '#2563eb',
  warehouse: '#d97706',
  production: '#7c3aed',
  shipping: '#db2777',
  done: '#6b7280',
}
const LEGEND_STAGE_KEYS = ['order', 'purchase', 'warehouse', 'production', 'shipping', 'done']

const { t, locale } = useI18n()

const viewMode = ref('week')
const legendOpen = ref(false)
const viewYear = ref(new Date().getFullYear())
const viewMonth = ref(new Date().getMonth())
const selectedDate = ref(formatDate(new Date()))
const loading = ref(false)
const orders = ref([])
const holidays = ref([])
const leaves = ref([])
const monthCache = {}
const holidayCache = {}
const leaveCache = {}
const isCustomerUser = computed(() => isCustomer(getUser()))

const weekdays = computed(() => t('schedule.weekdays').split(','))

const monthLabel = computed(() => {
  const d = new Date(viewYear.value, viewMonth.value, 1)
  try {
    return new Intl.DateTimeFormat(locale.value === 'ko-KR' ? 'ko-KR' : 'zh-CN', {
      year: 'numeric',
      month: 'long',
    }).format(d)
  } catch {
    return `${viewYear.value}-${String(viewMonth.value + 1).padStart(2, '0')}`
  }
})

const weekStart = computed(() => startOfWeek(parseDate(selectedDate.value)))
const weekEnd = computed(() => addDays(weekStart.value, 6))
const weekRangeLabel = computed(() => `${formatDate(weekStart.value)} ~ ${formatDate(weekEnd.value)}`)

const weekDays = computed(() => {
  const today = formatDate(new Date())
  const list = []
  for (let i = 0; i < 7; i += 1) {
    const d = addDays(weekStart.value, i)
    list.push({
      date: formatDate(d),
      day: d.getDate(),
      weekday: weekdays.value[d.getDay()] || '',
      isToday: formatDate(d) === today,
    })
  }
  return list
})

const activeRange = computed(() => {
  if (viewMode.value === 'week') {
    return { from: formatDate(weekStart.value), to: formatDate(weekEnd.value) }
  }
  const first = new Date(viewYear.value, viewMonth.value, 1)
  const last = new Date(viewYear.value, viewMonth.value + 1, 0)
  return { from: formatDate(first), to: formatDate(last) }
})

const dayBuckets = computed(() => buildDayBuckets(orders.value, activeRange.value))

const holidayMap = computed(() => {
  const map = {}
  holidays.value.forEach((item) => {
    map[item.date] = item
  })
  return map
})

const selectedHoliday = computed(() => holidayMap.value[selectedDate.value] || null)
const holidayTypeLabel = computed(() => {
  if (!selectedHoliday.value) return ''
  return selectedHoliday.value.day_type === 'workday'
    ? t('schedule.holidayWorkday')
    : t('schedule.holidayOff')
})

const calendarCells = computed(() => {
  const today = formatDate(new Date())
  return buildMonthCells(viewYear.value, viewMonth.value).map((cell) => {
    const bucket = dayBuckets.value[cell.date] || []
    const stages = [...new Set(bucket.map((item) => item.current_stage).filter(Boolean))]
    return {
      ...cell,
      key: cell.date,
      isToday: cell.date === today,
      dots: stages,
      extraCount: Math.max(stages.length - 3, 0),
      holiday: holidayMap.value[cell.date] || null,
      leaveMarks: leaveMarksOn(cell.date),
    }
  })
})

const selectedOrders = computed(() => dayBuckets.value[selectedDate.value] || [])
const selectedLeaves = computed(() => leavesOn(selectedDate.value))

function leavesOn(date) {
  return leaves.value.filter(
    (item) => item.start_date && item.end_date && date >= item.start_date && date <= item.end_date,
  )
}

function leaveMarksOn(date) {
  const marks = new Set()
  leavesOn(date).forEach((item) => {
    if (item.status === 'pending' || item.status === 'approved') marks.add(item.status)
  })
  return [...marks]
}

function leaveTitle(item) {
  const typeLabel = item.form_type === 'sick_leave' ? t('schedule.leaveTypeSick') : t('schedule.leaveTypeLeave')
  return `${item.applicant_name || ''} · ${typeLabel}`
}

function openLeave(item) {
  if (!item?.id) return
  uni.navigateTo({ url: `/pages/approval-detail/index?id=${item.id}` })
}

function stageColor(stage) {
  return STAGE_COLORS[stage] || '#6b7280'
}

function stageBg(stage) {
  return `${stageColor(stage)}22`
}

function stageLabel(stage) {
  if (!stage) return '-'
  return t(`stages.${stage}`)
}

function formatDate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function parseDate(str) {
  const [y, m, d] = String(str).split('-').map(Number)
  return new Date(y, m - 1, d)
}

function addDays(date, days) {
  const next = new Date(date)
  next.setDate(next.getDate() + days)
  return next
}

function startOfWeek(date) {
  const d = new Date(date)
  const day = d.getDay()
  return addDays(d, -day)
}

function buildMonthCells(year, month) {
  const first = new Date(year, month, 1)
  const last = new Date(year, month + 1, 0)
  const cells = []
  const startPad = first.getDay()
  for (let i = startPad - 1; i >= 0; i -= 1) {
    const date = addDays(first, -i - 1)
    cells.push({ date: formatDate(date), day: date.getDate(), inMonth: false })
  }
  for (let day = 1; day <= last.getDate(); day += 1) {
    const date = new Date(year, month, day)
    cells.push({ date: formatDate(date), day, inMonth: true })
  }
  let padDay = 1
  while (cells.length % 7 !== 0) {
    const date = addDays(last, padDay)
    cells.push({ date: formatDate(date), day: date.getDate(), inMonth: false })
    padDay += 1
  }
  return cells
}

function buildDayBuckets(list, range) {
  const buckets = {}
  list.forEach((order) => {
    const start = order.start_date
    const end = order.delivery_date
    if (!start || !end) return
    let cur = parseDate(start)
    const endDate = parseDate(end)
    while (cur <= endDate) {
      const key = formatDate(cur)
      if (key >= range.from && key <= range.to) {
        if (!buckets[key]) buckets[key] = []
        buckets[key].push(order)
      }
      cur = addDays(cur, 1)
    }
  })
  return buckets
}

function monthsTouching(fromStr, toStr) {
  const result = []
  let cur = new Date(parseDate(fromStr).getFullYear(), parseDate(fromStr).getMonth(), 1)
  const end = parseDate(toStr)
  while (cur <= end) {
    result.push({ year: cur.getFullYear(), month: cur.getMonth() })
    cur = new Date(cur.getFullYear(), cur.getMonth() + 1, 1)
  }
  return result
}

function setMode(mode) {
  if (viewMode.value === mode) return
  viewMode.value = mode
  loadVisible()
}

function onSelectDate(date) {
  selectedDate.value = date
  const d = parseDate(date)
  viewYear.value = d.getFullYear()
  viewMonth.value = d.getMonth()
  if (viewMode.value === 'week') loadVisible()
}

function openOrder(order) {
  uni.navigateTo({ url: `/pages/order-detail/index?id=${order.id}` })
}

function prevMonth() {
  if (viewMonth.value === 0) {
    viewYear.value -= 1
    viewMonth.value = 11
  } else {
    viewMonth.value -= 1
  }
  selectedDate.value = formatDate(new Date(viewYear.value, viewMonth.value, 1))
  loadVisible()
}

function nextMonth() {
  if (viewMonth.value === 11) {
    viewYear.value += 1
    viewMonth.value = 0
  } else {
    viewMonth.value += 1
  }
  selectedDate.value = formatDate(new Date(viewYear.value, viewMonth.value, 1))
  loadVisible()
}

function goToday() {
  const now = new Date()
  viewYear.value = now.getFullYear()
  viewMonth.value = now.getMonth()
  selectedDate.value = formatDate(now)
  loadVisible()
}

async function fetchMonth(year, month) {
  const key = `${year}-${String(month + 1).padStart(2, '0')}`
  const first = new Date(year, month, 1)
  const last = new Date(year, month + 1, 0)
  const from = formatDate(first)
  const to = formatDate(last)
  if (monthCache[key] && holidayCache[key] && (isCustomerUser.value || leaveCache[key])) {
    return {
      orders: monthCache[key],
      holidays: holidayCache[key],
      leaves: isCustomerUser.value ? [] : leaveCache[key] || [],
    }
  }
  const leavePromise = isCustomerUser.value
    ? Promise.resolve({ data: [] })
    : approvalCalendarApi({ from, to })
  const [orderRes, holidayRes, leaveRes] = await Promise.all([
    orderScheduleApi({ from, to }),
    holidayListApi({ from_date: from, to_date: to }),
    leavePromise,
  ])
  const orderRows = orderRes.data || []
  const holidayRows = holidayRes.data || []
  const leaveRows = leaveRes.data || []
  monthCache[key] = orderRows
  holidayCache[key] = holidayRows
  if (!isCustomerUser.value) leaveCache[key] = leaveRows
  return { orders: orderRows, holidays: holidayRows, leaves: leaveRows }
}

async function loadVisible() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  loading.value = true
  try {
    const range = activeRange.value
    const months = monthsTouching(range.from, range.to)
    const packs = await Promise.all(months.map((m) => fetchMonth(m.year, m.month)))
    const orderMap = new Map()
    const holidayMapLocal = new Map()
    const leaveMap = new Map()
    packs.forEach((pack) => {
      pack.orders.forEach((o) => orderMap.set(o.id, o))
      pack.holidays.forEach((h) => holidayMapLocal.set(h.date, h))
      pack.leaves.forEach((l) => leaveMap.set(l.id, l))
    })
    orders.value = [...orderMap.values()]
    holidays.value = [...holidayMapLocal.values()]
    leaves.value = [...leaveMap.values()]
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
  }
}

onShow(() => {
  setNavTitle('nav.schedule')
  syncTabBarLocale()
  loadVisible()
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.toolbar {
  display: flex;
  align-items: center;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-md;
}
.tabs-row {
  flex: 1;
  display: flex;
  background: $rw-paper;
  border-radius: $rw-radius-control;
  overflow: hidden;
}
.tab {
  flex: 1;
  text-align: center;
  padding: 20rpx 0;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.tab.active {
  color: $rw-brand;
  font-weight: 600;
  border-bottom: 4rpx solid $rw-accent;
}
.legend {
  margin-bottom: $rw-space-md;
  padding: $rw-space-lg;
  background: $rw-paper;
  border-radius: $rw-radius-card;
}
.legend-hint {
  display: block;
  font-size: $rw-font-chip;
  color: $rw-muted;
  margin-bottom: $rw-space-sm;
}
.legend-items {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx 20rpx;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 8rpx;
  font-size: $rw-font-chip;
  color: $rw-text;
}
.legend-swatch {
  width: 20rpx;
  height: 20rpx;
  border-radius: 4rpx;
}
</style>
