<template>
  <section class="card amount-card">
    <div class="card-head">
      <h2>{{ t('dashboard.amountAnalysis') }}</h2>
      <span class="muted visibility">{{ t('dashboard.amountVisibility') }}</span>
    </div>
    <div class="amount-body">
      <div class="amount-totals">
        <div class="amount-row strong">
          <span class="muted">{{ t('dashboard.amountTotal') }}</span>
          <b>{{ money(data.total) }}</b>
        </div>
        <div class="amount-row">
          <span class="muted">{{ t('dashboard.amountMonth') }}</span>
          <b>{{ money(data.month) }}</b>
        </div>
        <div class="amount-row">
          <span class="muted">{{ t('dashboard.amountWeek') }}</span>
          <b>{{ money(data.week) }}</b>
        </div>
      </div>
      <div class="amount-chart-wrap">
        <div class="chart-head">
          <span>{{ t('dashboard.amountLast6') }}</span>
        </div>
        <div class="bars" role="img" :aria-label="t('dashboard.amountLast6')">
          <div v-for="(bar, i) in bars" :key="bar.month" class="bar-col" :title="money(bar.amount)">
            <span class="bar-value">{{ compact(bar.amount) }}</span>
            <div
              class="bar"
              :class="{ current: i === bars.length - 1 }"
              :style="{ height: `calc((100% - 44px) * ${bar.ratio})` }"
            ></div>
            <span class="muted bar-label">{{ t('dashboard.monthShort', { m: bar.m }) }}</span>
          </div>
        </div>
      </div>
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

function money(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return `¥ ${n.toLocaleString('en-US', { maximumFractionDigits: 0 })}`
}

function compact(value) {
  const n = Number(value) || 0
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)}M`
  if (n >= 1e3) return `${Math.round(n / 1e3)}k`
  return String(Math.round(n))
}

const bars = computed(() => {
  const months = props.data.months || []
  const max = Math.max(...months.map((m) => Number(m.amount) || 0), 0)
  return months.map((m) => {
    const amount = Number(m.amount) || 0
    return {
      month: m.month,
      m: Number(String(m.month).slice(5)),
      amount,
      ratio: max > 0 ? Math.max(amount / max, amount > 0 ? 0.03 : 0) : 0,
    }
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
  display: flex;
  flex-wrap: wrap;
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
.visibility {
  font-size: 12px;
}
.amount-body {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  padding: 16px 19px;
}
.amount-totals {
  flex: 1 1 300px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.amount-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border-radius: 10px;
  padding: 16px;
  border: 1px solid #e2e8e9;
  background: #fff;
}
.amount-row.strong {
  background: #edf6f3;
}
.amount-row span {
  font-size: 13px;
  font-weight: 650;
}
.amount-row b {
  font-size: 20px;
  color: #0f5e54;
  font-variant-numeric: tabular-nums;
}
.amount-chart-wrap {
  flex: 2 1 380px;
  min-width: 0;
}
.chart-head {
  font-size: 13px;
  font-weight: 700;
  margin-bottom: 8px;
}
.bars {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 14px;
  align-items: end;
  height: 170px;
}
.bar-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  height: 100%;
  gap: 6px;
  min-height: 0;
}
.bar-col .bar {
  width: 62%;
  border-radius: 6px 6px 0 0;
  background: #86bcae;
  /* 数值和月份标签占约 44px，柱子高度 = 剩余高度 × 占最大月份的比例（行内 style 给出） */
}
.bar-col .bar.current {
  background: #2f7f71;
}
.bar-value {
  font-size: 12px;
  font-weight: 700;
}
.bar-label {
  font-size: 12px;
}
</style>
