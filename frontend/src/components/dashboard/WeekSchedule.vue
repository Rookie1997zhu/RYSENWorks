<template>
  <section class="card">
    <div class="card-head">
      <h2>{{ t('dashboard.weekSchedule') }}</h2>
      <router-link class="head-link" :to="{ name: 'schedule' }">{{ t('dashboard.calendar') }}</router-link>
    </div>
    <div class="week-body">
      <div class="week-strip">
        <button
          v-for="day in days"
          :key="day.date"
          type="button"
          class="day-chip"
          :class="{ selected: day.date === selected, today: day.isToday }"
          :aria-pressed="day.date === selected"
          @click="emit('select', day.date)"
        >
          <span class="day-name">{{ t(`dashboard.weekdayShort.${day.weekday}`) }}</span>
          <span class="day-num">{{ day.day }}</span>
          <span class="day-dot" :class="{ on: day.items.length }"></span>
        </button>
      </div>

      <div class="plan-title">{{ t('dashboard.dayPlan', { date: shortDate(selected) }) }}</div>
      <ul v-if="selectedItems.length" class="plan-list">
        <li v-for="item in selectedItems" :key="item.key">
          <button type="button" class="plan-item" @click="emit('open', item)">
            <span class="thumb">
              <el-image v-if="item.cover" :src="item.cover" fit="cover" class="thumb-img" lazy />
              <el-icon v-else><Picture /></el-icon>
            </span>
            <span class="plan-text">
              <strong>{{ item.title }}</strong>
              <small class="muted">{{ item.sub }}</small>
            </span>
            <span v-if="item.tag" class="tag" :class="item.tag.level">{{ item.tag.text }}</span>
          </button>
        </li>
      </ul>
      <p v-else class="muted empty">{{ t('dashboard.dayEmpty') }}</p>

      <template v-if="others.length">
        <div class="plan-title divider">{{ t('dashboard.otherDeliveries') }}</div>
        <ul class="other-list">
          <li v-for="row in others" :key="row.key">
            <button type="button" class="other-item" @click="emit('open', row)">
              <span class="other-text">{{ row.title }}</span>
              <span class="tag" :class="row.tag.level">{{ row.tag.text }}</span>
            </button>
          </li>
        </ul>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Picture } from '@element-plus/icons-vue'

const props = defineProps({
  // [{ date, day, weekday, isToday, items: [{ key, order_id, title, sub, cover, tag: { text, level } }] }]
  days: { type: Array, default: () => [] },
  selected: { type: String, default: '' },
  // 其他交期（节点）：[{ key, order_id, title, tag }]
  others: { type: Array, default: () => [] },
})
const emit = defineEmits(['select', 'open'])
const { t } = useI18n()

const selectedItems = computed(() => props.days.find((d) => d.date === props.selected)?.items || [])

function shortDate(iso) {
  return iso ? String(iso).slice(5).replace('-', '/') : ''
}
</script>

<style scoped>
.card {
  background: #fff;
  border: 1px solid #e2e8e9;
  border-radius: 12px;
  box-shadow: 0 5px 20px rgba(19, 43, 49, 0.05);
  min-width: 0;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 15px 19px;
  border-bottom: 1px solid #e2e8e9;
}
.card-head h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 800;
  letter-spacing: -0.3px;
}
.head-link {
  font-size: 13px;
  font-weight: 700;
  color: var(--erp-accent, #007e73);
  text-decoration: none;
}
.week-body {
  padding: 16px 19px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.week-strip {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 6px;
}
.day-chip {
  font: inherit;
  text-align: center;
  border-radius: 9px;
  padding: 8px 0;
  border: 1px solid #e2e8e9;
  background: #fff;
  color: #1b2b32;
  cursor: pointer;
}
.day-chip.today:not(.selected) {
  border-color: #8fc5b9;
}
.day-chip.selected {
  border-color: #123b3a;
  background: #123b3a;
  color: #fff;
}
.day-name {
  display: block;
  font-size: 11px;
}
.day-num {
  display: block;
  font-size: 16px;
  font-weight: 800;
  margin-top: 4px;
}
.day-dot {
  display: block;
  height: 5px;
  width: 5px;
  border-radius: 50%;
  margin: 5px auto 0;
  background: transparent;
}
.day-dot.on {
  background: #e0a23a;
}
.plan-title {
  font-size: 13px;
  font-weight: 700;
}
.plan-title.divider {
  border-top: 1px solid #edf1f2;
  padding-top: 12px;
}
.plan-list,
.other-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.plan-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 12px;
  border: 0;
  background: transparent;
  padding: 0;
  font: inherit;
  text-align: left;
  cursor: pointer;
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
.plan-text {
  flex: 1;
  min-width: 0;
}
.plan-text strong {
  display: block;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.plan-text small {
  display: block;
  margin-top: 4px;
  font-size: 12px;
}
.other-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  border: 0;
  background: transparent;
  padding: 0;
  font: inherit;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}
.other-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
  flex: none;
}
.tag.overdue,
.tag.today {
  background: #fce8eb;
  color: #a52e41;
}
.tag.soon {
  background: #fff1da;
  color: #85500f;
}
.empty {
  margin: 0;
  font-size: 13px;
}
</style>
