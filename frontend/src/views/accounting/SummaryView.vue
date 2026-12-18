<template>
  <div v-loading="!summary">
    <template v-if="summary">
      <div class="report-bar">
        <el-button :loading="exporting" :disabled="exporting" @click="exportReport">
          {{ t('accounting.summary.exportReport') }}
        </el-button>
      </div>
      <div class="blocks">
        <div class="panel">
          <h3>{{ t('accounting.summary.customer.title') }}</h3>
          <div class="kv"><span>{{ t('accounting.summary.customer.orderAmount') }}</span><b class="auto">{{ formatMoney2(summary.customer.order_amount) }}</b></div>
          <div class="kv"><span>{{ t('accounting.summary.customer.received') }}</span><b class="auto">{{ formatMoney2(summary.customer.received) }}</b></div>
          <div class="kv"><span>{{ t('accounting.summary.customer.outstanding') }}</span><b :class="Number(summary.customer.outstanding) > 0 ? 'neg' : 'auto'">{{ formatMoney2(summary.customer.outstanding) }}</b></div>
          <p class="hint">{{ t('accounting.summary.customer.hint') }}</p>
        </div>
        <div class="panel">
          <h3>{{ t('accounting.summary.balances.title') }}</h3>
          <div class="kv"><span>{{ t('accounting.flow.accounts.public') }}</span><b :class="{ auto: balances.public != null }">{{ formatMoney2(balances.public) }}</b></div>
          <div class="kv"><span>{{ t('accounting.flow.accounts.private') }}</span><b :class="{ auto: balances.private != null }">{{ formatMoney2(balances.private) }}</b></div>
          <div class="kv"><span>{{ t('accounting.summary.balances.total') }}</span><b>{{ formatMoney2(balances.total) }}</b></div>
          <p class="hint">{{ balances.total == null ? t('accounting.summary.balances.unset') : t('accounting.summary.balances.asOf', { date: balances.as_of }) }}</p>
        </div>
        <div class="panel">
          <h3>{{ t('accounting.summary.unpaid.title') }}</h3>
          <div class="kv"><span>{{ t('accounting.summary.unpaid.carried') }}</span><b :class="{ neg: Number(summary.payables.carried_unpaid) > 0 }">{{ formatMoney2(summary.payables.carried_unpaid) }}</b></div>
          <div class="kv"><span>{{ t('accounting.summary.unpaid.loan') }}</span><b :class="{ neg: Number(summary.payables.loan_outstanding) > 0 }">{{ formatMoney2(summary.payables.loan_outstanding) }}</b></div>
          <div class="kv"><span>{{ t('accounting.summary.unpaid.total') }}</span><b :class="{ neg: Number(summary.payables.unpaid_total) > 0 }">{{ formatMoney2(summary.payables.unpaid_total) }}</b></div>
          <p class="hint">{{ t('accounting.summary.unpaid.hint') }}</p>
        </div>
      </div>

      <div class="panel payables">
        <h3>{{ t('accounting.summary.payables.title', { year: summary.year }) }}</h3>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{{ t('accounting.summary.item') }}</th>
                <th class="num">{{ t('accounting.summary.payables.amount') }}</th>
                <th class="num">{{ t('accounting.summary.payables.paid') }}</th>
                <th class="num">{{ t('accounting.summary.payables.unpaid') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in summary.payables.rows" :key="row.key">
                <th>{{ t(`accounting.summary.payables.rows.${row.key}`) }}</th>
                <td class="num auto">{{ formatMoney2(row.amount) }}</td>
                <td class="num auto">{{ formatMoney2(row.paid) }}</td>
                <td class="num auto" :class="{ neg: Number(row.unpaid) > 0 }">{{ formatMoney2(row.unpaid) }}</td>
              </tr>
              <tr>
                <th>{{ t('accounting.summary.payables.carried') }}</th>
                <td class="num muted">—</td>
                <td class="num muted">—</td>
                <td class="num auto" :class="{ neg: Number(summary.payables.carried_unpaid) > 0 }">{{ formatMoney2(summary.payables.carried_unpaid) }}</td>
              </tr>
              <tr>
                <th>{{ t('accounting.summary.payables.loan') }}</th>
                <td class="num muted">—</td>
                <td class="num muted">—</td>
                <td class="num auto" :class="{ neg: Number(summary.payables.loan_outstanding) > 0 }">{{ formatMoney2(summary.payables.loan_outstanding) }}</td>
              </tr>
              <tr class="strong">
                <th>{{ t('accounting.summary.payables.total') }}</th>
                <td class="num muted">—</td>
                <td class="num muted">—</td>
                <td class="num total" :class="{ neg: Number(summary.payables.unpaid_total) > 0 }">{{ formatMoney2(summary.payables.unpaid_total) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="hint">{{ t('accounting.summary.payables.note') }}</p>
      </div>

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
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { reportExportApi } from '@/api/accounting'
import { saveBlob } from '@/utils/fileDownload'
import BarCompareChart from './BarCompareChart.vue'
import { errorText, formatMoney, formatMoney2 } from './money'

const props = defineProps({ year: { type: Number, required: true }, summary: { type: Object, default: null } })
const { t } = useI18n()

const exporting = ref(false)
async function exportReport() {
  exporting.value = true
  try {
    const blob = await reportExportApi(props.year)
    saveBlob(blob, t('accounting.summary.exportReportName', { year: props.year }))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    exporting.value = false
  }
}

const ROWS = ['sales', 'sales_cost', 'management', 'production', 'social', 'labor', 'rent', 'meal', 'sample', 'defect', 'other', 'total_cost', 'profit']
const STRONG = ['sales', 'labor', 'total_cost', 'profit']
const balances = computed(() => props.summary?.balances || {})
const labels = computed(() => Array.from({ length: 12 }, (_, i) => t('accounting.month', { month: i + 1 })))
const charts = computed(() => [
  { key: 'sales', title: t('accounting.summary.salesChart') },
  { key: 'profit', title: t('accounting.summary.profitChart') },
])
</script>

<style scoped>
.report-bar { display: flex; justify-content: flex-end; margin-bottom: 14px; }
.blocks { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); gap: 14px; margin-bottom: 14px; }
.blocks .panel { min-width: 0; }
.payables { margin-bottom: 14px; }
.kv { display: flex; justify-content: space-between; gap: 12px; padding: 7px 0; border-bottom: 1px solid var(--erp-border); font-size: 14px; }
.kv b { font-variant-numeric: tabular-nums; }
.hint, .muted { color: var(--erp-muted); }
.hint { margin: 10px 0 0; font-size: 12px; }
.auto { color: #2a5f9f; }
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
