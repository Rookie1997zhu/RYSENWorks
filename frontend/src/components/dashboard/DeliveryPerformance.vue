<template>
  <section class="card perf-card">
    <div class="card-head">
      <h2>{{ t('dashboard.performance') }}</h2>
    </div>
    <div class="perf-body">
      <div class="perf-stats">
        <div class="perf-stat">
          <div class="muted">{{ t('dashboard.perfTotal') }}</div>
          <div class="perf-num">{{ data.total_orders ?? 0 }}</div>
        </div>
        <div class="perf-stat">
          <div class="muted">{{ t('dashboard.perfCompleted') }}</div>
          <div class="perf-num">{{ data.completed ?? 0 }}</div>
        </div>
        <div class="perf-stat">
          <div class="muted">{{ t('dashboard.perfLate') }}</div>
          <div class="perf-num late">{{ data.late ?? 0 }}<small>{{ pct(data.late) }}</small></div>
        </div>
        <div class="perf-stat">
          <div class="muted">{{ t('dashboard.perfEarly') }}</div>
          <div class="perf-num early">{{ data.early ?? 0 }}<small>{{ pct(data.early) }}</small></div>
        </div>
      </div>

      <div v-if="completed > 0" class="perf-chart">
        <svg
          role="img"
          :aria-label="`${t('dashboard.perfRate')} ${rateText}`"
          width="132"
          height="132"
          viewBox="0 0 42 42"
          class="donut"
        >
          <circle cx="21" cy="21" r="15.9" fill="none" stroke="#eef3f2" stroke-width="5" />
          <circle
            v-for="seg in segments"
            :key="seg.key"
            cx="21"
            cy="21"
            r="15.9"
            fill="none"
            :stroke="seg.color"
            stroke-width="5"
            :stroke-dasharray="`${seg.len} ${100 - seg.len}`"
            :stroke-dashoffset="seg.offset"
          />
          <text x="21" y="21" text-anchor="middle" font-size="7.5" font-weight="800" fill="#1b2b32">{{ rateText }}</text>
          <text x="21" y="26.5" text-anchor="middle" font-size="2.8" fill="#5f7178">{{ t('dashboard.perfRate') }}</text>
        </svg>
        <div class="perf-legend">
          <div v-for="seg in segments" :key="seg.key" class="legend-row">
            <span class="dot" :style="{ background: seg.color }"></span>
            {{ seg.label }}
            <b>{{ t('dashboard.perfOrders', { n: seg.count }) }} · {{ pct(seg.count) }}</b>
          </div>
        </div>
      </div>
      <p v-else class="muted perf-empty">{{ t('dashboard.perfEmpty') }}</p>
      <div class="muted perf-note">{{ t('dashboard.perfNote') }}</div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  data: { type: Object, default: () => ({}) },
})
const { t } = useI18n()

const completed = computed(() => Number(props.data.completed) || 0)
const rateText = computed(() => {
  const rate = props.data.achievement_rate
  return rate == null ? '—' : `${Math.round(rate)}%`
})

function pct(count) {
  if (!completed.value) return ''
  return `${Math.round(((Number(count) || 0) / completed.value) * 100)}%`
}

// 圆环：周长按 100 计，起点在 12 点（offset 25），按 按期 → 提前 → 延迟 依次排开
const segments = computed(() => {
  const defs = [
    { key: 'on_time', color: '#3f8f7f', label: t('dashboard.perfOnTime'), count: props.data.on_time || 0 },
    { key: 'early', color: '#8fa9d6', label: t('dashboard.perfEarly'), count: props.data.early || 0 },
    { key: 'late', color: '#c9606c', label: t('dashboard.perfLate'), count: props.data.late || 0 },
  ]
  let used = 0
  return defs.map((def) => {
    const len = (def.count / (completed.value || 1)) * 100
    const seg = { ...def, len, offset: 25 - used }
    used += len
    return seg
  })
})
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
  padding: 15px 19px;
  border-bottom: 1px solid #e2e8e9;
}
.card-head h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 800;
  letter-spacing: -0.3px;
}
.perf-body {
  padding: 16px 19px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.perf-stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.perf-stat {
  border: 1px solid #e2e8e9;
  border-radius: 10px;
  padding: 11px 12px;
  font-size: 12px;
}
.perf-num {
  margin-top: 6px;
  font-size: 22px;
  font-weight: 800;
  color: #1b2b32;
  font-variant-numeric: tabular-nums;
}
.perf-num small {
  margin-left: 6px;
  font-size: 12px;
  font-weight: 700;
}
.perf-num.late {
  color: #a52e41;
}
.perf-num.early {
  color: #2a5f9f;
}
.perf-chart {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 18px;
}
.donut {
  flex: none;
}
.perf-legend {
  flex: 1 1 150px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.legend-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.legend-row b {
  margin-left: auto;
  white-space: nowrap;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
.perf-empty,
.perf-note {
  margin: 0;
  font-size: 12px;
}
</style>
