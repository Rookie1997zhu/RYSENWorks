<template>
  <div v-loading="!summary">
    <template v-if="summary">
      <div class="charts">
        <div v-for="chart in charts" :key="chart.key" class="panel">
          <BarCompareChart
            :title="chart.title"
            :labels="labels"
            :current="summary.months.map((m) => m[chart.key])"
            :previous="summary.previous.months.map((m) => m[chart.key])"
            :current-label="t('accounting.year', { year: summary.year })"
            :previous-label="t('accounting.year', { year: summary.year - 1 })"
          />
        </div>
      </div>

      <div class="panel">
        <h3>{{ t('accounting.summary.table') }}</h3>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{{ t('accounting.summary.item') }}</th>
                <th v-for="label in labels" :key="label" class="num">{{ label }}</th>
                <th class="num">{{ t('accounting.summary.total') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="key in ROWS" :key="key" :class="{ strong: STRONG.includes(key) }">
                <th>{{ t(`accounting.summary.rows.${key}`) }}</th>
                <td v-for="m in summary.months" :key="m.month" class="num" :class="{ neg: Number(m[key]) < 0 }">
                  {{ formatMoney(m[key]) }}
                </td>
                <td class="num total" :class="{ neg: Number(summary.totals[key]) < 0 }">{{ formatMoney(summary.totals[key]) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import BarCompareChart from './BarCompareChart.vue'
import { formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, summary: { type: Object, default: null } })
const { t } = useI18n()

const ROWS = ['sales', 'sales_cost', 'management', 'production', 'labor', 'rent', 'sample', 'defect', 'other', 'total_cost', 'profit']
const STRONG = ['sales', 'labor', 'total_cost', 'profit']
const labels = computed(() => Array.from({ length: 12 }, (_, i) => t('accounting.month', { month: i + 1 })))
const charts = computed(() => [
  { key: 'sales', title: t('accounting.summary.salesChart') },
  { key: 'profit', title: t('accounting.summary.profitChart') },
])
</script>

<style scoped>
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(420px, 100%), 1fr)); gap: 14px; margin-bottom: 14px; }
.charts .panel { min-width: 0; }
h3 { margin: 0 0 12px; font-size: 16px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px; border-bottom: 1px solid var(--erp-border); white-space: nowrap; text-align: left; }
thead th { background: #f8fafb; color: var(--erp-muted); font-size: 12px; }
tbody th { position: sticky; left: 0; background: var(--erp-panel); font-weight: 600; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
tr.strong td, tr.strong th { font-weight: 800; }
td.total { background: #f4f8f8; font-weight: 700; }
.neg { color: #a52e41; }
</style>
