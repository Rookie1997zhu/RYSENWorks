<template>
  <div class="page schedule-page">
    <h2 class="page-title">{{ t('schedule.title') }}</h2>
    <div class="schedule-legend">
      <span class="legend-hint muted">{{ t('schedule.legendHint') }}</span>
      <div class="legend-items">
        <span v-for="key in LEGEND_STAGE_KEYS" :key="key" class="legend-item">
          <i class="legend-swatch" :style="{ backgroundColor: STAGE_COLORS[key] }" />
          {{ t(`order.stages.${key}`) }}
        </span>
      </div>
    </div>
    <div class="panel schedule-panel">
      <FullCalendar class="schedule-calendar" :options="calendarOptions" />
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import FullCalendar from '@fullcalendar/vue3'
import dayGridPlugin from '@fullcalendar/daygrid'
import timeGridPlugin from '@fullcalendar/timegrid'
import interactionPlugin from '@fullcalendar/interaction'
import zhCnLocale from '@fullcalendar/core/locales/zh-cn'
import koLocale from '@fullcalendar/core/locales/ko'
import { orderScheduleApi } from '@/api'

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
const router = useRouter()

const fcLocale = computed(() => (locale.value === 'ko-KR' ? koLocale : zhCnLocale))

function formatDate(d) {
  if (!d) return ''
  const year = d.getFullYear()
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function addOneDay(dateStr) {
  const d = new Date(`${dateStr}T00:00:00`)
  d.setDate(d.getDate() + 1)
  return formatDate(d)
}

function mapOrdersToEvents(items) {
  return (items || [])
    .filter((o) => o.start_date && o.delivery_date)
    .map((o) => ({
      id: String(o.id),
      title: o.name ? `${o.order_no} ${o.name}` : o.order_no,
      start: o.start_date,
      end: addOneDay(o.delivery_date),
      allDay: true,
      backgroundColor: STAGE_COLORS[o.current_stage] || STAGE_COLORS.order,
      borderColor: STAGE_COLORS[o.current_stage] || STAGE_COLORS.order,
      extendedProps: { orderId: o.id },
    }))
}

function fetchEvents(info, successCallback, failureCallback) {
  const from = formatDate(info.start)
  const to = formatDate(new Date(info.end.getTime() - 1))
  orderScheduleApi({ from, to })
    .then((res) => {
      successCallback(mapOrdersToEvents(res.data || []))
    })
    .catch((err) => {
      failureCallback(err)
    })
}

const calendarOptions = reactive({
  plugins: [dayGridPlugin, timeGridPlugin, interactionPlugin],
  initialView: 'dayGridMonth',
  locale: fcLocale.value,
  height: 'auto',
  contentHeight: 'auto',
  expandRows: true,
  headerToolbar: {
    left: 'prev,next today',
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
  eventClick: (info) => {
    const orderId = info.event.extendedProps.orderId || info.event.id
    router.push({ name: 'orders', query: { order: String(orderId) } })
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
})
</script>

<style scoped>
.schedule-legend {
  margin-bottom: 12px;
  padding: 12px 16px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid var(--erp-border);
  border-radius: 10px;
}

.legend-hint {
  display: block;
  margin-bottom: 8px;
  font-size: 13px;
}

.legend-items {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--erp-text, #334155);
}

.legend-swatch {
  display: inline-block;
  width: 12px;
  height: 12px;
  border-radius: 3px;
  flex-shrink: 0;
}

.schedule-panel {
  overflow-x: auto;
}

.schedule-calendar {
  min-width: 280px;
  min-height: 520px;
}

.schedule-calendar :deep(.fc) {
  --fc-border-color: var(--erp-border);
  --fc-button-bg-color: var(--erp-accent);
  --fc-button-border-color: var(--erp-accent);
  --fc-button-hover-bg-color: #0d9488;
  --fc-button-hover-border-color: #0d9488;
  --fc-button-active-bg-color: #115e59;
  --fc-button-active-border-color: #115e59;
  --fc-today-bg-color: var(--erp-accent-soft);
}

.schedule-calendar :deep(.fc-event) {
  cursor: pointer;
  border-radius: 4px;
  font-size: 12px;
}

@media (max-width: 768px) {
  .schedule-calendar :deep(.fc-header-toolbar) {
    flex-direction: column;
    gap: 8px;
  }

  .schedule-calendar :deep(.fc-toolbar-chunk) {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 4px;
  }
}
</style>
