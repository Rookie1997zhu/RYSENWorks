<template>
  <div class="page schedule-page">
    <div class="schedule-header">
      <div class="title-text">
        <h1>{{ auth.isCustomer ? t('nav.mySchedule') : t('schedule.title') }}</h1>
        <p class="muted">{{ t('pageSub.schedule') }}</p>
      </div>
      <div class="admin-actions">
        <template v-if="auth.canManageHolidays">
          <el-button :loading="syncing" @click="syncCurrentYear">
            {{ t('schedule.syncHolidays') }}
          </el-button>
          <el-button :icon="Plus" @click="openCreateHoliday">
            {{ t('schedule.addHoliday') }}
          </el-button>
        </template>
        <el-button type="primary" :icon="Calendar" @click="goToday">{{ t('schedule.backToToday') }}</el-button>
      </div>
    </div>
    <p v-if="auth.isCustomer" class="muted customer-schedule-hint">{{ t('schedule.customerReadonlyHint') }}</p>
    <div class="schedule-cols">
      <div class="panel schedule-panel">
        <FullCalendar ref="calendarRef" class="schedule-calendar" :options="calendarOptions" />
      </div>
      <aside class="schedule-side">
        <section class="panel side-card">
          <h3>{{ t('schedule.dayPlan', { date: dayPlanDate }) }}</h3>
          <p v-if="!dayItems.length" class="muted day-empty">{{ t('schedule.dayEmpty') }}</p>
          <ul v-else class="day-list">
            <li v-for="item in dayItems" :key="item.key">
              <button
                type="button"
                class="day-item"
                :style="{ '--item-color': item.color }"
                @click="openEvent(item.props)"
              >
                <span class="day-title">{{ item.title }}</span>
                <span v-if="item.sub" class="day-sub">{{ item.sub }}</span>
                <span class="day-tag">{{ item.tag }}</span>
              </button>
            </li>
          </ul>
        </section>
        <section class="panel side-card">
          <h3>{{ t('schedule.legendTitle') }}</h3>
          <p class="legend-hint muted">{{ t('schedule.legendHint') }}</p>
      <div class="legend-items">
        <span v-for="key in LEGEND_STAGE_KEYS" :key="key" class="legend-item">
          <i class="legend-swatch" :style="{ backgroundColor: STAGE_COLORS[key] }" />
          {{ t(`order.stages.${key}`) }}
        </span>
        <span class="legend-item">
          <i class="legend-swatch delivery-swatch" />
          {{ t('schedule.legendDelivery') }}
        </span>
        <span class="legend-item">
          <i class="legend-swatch milestone-swatch" />
          {{ t('schedule.legendMilestone') }}
        </span>
        <span class="legend-item">
          <i class="legend-swatch overdue-swatch" />
          {{ t('schedule.legendOverdue') }}
        </span>
        <span class="legend-item">
          <i class="legend-swatch today-swatch" />
          {{ t('schedule.legendToday') }}
        </span>
        <span class="legend-item">
          <i class="legend-swatch soon-swatch" />
          {{ t('schedule.legendSoon') }}
        </span>
        <span class="legend-item">
          <i class="legend-swatch holiday-off-swatch" />
          {{ t('schedule.holidayOff') }}
        </span>
        <span class="legend-item">
          <i class="legend-swatch holiday-workday-swatch" />
          {{ t('schedule.holidayWorkday') }}
        </span>
        <span v-if="!auth.isCustomer" class="legend-item">
          <i class="legend-swatch leave-pending-swatch" />
          {{ t('schedule.leaveLegendPending') }}
        </span>
        <span v-if="!auth.isCustomer" class="legend-item">
          <i class="legend-swatch leave-approved-swatch" />
          {{ t('schedule.leaveLegendApproved') }}
        </span>
      </div>
        </section>
        <section class="panel side-card">
          <h3>{{ t('schedule.displayOptions') }}</h3>
          <el-checkbox v-model="showSpan" class="span-toggle" @change="onShowSpanChange">
            {{ t('schedule.showSpan') }}
          </el-checkbox>
          <el-checkbox v-model="onlyAttention" class="span-toggle" @change="onOnlyAttentionChange">
            {{ t('schedule.onlyAttention') }}
          </el-checkbox>
        </section>
      </aside>
    </div>

    <el-dialog
      v-model="holidayDialogVisible"
      :title="holidayForm.id ? t('schedule.editHoliday') : t('schedule.addHoliday')"
      width="440px"
      append-to-body
      @closed="resetHolidayForm"
    >
      <el-form
        ref="holidayFormRef"
        label-width="90px"
        :model="holidayForm"
        :rules="holidayFormRules"
        scroll-to-error
        @submit.prevent="saveHoliday"
      >
        <el-form-item :label="t('schedule.holidayDate')" prop="date">
          <el-date-picker
            v-model="holidayForm.date"
            type="date"
            value-format="YYYY-MM-DD"
            style="width: 100%"
            :disabled="Boolean(holidayForm.id)"
          />
        </el-form-item>
        <el-form-item :label="t('schedule.holidayName')" prop="name">
          <el-input v-model="holidayForm.name" maxlength="100" />
        </el-form-item>
        <el-form-item :label="t('schedule.holidayType')">
          <el-radio-group v-model="holidayForm.day_type">
            <el-radio value="off">{{ t('schedule.holidayOff') }}</el-radio>
            <el-radio value="workday">{{ t('schedule.holidayWorkday') }}</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button v-if="holidayForm.id" type="danger" plain :loading="holidaySaving" @click="hideHoliday">
          {{ t('schedule.hideHoliday') }}
        </el-button>
        <el-button @click="holidayDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="holidaySaving" @click="saveHoliday">
          {{ t('common.save') }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Calendar, Plus } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import FullCalendar from '@fullcalendar/vue3'
import dayGridPlugin from '@fullcalendar/daygrid'
import timeGridPlugin from '@fullcalendar/timegrid'
import interactionPlugin from '@fullcalendar/interaction'
import zhCnLocale from '@fullcalendar/core/locales/zh-cn'
import koLocale from '@fullcalendar/core/locales/ko'
import {
  approvalCalendarApi,
  holidayCreateApi,
  holidayHideApi,
  holidayListApi,
  holidaySyncApi,
  holidayUpdateApi,
  orderScheduleApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import {
  ATTENTION_AHEAD_DAYS,
  ATTENTION_LEVEL,
  attentionLevelFromOffset,
  attentionOffsetDays,
} from '@/utils/attention'
import { stageColor, stageColorMap } from '@/utils/designTokens'

const STAGE_COLORS = stageColorMap()

// 日程页专用色：与六个阶段色彼此区分，不改全站变量
const URGENCY_COLORS = { overdue: '#dc2626', today: '#92400e', soon: '#84cc16' }
const HOLIDAY_OFF_BG = '#fde68a'
const HOLIDAY_WORKDAY_BORDER = '#334155'
const LEAVE_COLOR = '#0891b2'

/** 按比例把颜色混入另一种颜色，用于浅色标签 */
function mixColor(hex, other, ratio) {
  const parse = (v) => [1, 3, 5].map((i) => parseInt(v.slice(i, i + 2), 16))
  const a = parse(hex)
  const b = parse(other)
  return `#${a.map((c, i) => Math.round(c * ratio + b[i] * (1 - ratio)).toString(16).padStart(2, '0')).join('')}`
}

const tintColor = (hex) => mixColor(hex, '#ffffff', 0.14)
const shadeColor = (hex) => mixColor(hex, '#000000', 0.72)

function urgencyBorder(urgency) {
  const level = ['overdue', 'today', 'soon'].find((key) => urgency.includes(`is-${key}`))
  return level ? URGENCY_COLORS[level] : ''
}
const HOLIDAY_LABEL_ATTR = 'data-holiday-label'

const LEGEND_STAGE_KEYS = ['order', 'purchase', 'warehouse', 'production', 'shipping', 'done']
const SHOW_SPAN_STORAGE_KEY = 'erp.schedule.showSpan'
const ONLY_ATTENTION_STORAGE_KEY = 'erp.schedule.onlyAttention'

const MILESTONE_KIND_I18N = {
  confirm_sample: 'confirmSample',
  pre_production_sample: 'preProductionSample',
  bulk_sample: 'bulkSample',
  checkpoint: 'checkpoint',
  other: 'other',
}

const { t, locale } = useI18n()
const router = useRouter()
const auth = useAuthStore()

const fcLocale = computed(() => (locale.value === 'ko-KR' ? koLocale : zhCnLocale))
const syncing = ref(false)
const calendarRef = ref(null)
const showSpan = ref(localStorage.getItem(SHOW_SPAN_STORAGE_KEY) === '1')
const onlyAttention = ref(localStorage.getItem(ONLY_ATTENTION_STORAGE_KEY) === '1')
const holidayDialogVisible = ref(false)
const holidaySaving = ref(false)
const holidayFormRef = ref(null)
const holidayForm = reactive({
  id: null,
  date: '',
  name: '',
  day_type: 'off',
})
const holidayFormRules = computed(() => ({
  date: [{ required: true, message: t('schedule.holidayRequired'), trigger: 'change' }],
  name: [
    {
      required: true,
      trigger: 'blur',
      validator: (_rule, value, callback) => {
        if (!String(value || '').trim()) callback(new Error(t('schedule.holidayRequired')))
        else callback()
      },
    },
  ],
}))
/** @type {Record<string, { id: number, date: string, name: string, day_type: string }>} */
const holidayByDate = reactive({})
let calendarRefetch = null
const selectedDate = ref(formatDate(new Date()))
/** 日历当前已拉取的原始数据，供右侧当日安排使用 */
const loaded = reactive({ orders: [], holidays: [], leaves: [] })

function formatDate(d) {
  if (!d) return ''
  const year = d.getFullYear()
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

/** 统一为 YYYY-MM-DD，兼容带时间的日期字符串 */
function toDateKey(value) {
  if (!value) return ''
  if (value instanceof Date) return formatDate(value)
  const raw = String(value).trim()
  const m = raw.match(/^(\d{4}-\d{2}-\d{2})/)
  return m ? m[1] : ''
}

function addOneDay(dateStr) {
  const key = toDateKey(dateStr)
  if (!key) return ''
  const d = new Date(`${key}T00:00:00`)
  d.setDate(d.getDate() + 1)
  return formatDate(d)
}

function replaceHolidayIndex(items) {
  Object.keys(holidayByDate).forEach((key) => {
    delete holidayByDate[key]
  })
  ;(items || []).forEach((h) => {
    const key = toDateKey(h?.date)
    if (!key) return
    holidayByDate[key] = { ...h, date: key }
  })
}

function eachDateInclusive(startStr, endStr) {
  const dates = []
  let cur = toDateKey(startStr)
  const end = toDateKey(endStr)
  if (!cur || !end) return dates
  while (cur <= end) {
    dates.push(cur)
    cur = addOneDay(cur)
  }
  return dates
}

/** 按节假日断开连续工期，返回 [startInclusive, endInclusive] 段 */
function splitRangeByHolidays(startStr, endStr, holidayDates) {
  const segments = []
  let segStart = null
  let prev = null
  for (const day of eachDateInclusive(startStr, endStr)) {
    if (holidayDates.has(day)) {
      if (segStart != null) {
        segments.push([segStart, prev])
        segStart = null
      }
    } else if (segStart == null) {
      segStart = day
    }
    prev = day
  }
  if (segStart != null) {
    segments.push([segStart, prev])
  }
  return segments
}

function todayKey() {
  return formatDate(new Date())
}

function urgencyClassNames(dateKey, isDone = false) {
  if (isDone || !dateKey) return []
  const offset = attentionOffsetDays(dateKey, todayKey())
  const level = attentionLevelFromOffset(offset, ATTENTION_AHEAD_DAYS)
  if (!level) return []
  if (level === ATTENTION_LEVEL.OVERDUE) return ['is-overdue']
  if (level === ATTENTION_LEVEL.TODAY) return ['is-today']
  return ['is-soon']
}

function isAttentionEvent(event) {
  const kind = event?.extendedProps?.kind
  if (kind !== 'delivery' && kind !== 'milestone') return false
  const classes = event.classNames || []
  return classes.includes('is-overdue') || classes.includes('is-today') || classes.includes('is-soon')
}

function milestoneKindLabel(kind) {
  const key = MILESTONE_KIND_I18N[kind]
  return key ? t(`order.milestones.kinds.${key}`) : kind
}

function buildSpanEvents(o, holidayDates) {
  const events = []
  const title = o.name ? `${o.order_no} ${o.name}` : o.order_no
  const color = stageColor(o.current_stage)
  const startKey = toDateKey(o.start_date)
  const endKey = toDateKey(o.delivery_date)
  if (!startKey || !endKey) return events
  const segments = splitRangeByHolidays(startKey, endKey, holidayDates)
  segments.forEach(([segStart, segEnd], index) => {
    events.push({
      id: `order-span-${o.id}-${index}`,
      title,
      start: segStart,
      end: addOneDay(segEnd),
      allDay: true,
      backgroundColor: tintColor(color),
      borderColor: tintColor(color),
      textColor: shadeColor(color),
      classNames: ['is-span'],
      extendedProps: { orderId: o.id, isHoliday: false, kind: 'span' },
    })
  })
  return events
}

function buildDeliveryChip(o) {
  const title = o.name ? `${o.order_no} ${o.name}` : o.order_no
  const color = stageColor(o.current_stage)
  const dateKey = toDateKey(o.delivery_date)
  const urgency = urgencyClassNames(dateKey, false)
  const classNames = ['is-delivery', ...urgency]
  const borderColor = urgencyBorder(urgency) || tintColor(color)
  return {
    id: `order-delivery-${o.id}`,
    title,
    start: dateKey,
    end: addOneDay(dateKey),
    allDay: true,
    backgroundColor: tintColor(color),
    borderColor,
    textColor: shadeColor(color),
    classNames,
    extendedProps: { orderId: o.id, isHoliday: false, kind: 'delivery' },
  }
}

function buildMilestoneChip(o, m) {
  const color = stageColor(o.current_stage)
  const dateKey = toDateKey(m.date)
  const kindText = milestoneKindLabel(m.kind)
  const parts = [kindText, o.order_no]
  if (m.title) parts.push(m.title)
  const urgency = urgencyClassNames(dateKey, m.is_done)
  const classNames = ['is-milestone', ...urgency]
  if (m.is_done) classNames.push('is-done')
  const borderColor = urgencyBorder(urgency) || color
  return {
    id: `order-milestone-${o.id}-${m.id}`,
    title: parts.join(' · '),
    start: dateKey,
    end: addOneDay(dateKey),
    allDay: true,
    backgroundColor: tintColor(color),
    borderColor,
    textColor: shadeColor(color),
    classNames,
    extendedProps: { orderId: o.id, isHoliday: false, kind: 'milestone', milestoneId: m.id },
  }
}

function mapOrdersToEvents(items, holidayDates, useSpan, attentionOnly) {
  const events = []
  ;(items || []).forEach((o) => {
    if (!attentionOnly) {
      if (useSpan && o.start_date && o.delivery_date) {
        events.push(...buildSpanEvents(o, holidayDates))
      } else if (o.delivery_date) {
        events.push(buildDeliveryChip(o))
      }
    } else if (o.delivery_date) {
      const chip = buildDeliveryChip(o)
      if (isAttentionEvent(chip)) events.push(chip)
    }
    ;(o.milestones || []).forEach((m) => {
      if (!m?.date) return
      const chip = buildMilestoneChip(o, m)
      if (attentionOnly && !isAttentionEvent(chip)) return
      events.push(chip)
    })
  })
  return events
}

function leaveEventTitle(row) {
  const typeLabel = row.form_type === 'sick_leave' ? t('schedule.leaveTypeSick') : t('schedule.leaveTypeLeave')
  return `${row.applicant_name || ''} · ${typeLabel}`
}

function mapLeavesToEvents(items) {
  const events = []
  ;(items || []).forEach((row) => {
    const start = toDateKey(row.start_date)
    const end = toDateKey(row.end_date)
    if (!start || !end) return
    const pending = row.status === 'pending'
    events.push({
      id: `leave-${row.id}`,
      title: leaveEventTitle(row),
      start,
      end: addOneDay(end),
      allDay: true,
      backgroundColor: pending ? '#ffffff' : tintColor(LEAVE_COLOR),
      borderColor: pending ? LEAVE_COLOR : tintColor(LEAVE_COLOR),
      textColor: shadeColor(LEAVE_COLOR),
      classNames: [pending ? 'fc-leave-pending' : 'fc-leave-approved'],
      extendedProps: { isLeave: true, approvalId: row.id },
    })
  })
  return events
}

const dayPlanDate = computed(() => {
  const [year, month, day] = selectedDate.value.split('-').map(Number)
  return new Intl.DateTimeFormat(locale.value, { month: 'long', day: 'numeric' }).format(new Date(year, month - 1, day))
})

/** 当日安排里的订单条目：产品名、订单号 · 客户、当前阶段 */
function dayOrderItem(chip, order, extra = '') {
  const sub = [order.name ? order.order_no : '', order.customer_name, extra]
  return {
    key: chip.id,
    title: order.name || order.order_no,
    sub: sub.filter(Boolean).join(' · '),
    color: stageColor(order.current_stage),
    tag: t(`order.stages.${order.current_stage}`),
    props: chip.extendedProps,
  }
}

// 当天的交期、节点、休假、节假日；跨期条不列
const dayItems = computed(() => {
  const day = selectedDate.value
  const items = []
  const keep = (chip) => !onlyAttention.value || isAttentionEvent(chip)
  loaded.orders.forEach((o) => {
    if (toDateKey(o.delivery_date) === day) {
      const chip = buildDeliveryChip(o)
      if (keep(chip)) items.push(dayOrderItem(chip, o))
    }
    ;(o.milestones || []).forEach((m) => {
      if (toDateKey(m?.date) !== day) return
      const chip = buildMilestoneChip(o, m)
      if (keep(chip)) items.push(dayOrderItem(chip, o, [milestoneKindLabel(m.kind), m.title].filter(Boolean).join(' ')))
    })
  })
  mapLeavesToEvents(loaded.leaves)
    .filter((e) => e.start <= day && day < e.end)
    .forEach((e) => {
      const pending = e.classNames.includes('fc-leave-pending')
      items.push({
        key: e.id,
        title: e.title,
        color: LEAVE_COLOR,
        tag: t(pending ? 'schedule.leaveLegendPending' : 'schedule.leaveLegendApproved'),
        props: e.extendedProps,
      })
    })
  mapHolidaysToEvents(loaded.holidays)
    .filter((e) => e.display !== 'background' && e.start === day)
    .forEach((e) => {
      const workday = e.extendedProps.dayType === 'workday'
      items.push({
        key: e.id,
        title: e.title,
        color: workday ? HOLIDAY_WORKDAY_BORDER : HOLIDAY_OFF_BG,
        tag: t(workday ? 'schedule.holidayWorkday' : 'schedule.holidayOff'),
        props: e.extendedProps,
      })
    })
  return items
})

function markSelectedDay() {
  document.querySelectorAll('.schedule-calendar [data-date]').forEach((el) => {
    el.classList.toggle('is-picked', el.getAttribute('data-date') === selectedDate.value)
  })
}

watch(selectedDate, markSelectedDay)

function goToday() {
  selectedDate.value = todayKey()
  calendarRef.value?.getApi?.().today()
}

function openEvent(props = {}) {
  if (props.isHoliday) {
    if (auth.canManageHolidays && props.holiday) {
      openEditHoliday(props.holiday)
    }
    return
  }
  if (props.isLeave && props.approvalId) {
    router.push({ name: 'approval-detail', params: { id: String(props.approvalId) } })
    return
  }
  if (!props.orderId) return
  router.push({ name: 'orders', query: { order: String(props.orderId) } })
}

function onShowSpanChange(val) {
  localStorage.setItem(SHOW_SPAN_STORAGE_KEY, val ? '1' : '0')
  const api = calendarRef.value?.getApi?.()
  if (api) api.refetchEvents()
  else refetchCalendar()
}

function onOnlyAttentionChange(val) {
  localStorage.setItem(ONLY_ATTENTION_STORAGE_KEY, val ? '1' : '0')
  const api = calendarRef.value?.getApi?.()
  if (api) api.refetchEvents()
  else refetchCalendar()
}

/** 休息日保留黄底；两类节假日均输出单日事件条填入订单断开的空档 */
function mapHolidaysToEvents(items) {
  const events = []
  ;(items || []).forEach((h) => {
    const dateKey = toDateKey(h.date)
    if (!dateKey) return
    if (h.day_type === 'off') {
      events.push({
        id: `holiday-bg-${h.id}`,
        start: dateKey,
        allDay: true,
        display: 'background',
        backgroundColor: HOLIDAY_OFF_BG,
        borderColor: HOLIDAY_OFF_BG,
        classNames: ['fc-holiday-off'],
        extendedProps: { holidayId: h.id, dayType: h.day_type, isHoliday: true },
      })
    }
    const isWorkday = h.day_type === 'workday'
    events.push({
      id: `holiday-${h.id}`,
      title: h.name,
      start: dateKey,
      end: addOneDay(dateKey),
      allDay: true,
      backgroundColor: isWorkday ? '#fff' : '#fdf0c8',
      borderColor: isWorkday ? HOLIDAY_WORKDAY_BORDER : '#f3dc9a',
      textColor: isWorkday ? HOLIDAY_WORKDAY_BORDER : '#7a5200',
      classNames: [isWorkday ? 'fc-holiday-workday' : 'fc-holiday-off-event'],
      extendedProps: {
        holidayId: h.id,
        dayType: h.day_type,
        isHoliday: true,
        holiday: { ...h, date: dateKey },
      },
    })
  })
  return events
}

function clearHolidayLabel(dayEl) {
  dayEl.querySelectorAll(`[${HOLIDAY_LABEL_ATTR}]`).forEach((node) => node.remove())
  dayEl.classList.remove('fc-day-holiday-off', 'fc-day-holiday-workday')
}

function mountHolidayLabel(dayEl, dateStr) {
  const top = dayEl.querySelector('.fc-daygrid-day-top')
  if (!top) return

  clearHolidayLabel(dayEl)
  const holiday = holidayByDate[dateStr]
  if (!holiday) return

  const isWorkday = holiday.day_type === 'workday'
  dayEl.classList.add(isWorkday ? 'fc-day-holiday-workday' : 'fc-day-holiday-off')

  const label = document.createElement('span')
  label.setAttribute(HOLIDAY_LABEL_ATTR, '1')
  label.className = `holiday-cell-label ${isWorkday ? 'is-workday' : 'is-off'}`
  label.textContent = holiday.name
  const typeLabel = isWorkday ? t('schedule.holidayWorkday') : t('schedule.holidayOff')
  label.title = `${typeLabel} · ${holiday.name}`
  if (auth.canManageHolidays) {
    label.classList.add('is-clickable')
    label.addEventListener('click', (event) => {
      event.preventDefault()
      event.stopPropagation()
      const current = holidayByDate[dateStr]
      if (current) openEditHoliday(current)
    })
  }
  top.appendChild(label)
}

function refreshAllHolidayLabels() {
  document.querySelectorAll('.schedule-calendar .fc-daygrid-day[data-date]').forEach((dayEl) => {
    mountHolidayLabel(dayEl, dayEl.getAttribute('data-date'))
  })
}

function fetchEvents(info, successCallback, failureCallback) {
  const from = formatDate(info.start)
  const to = formatDate(new Date(info.end.getTime() - 1))
  calendarRefetch = () => fetchEvents(info, successCallback, failureCallback)
  const leavePromise = auth.isCustomer
    ? Promise.resolve({ data: [] })
    : approvalCalendarApi({ from, to })
  Promise.all([
    orderScheduleApi({ from, to }),
    holidayListApi({ from_date: from, to_date: to }),
    leavePromise,
  ])
    .then(([orderRes, holidayRes, leaveRes]) => {
      const holidays = holidayRes.data || []
      replaceHolidayIndex(holidays)
      loaded.orders = orderRes.data || []
      loaded.holidays = holidays
      loaded.leaves = leaveRes.data || []
      const holidayDates = new Set(
        holidays.map((h) => toDateKey(h.date)).filter(Boolean),
      )
      const orderEvents = mapOrdersToEvents(
        orderRes.data || [],
        holidayDates,
        showSpan.value,
        onlyAttention.value,
      )
      const holidayEvents = mapHolidaysToEvents(holidays)
      const leaveEvents = mapLeavesToEvents(leaveRes.data || [])
      // 月视图的格子里已有节假日标签，宽屏下不再重复画色条（窄屏放不下标签，保留色条）
      const viewType = calendarRef.value?.getApi?.().view.type || 'dayGridMonth'
      const hideHolidayBars = viewType === 'dayGridMonth' && window.matchMedia('(min-width: 769px)').matches
      const shownHolidayEvents = hideHolidayBars
        ? holidayEvents.filter((e) => e.display === 'background')
        : holidayEvents
      successCallback([...shownHolidayEvents, ...orderEvents, ...leaveEvents])
      // 事件刷新后单元格未必 remount，主动刷新表头标签
      requestAnimationFrame(() => {
        refreshAllHolidayLabels()
        markSelectedDay()
      })
    })
    .catch((err) => {
      failureCallback(err)
    })
}

function refetchCalendar() {
  if (calendarRefetch) calendarRefetch()
}

function resetHolidayForm() {
  holidayForm.id = null
  holidayForm.date = ''
  holidayForm.name = ''
  holidayForm.day_type = 'off'
  holidayFormRef.value?.clearValidate()
}

function openCreateHoliday() {
  resetHolidayForm()
  holidayDialogVisible.value = true
}

function openEditHoliday(holiday) {
  holidayForm.id = holiday.id
  holidayForm.date = holiday.date
  holidayForm.name = holiday.name
  holidayForm.day_type = holiday.day_type
  holidayDialogVisible.value = true
}

async function saveHoliday() {
  try {
    await holidayFormRef.value?.validate()
  } catch {
    return
  }
  holidaySaving.value = true
  try {
    const payload = {
      date: holidayForm.date,
      name: holidayForm.name.trim(),
      day_type: holidayForm.day_type,
    }
    if (holidayForm.id) {
      await holidayUpdateApi(holidayForm.id, payload)
    } else {
      await holidayCreateApi(payload)
    }
    ElMessage.success(t('common.save'))
    holidayDialogVisible.value = false
    refetchCalendar()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    holidaySaving.value = false
  }
}

async function hideHoliday() {
  if (!holidayForm.id) return
  holidaySaving.value = true
  try {
    await holidayHideApi(holidayForm.id)
    ElMessage.success(t('schedule.hideHolidayDone'))
    holidayDialogVisible.value = false
    refetchCalendar()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    holidaySaving.value = false
  }
}

async function syncCurrentYear() {
  syncing.value = true
  try {
    const year = new Date().getFullYear()
    await holidaySyncApi(year)
    ElMessage.success(t('schedule.syncDone'))
    refetchCalendar()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    syncing.value = false
  }
}

const calendarOptions = reactive({
  plugins: [dayGridPlugin, timeGridPlugin, interactionPlugin],
  initialView: 'dayGridMonth',
  locale: fcLocale.value,
  height: 'auto',
  contentHeight: 'auto',
  expandRows: true,
  dayMaxEvents: 3,
  fixedWeekCount: false,
  // 切换月/周/日时重新取数，节假日色条按视图过滤
  lazyFetching: false,
  views: {
    dayGridMonth: {
      dayCellContent: (arg) => String(arg.date.getDate()),
    },
  },
  headerToolbar: {
    left: 'prev,next',
    center: 'title',
    right: 'dayGridMonth,timeGridWeek,timeGridDay',
  },
  buttonText: {
    today: t('schedule.today'),
    month: t('schedule.month'),
    week: t('schedule.week'),
    day: t('schedule.day'),
  },
  events: fetchEvents,
  dayCellDidMount: (arg) => {
    const dateStr = formatDate(arg.date)
    mountHolidayLabel(arg.el, dateStr)
  },
  dayCellClassNames: (arg) => {
    const holiday = holidayByDate[formatDate(arg.date)]
    if (!holiday) return []
    return holiday.day_type === 'workday' ? ['fc-day-holiday-workday'] : ['fc-day-holiday-off']
  },
  eventClick: (info) => openEvent(info.event.extendedProps || {}),
  dateClick: (info) => {
    selectedDate.value = formatDate(info.date)
  },
  // 翻页后选中日期不在当前范围时，改到本期第一天（含今天则选今天）
  datesSet: (info) => {
    const from = formatDate(info.view.currentStart)
    const until = formatDate(info.view.currentEnd)
    const inRange = (key) => key >= from && key < until
    if (!inRange(selectedDate.value)) selectedDate.value = inRange(todayKey()) ? todayKey() : from
    requestAnimationFrame(markSelectedDay)
  },
})

watch(locale, () => {
  calendarOptions.locale = fcLocale.value
  calendarOptions.buttonText = {
    today: t('schedule.today'),
    month: t('schedule.month'),
    week: t('schedule.week'),
    day: t('schedule.day'),
  }
  requestAnimationFrame(() => refreshAllHolidayLabels())
})
</script>

<style scoped>
.schedule-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.title-text h1 {
  margin: 0 0 7px;
  font-size: 27px;
  font-weight: 800;
  letter-spacing: -0.5px;
}
.title-text p {
  margin: 0;
  font-size: 13px;
}

.customer-schedule-hint {
  margin: 0 0 12px;
  font-size: 13px;
}

.admin-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.admin-actions .el-button + .el-button {
  margin-left: 0;
}

.schedule-cols {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 16px;
}
.schedule-cols > .schedule-panel {
  flex: 3 1 640px;
  min-width: 0;
  margin: 0;
}
.schedule-side {
  display: flex;
  flex: 1 1 280px;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.side-card {
  margin: 0;
  padding: 0 18px 16px;
}
.side-card h3 {
  margin: 0 -18px 14px;
  padding: 14px 18px;
  border-bottom: 1px solid var(--erp-border);
  font-size: 17px;
  font-weight: 800;
}

.day-empty {
  margin: 0;
  font-size: 13px;
}
.day-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 360px;
  margin: 0;
  padding: 0;
  overflow: auto;
  list-style: none;
}
.day-item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  width: 100%;
  padding: 0 0 0 12px;
  border: 0;
  border-left: 3px solid var(--item-color);
  background: none;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.day-item:hover .day-title {
  color: var(--erp-accent);
}
.day-title {
  font-size: 14px;
  font-weight: 800;
  overflow-wrap: anywhere;
}
.day-sub {
  font-size: 12px;
  color: var(--erp-muted);
  overflow-wrap: anywhere;
}
.day-tag {
  margin-top: 4px;
  padding: 2px 7px;
  border-radius: 5px;
  background: color-mix(in srgb, var(--item-color) 14%, #fff);
  color: color-mix(in srgb, var(--item-color) 72%, #000);
  font-size: 12px;
  font-weight: 700;
}

.legend-hint {
  margin: 0 0 10px;
  font-size: 12px;
}

.span-toggle {
  display: flex;
  margin-right: 0;
}

.legend-items {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
  gap: 8px 12px;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #4a5468;
}

.legend-swatch {
  display: inline-block;
  box-sizing: border-box;
  width: 11px;
  height: 11px;
  border-radius: 3px;
  flex-shrink: 0;
}

.delivery-swatch {
  background: #cbd5e1;
}

.milestone-swatch {
  background: transparent;
  border: 2px dashed #94a3b8;
}

/* 紧急程度在日历上是边框，图例同样画成框 */
.overdue-swatch {
  background: #fff;
  border: 2px solid #dc2626;
}

.today-swatch {
  background: #fff;
  border: 2px solid #92400e;
}

.soon-swatch {
  background: #fff;
  border: 2px solid #84cc16;
}

.holiday-off-swatch {
  background: #fde68a;
}

.holiday-workday-swatch {
  background: #fff;
  border: 2px solid #334155;
}

.leave-pending-swatch {
  background: #cffafe;
  border: 2px dashed #0891b2;
}

.leave-approved-swatch {
  background: #0891b2;
}

.schedule-panel {
  padding: 0;
  overflow: hidden;
}

.schedule-header {
  margin-bottom: 16px;
}

.schedule-calendar {
  --fc-border-color: #eceef3;
  --fc-button-bg-color: #fff;
  --fc-button-border-color: #d6dae3;
  --fc-button-text-color: var(--erp-ink);
  --fc-button-hover-bg-color: var(--erp-accent-softer);
  --fc-button-hover-border-color: #c3c9d6;
  --fc-button-active-bg-color: #e6f4f0;
  --fc-button-active-border-color: transparent;
  --fc-today-bg-color: transparent;
  --fc-neutral-bg-color: #f6f7fa;
  --fc-event-border-color: transparent;
  font-size: 13px;
}

:deep(.fc .fc-toolbar.fc-header-toolbar) {
  flex-wrap: wrap;
  gap: 10px;
  margin: 0;
  padding: 14px 20px;
}

:deep(.fc .fc-toolbar-chunk:first-child),
:deep(.fc .fc-toolbar-chunk:last-child) {
  display: flex;
  flex: 1;
}

:deep(.fc .fc-toolbar-chunk:last-child) {
  justify-content: flex-end;
}

:deep(.fc .fc-toolbar-title) {
  font-size: 18px;
  font-weight: 700;
  color: var(--erp-ink);
}

:deep(.fc .fc-button) {
  padding: 6px 13px;
  font-size: 13px;
  font-weight: 500;
  border-radius: 8px;
  box-shadow: none !important;
  text-shadow: none;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s;
}

:deep(.fc .fc-button-primary:hover) {
  color: var(--erp-ink);
}

:deep(.fc .fc-button-primary:disabled) {
  background: #f6f7fa;
  border-color: #e4e7ee;
  color: #848c9f;
  opacity: 1;
}

:deep(.fc .fc-button-primary:not(:disabled).fc-button-active),
:deep(.fc .fc-button-primary:not(:disabled):active) {
  color: var(--erp-accent);
  font-weight: 700;
}

:deep(.fc .fc-button:focus-visible) {
  outline: 2px solid var(--erp-accent);
  outline-offset: 2px;
}

:deep(.fc .fc-button-group) {
  gap: 4px;
}

:deep(.fc .fc-button-group > .fc-button) {
  margin-left: 0;
  border-radius: 8px;
}

:deep(.fc .fc-toolbar-chunk:last-child .fc-button) {
  border-color: transparent;
  color: var(--erp-muted);
  font-weight: 700;
}

:deep(.fc .fc-toolbar-chunk:last-child .fc-button.fc-button-active) {
  color: var(--erp-accent);
}

:deep(.fc .fc-scrollgrid) {
  border-left: 0;
  border-right: 0;
  border-bottom: 0;
}

:deep(.fc .fc-scrollgrid td:last-of-type),
:deep(.fc .fc-scrollgrid th:last-of-type) {
  border-right: 0;
}

:deep(.fc .fc-col-header-cell) {
  background: #f6f7fa;
}

:deep(.fc .fc-col-header-cell-cushion) {
  padding: 9px 4px;
  font-size: 12px;
  font-weight: 600;
  color: #4a5468;
}

:deep(.fc .fc-daygrid-day-number) {
  padding: 2px 6px;
  font-size: 13px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--erp-ink);
}

:deep(.fc .fc-day-other .fc-daygrid-day-top) {
  opacity: 1;
}

:deep(.fc .fc-day-other .fc-daygrid-day-number) {
  color: #848c9f;
}

:deep(.fc .fc-daygrid-event) {
  border-radius: 6px;
  padding: 1px 6px;
  font-size: 12px;
}

:deep(.fc .fc-daygrid-block-event .fc-event-title) {
  font-weight: 700;
}

:deep(.fc-dayGridMonth-view .fc-daygrid-day-frame) {
  min-height: 104px;
}

:deep(.fc .fc-daygrid-more-link) {
  padding: 1px 6px;
  font-size: 12px;
  color: var(--erp-muted);
}

:deep(.fc .fc-daygrid-more-link:hover) {
  background: var(--erp-accent-softer);
  color: var(--erp-accent);
}

/* 日期区高于事件色条，避免遮挡 */
:deep(.fc-daygrid-day-frame) {
  position: relative;
}

:deep(.fc-daygrid-day-top) {
  position: relative;
  z-index: 3;
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-start;
  gap: 4px;
  padding: 6px 6px 0;
  min-height: 1.6em;
  background: linear-gradient(to bottom, rgba(255, 255, 255, 0.92) 60%, rgba(255, 255, 255, 0));
  pointer-events: none;
}

:deep(.fc-daygrid-day-top .fc-daygrid-day-number) {
  pointer-events: auto;
}

:deep(.fc-daygrid-day-events) {
  margin-top: 2px;
  position: relative;
  z-index: 1;
}

:deep(.holiday-cell-label) {
  display: inline-block;
  max-width: calc(100% - 28px);
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  pointer-events: auto;
}

@media (max-width: 768px) {
  /* 窄屏格子放不下节日名，只保留下面的节日条 */
  :deep(.holiday-cell-label) {
    display: none;
  }
}

:deep(.holiday-cell-label.is-off) {
  background: #fdf0c8;
  color: #7a5200;
}

:deep(.holiday-cell-label.is-workday) {
  background: #fff;
  color: #334155;
  border: 1px solid #334155;
}

:deep(.holiday-cell-label.is-clickable) {
  cursor: pointer;
}

:deep(.fc-day-holiday-workday) {
  box-shadow: inset 0 0 0 1px #334155;
}

/* 真正的休息日格子底色（与「今天」区分开） */
:deep(.fc-daygrid-day.fc-day-holiday-off) {
  background-color: #fffaeb !important;
}

/* 今天改用蓝边，避免被误当成节假日黄底 */
:deep(.fc-daygrid-day.fc-day-today) {
  background-color: transparent !important;
}
:deep(.fc-daygrid-day.fc-day-today .fc-daygrid-day-number) {
  background: var(--erp-accent, #0f766e);
  color: #fff;
  border-radius: var(--erp-radius-pill, 999px);
  padding: 1px 8px;
  font-weight: 700;
}
:deep(.fc-daygrid-day.fc-day-today.fc-day-holiday-off) {
  background-color: #fffaeb !important;
}

:deep(.fc-holiday-off.fc-bg-event) {
  opacity: 0;
  z-index: 0 !important;
}

:deep(.fc-holiday-off-event .fc-event-title),
:deep(.fc-holiday-workday .fc-event-title) {
  font-size: 11px;
  font-weight: 600;
}

:deep(.fc-holiday-workday) {
  border-width: 1px !important;
}

:deep(.fc-event.is-milestone) {
  border-style: dashed !important;
  border-width: 2px !important;
}

:deep(.fc-event.is-milestone .fc-event-title)::before {
  content: '◇ ';
}

:deep(.fc-event.is-overdue) {
  box-shadow: inset 0 0 0 1px #dc2626;
  border-color: #dc2626 !important;
}

:deep(.fc-event.is-today) {
  box-shadow: inset 0 0 0 1px #92400e;
  border-color: #92400e !important;
}

:deep(.fc-event.is-soon) {
  box-shadow: inset 0 0 0 1px #84cc16;
  border-color: #84cc16 !important;
}

:deep(.fc-event.fc-leave-pending) {
  border: 2px dashed #0891b2 !important;
}

:deep(.fc-event.is-done) {
  opacity: 0.72;
}

:deep(.fc-event.is-delivery) {
  border-style: solid !important;
}

/* 选中日期：整格浅绿底（放最后，压过节假日与今天的底色） */
:deep(.fc-daygrid-day.is-picked),
:deep(.fc-daygrid-day.fc-day-today.is-picked) {
  background-color: #edf6f3 !important;
}

/* 有底色的格子去掉日期区的白色渐变 */
:deep(.fc-day-holiday-off .fc-daygrid-day-top),
:deep(.fc-daygrid-day.is-picked .fc-daygrid-day-top) {
  background: none;
}
</style>
