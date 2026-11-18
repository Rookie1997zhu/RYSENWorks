<template>
  <view class="page">
    <view class="header">
      <button class="nav-btn" size="mini" @click="prevMonth">{{ t('schedule.prevMonth') }}</button>
      <text class="month-label">{{ monthLabel }}</text>
      <button class="nav-btn" size="mini" @click="nextMonth">{{ t('schedule.nextMonth') }}</button>
    </view>
    <button class="today-btn" size="mini" @click="goToday">{{ t('schedule.today') }}</button>

    <view class="legend">
      <text class="legend-hint">{{ t('schedule.legendHint') }}</text>
      <view class="legend-items">
        <view v-for="key in LEGEND_STAGE_KEYS" :key="key" class="legend-item">
          <view class="legend-swatch" :style="{ backgroundColor: STAGE_COLORS[key] }" />
          <text>{{ stageLabel(key) }}</text>
        </view>
        <view class="legend-item">
          <view class="legend-swatch holiday-off-swatch" />
          <text>{{ t('schedule.holidayOff') }}</text>
        </view>
        <view class="legend-item">
          <view class="legend-swatch holiday-workday-swatch" />
          <text>{{ t('schedule.holidayWorkday') }}</text>
        </view>
        <view v-if="!isCustomerUser" class="legend-item">
          <view class="legend-swatch leave-pending-swatch" />
          <text>{{ t('schedule.leaveLegendPending') }}</text>
        </view>
        <view v-if="!isCustomerUser" class="legend-item">
          <view class="legend-swatch leave-approved-swatch" />
          <text>{{ t('schedule.leaveLegendApproved') }}</text>
        </view>
      </view>
    </view>

    <view class="weekdays">
      <text v-for="(wd, idx) in weekdays" :key="idx" class="weekday">{{ wd }}</text>
    </view>

    <view v-if="loading" class="empty">{{ t('common.loading') }}</view>
    <view v-else class="grid">
      <view
        v-for="cell in calendarCells"
        :key="cell.key"
        class="cell"
        :class="{
          outside: !cell.inMonth,
          today: cell.isToday,
          selected: cell.date === selectedDate,
          'holiday-off': cell.holiday?.day_type === 'off',
          'holiday-workday': cell.holiday?.day_type === 'workday',
        }"
        @click="selectDate(cell.date)"
      >
        <text class="day-num">{{ cell.day }}</text>
        <text v-if="cell.holiday" class="holiday-label">{{ cell.holiday.name }}</text>
        <view v-if="cell.leaveMarks.length" class="leave-marks">
          <view
            v-for="mark in cell.leaveMarks"
            :key="mark"
            class="leave-mark"
            :class="mark"
          />
        </view>
        <view v-if="cell.dots.length" class="dots">
          <view
            v-for="(dot, idx) in cell.dots.slice(0, 3)"
            :key="idx"
            class="dot"
            :style="{ backgroundColor: stageColor(dot) }"
          />
          <text v-if="cell.extraCount > 0" class="dot-more">+{{ cell.extraCount }}</text>
        </view>
      </view>
    </view>

    <view class="day-panel">
      <text class="day-title">{{ t('schedule.dayOrders') }} · {{ selectedDate }}</text>
      <view v-if="selectedHoliday" class="holiday-banner" :class="selectedHoliday.day_type">
        <text class="holiday-banner-type">
          {{ selectedHoliday.day_type === 'workday' ? t('schedule.holidayWorkday') : t('schedule.holidayOff') }}
        </text>
        <text class="holiday-banner-name">{{ selectedHoliday.name }}</text>
      </view>
      <view v-if="selectedLeaves.length" class="leave-list">
        <text class="day-title">{{ t('schedule.dayLeaves') }}</text>
        <view
          v-for="item in selectedLeaves"
          :key="item.id"
          class="leave-row"
          :class="item.status"
          @click="openLeave(item)"
        >
          <text class="leave-title">{{ leaveTitle(item) }}</text>
        </view>
      </view>
      <view v-if="!selectedOrders.length" class="empty">{{ t('schedule.dayEmpty') }}</view>
      <view
        v-for="order in selectedOrders"
        :key="order.id"
        class="order-row"
        @click="openOrder(order)"
      >
        <view class="order-top">
          <text class="order-no">{{ order.order_no }}</text>
          <text class="stage-tag" :style="{ backgroundColor: stageBg(order.current_stage), color: stageColor(order.current_stage) }">
            {{ stageLabel(order.current_stage) }}
          </text>
        </view>
        <text class="order-name">{{ order.name || t('orders.unnamed') }}</text>
        <text class="order-date">{{ t('orderDetail.delivery') }}: {{ order.delivery_date || '-' }}</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { approvalCalendarApi, holidayListApi, orderScheduleApi } from '../../api/index.js'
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

const { t } = useI18n()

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
  return `${viewYear.value}年${viewMonth.value + 1}月`
})

const dayBuckets = computed(() => buildDayBuckets(orders.value, monthRange.value))

const holidayMap = computed(() => {
  const map = {}
  holidays.value.forEach((item) => {
    map[item.date] = item
  })
  return map
})

const selectedHoliday = computed(() => holidayMap.value[selectedDate.value] || null)

const calendarCells = computed(() => {
  const today = formatDate(new Date())
  const cells = buildMonthCells(viewYear.value, viewMonth.value)
  return cells.map((cell) => {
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
  return leaves.value.filter((item) => item.start_date && item.end_date && date >= item.start_date && date <= item.end_date)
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

const monthRange = computed(() => {
  const first = new Date(viewYear.value, viewMonth.value, 1)
  const last = new Date(viewYear.value, viewMonth.value + 1, 0)
  return { from: formatDate(first), to: formatDate(last) }
})

function stageColor(stage) {
  return STAGE_COLORS[stage] || '#6b7280'
}

function stageBg(stage) {
  const color = stageColor(stage)
  return `${color}22`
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

function selectDate(date) {
  selectedDate.value = date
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
  loadMonth()
}

function nextMonth() {
  if (viewMonth.value === 11) {
    viewYear.value += 1
    viewMonth.value = 0
  } else {
    viewMonth.value += 1
  }
  loadMonth()
}

function goToday() {
  const now = new Date()
  viewYear.value = now.getFullYear()
  viewMonth.value = now.getMonth()
  selectedDate.value = formatDate(now)
  loadMonth()
}

async function loadMonth() {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  const key = `${viewYear.value}-${String(viewMonth.value + 1).padStart(2, '0')}`
  const cachedLeaves = isCustomerUser.value ? [] : leaveCache[key]
  if (monthCache[key] && holidayCache[key] && (isCustomerUser.value || cachedLeaves)) {
    orders.value = monthCache[key]
    holidays.value = holidayCache[key]
    leaves.value = cachedLeaves || []
    return
  }
  loading.value = true
  try {
    const leavePromise = isCustomerUser.value
      ? Promise.resolve({ data: [] })
      : approvalCalendarApi({
          from: monthRange.value.from,
          to: monthRange.value.to,
        })
    const [orderRes, holidayRes, leaveRes] = await Promise.all([
      orderScheduleApi({
        from: monthRange.value.from,
        to: monthRange.value.to,
      }),
      holidayListApi({
        from_date: monthRange.value.from,
        to_date: monthRange.value.to,
      }),
      leavePromise,
    ])
    const rows = orderRes.data || []
    const holidayRows = holidayRes.data || []
    const leaveRows = leaveRes.data || []
    monthCache[key] = rows
    holidayCache[key] = holidayRows
    if (!isCustomerUser.value) leaveCache[key] = leaveRows
    orders.value = rows
    holidays.value = holidayRows
    leaves.value = leaveRows
  } catch (err) {
    uni.showToast({ title: (err && err.message) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
  }
}

onShow(() => {
  setNavTitle('nav.schedule')
  syncTabBarLocale()
  loadMonth()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx 28rpx calc(120rpx + env(safe-area-inset-bottom));
  background: #f4f6f8;
  box-sizing: border-box;
}
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12rpx;
}
.month-label {
  font-size: 32rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.nav-btn,
.today-btn {
  background: #fff !important;
  color: #1a3a4a !important;
}
.today-btn {
  margin-top: 12rpx;
}
.legend {
  margin-top: 16rpx;
  padding: 20rpx 24rpx;
  background: #fff;
  border-radius: 14rpx;
}
.legend-hint {
  display: block;
  font-size: 24rpx;
  color: #889;
  margin-bottom: 12rpx;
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
  font-size: 24rpx;
  color: #333;
}
.legend-swatch {
  width: 20rpx;
  height: 20rpx;
  border-radius: 4rpx;
  flex-shrink: 0;
}
.holiday-off-swatch {
  background: #fde68a;
}
.holiday-workday-swatch {
  background: #fff;
  border: 2rpx solid #dc2626;
}
.leave-pending-swatch {
  background: #dbeafe;
  border: 2rpx dashed #1d4ed8;
}
.leave-approved-swatch {
  background: #1d4ed8;
}
.leave-marks {
  display: flex;
  gap: 4rpx;
  margin-top: 4rpx;
}
.leave-mark {
  flex: 1;
  height: 6rpx;
  border-radius: 4rpx;
}
.leave-mark.pending {
  background: #93c5fd;
}
.leave-mark.approved {
  background: #1d4ed8;
}
.leave-list {
  margin-bottom: 16rpx;
}
.leave-row {
  margin-top: 8rpx;
  padding: 16rpx 20rpx;
  border-radius: 12rpx;
  background: #fff;
}
.leave-row.pending {
  border: 2rpx dashed #1d4ed8;
  background: #dbeafe;
}
.leave-row.approved {
  background: #1d4ed8;
}
.leave-title {
  font-size: 26rpx;
  color: #1e3a8a;
}
.leave-row.approved .leave-title {
  color: #fff;
}
.weekdays {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  margin-top: 20rpx;
  margin-bottom: 8rpx;
}
.weekday {
  text-align: center;
  font-size: 24rpx;
  color: #889;
}
.grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 8rpx;
  background: #fff;
  border-radius: 14rpx;
  padding: 12rpx;
}
.cell {
  min-height: 96rpx;
  border-radius: 10rpx;
  padding: 8rpx 4rpx;
  box-sizing: border-box;
}
.cell.outside {
  opacity: 0.35;
}
.cell.today {
  background: #e8f3f5;
}
.cell.selected {
  outline: 2rpx solid #1a3a4a;
}
.cell.holiday-off {
  background: rgba(253, 230, 138, 0.45);
}
.cell.holiday-workday {
  box-shadow: inset 0 0 0 2rpx #dc2626;
}
.holiday-label {
  display: block;
  margin-top: 4rpx;
  text-align: center;
  font-size: 18rpx;
  color: #92400e;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.day-num {
  display: block;
  text-align: center;
  font-size: 24rpx;
  color: #1a3a4a;
}
.dots {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 4rpx;
  margin-top: 8rpx;
  min-height: 12rpx;
}
.dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
}
.dot-more {
  font-size: 18rpx;
  color: #667;
}
.day-panel {
  margin-top: 24rpx;
  background: #fff;
  border-radius: 14rpx;
  padding: 24rpx;
}
.day-title {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
  margin-bottom: 16rpx;
}
.holiday-banner {
  margin-bottom: 16rpx;
  padding: 16rpx 20rpx;
  border-radius: 12rpx;
  background: #fef3c7;
}
.holiday-banner.workday {
  background: #fff;
  border: 2rpx solid #dc2626;
}
.holiday-banner-type {
  display: block;
  font-size: 22rpx;
  color: #92400e;
}
.holiday-banner.workday .holiday-banner-type {
  color: #dc2626;
}
.holiday-banner-name {
  display: block;
  margin-top: 6rpx;
  font-size: 26rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.order-row {
  padding: 20rpx 0;
  border-bottom: 1px solid #eef2f5;
}
.order-row:last-child {
  border-bottom: none;
}
.order-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12rpx;
}
.order-no {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.stage-tag {
  font-size: 22rpx;
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
}
.order-name {
  display: block;
  margin-top: 8rpx;
  font-size: 26rpx;
  color: #333;
}
.order-date {
  display: block;
  margin-top: 6rpx;
  font-size: 24rpx;
  color: #889;
}
.empty {
  text-align: center;
  padding: 32rpx;
  color: #889;
  font-size: 26rpx;
}
</style>
