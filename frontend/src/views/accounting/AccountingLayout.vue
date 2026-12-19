<template>
  <div class="page">
    <div class="acc-head">
      <div>
        <h1>{{ t('accounting.title') }}</h1>
        <p class="muted">{{ t('accounting.subtitle') }}</p>
      </div>
      <el-select :model-value="year" class="acc-year" @update:model-value="setYear">
        <el-option v-for="y in years" :key="y" :value="y" :label="t('accounting.year', { year: y })" />
      </el-select>
    </div>

    <div class="panel acc-tabs">
      <button type="button" :class="{ on: route.name === 'accounting-ledger' }" @click="go('accounting-ledger')">
        {{ t('accounting.tabs.ledger') }}
      </button>
      <button type="button" :class="{ on: route.name === 'accounting-flow' }" @click="go('accounting-flow')">
        {{ t('accounting.tabs.flow') }}
      </button>
      <button type="button" :class="{ on: route.name === 'accounting-summary' }" @click="go('accounting-summary')">
        {{ t('accounting.tabs.summary') }}
      </button>
      <button v-for="m in 12" :key="m" type="button" :class="{ on: month === m }" @click="goMonth(m)">
        {{ t('accounting.month', { month: m }) }}
      </button>
    </div>

    <div class="acc-cards">
      <div v-for="card in cards" :key="card.key" class="acc-card">
        <span class="muted">{{ t(`accounting.cards.${card.key}`) }}</span>
        <b>{{ formatMoney(card.value) }}</b>
        <small class="muted">{{ card.hint }}</small>
      </div>
    </div>

    <router-view v-slot="{ Component }">
      <component :is="Component" :year="year" :summary="summary" @changed="loadSummary" />
    </router-view>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { summaryApi } from '@/api/accounting'
import { errorText, formatMoney } from './money'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()

const thisYear = new Date().getFullYear()
const years = Array.from({ length: 5 }, (_, i) => thisYear - i)
const year = computed(() => Number(route.query.year) || thisYear)
const month = computed(() => (route.name === 'accounting-month' ? Number(route.params.month) : 0))
const summary = ref(null)

async function loadSummary() {
  try {
    summary.value = (await summaryApi(year.value)).data
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
}
watch(year, loadSummary, { immediate: true })

function setYear(value) {
  router.push({ name: route.name, params: route.params, query: { ...route.query, year: value } })
}
function go(name) {
  router.push({ name, query: { year: year.value } })
}
function goMonth(m) {
  router.push({ name: 'accounting-month', params: { month: m }, query: { year: year.value, tab: route.query.tab } })
}

const cards = computed(() => {
  const data = summary.value
  const source = month.value ? data?.months[month.value - 1] : data?.totals
  const period = month.value ? t('accounting.month', { month: month.value }) : t('accounting.wholeYear')
  const yoy = (key) => {
    const v = data?.yoy?.[key]
    if (month.value || v == null) return period
    const pct = (Number(v) * 100).toFixed(1)
    return t('accounting.cards.vsLast', { value: `${pct > 0 ? '+' : ''}${pct}%` })
  }
  return [
    { key: 'sales', value: source?.sales, hint: yoy('sales') },
    { key: 'profit', value: source?.profit, hint: yoy('profit') },
    { key: 'labor', value: source?.labor, hint: period },
    { key: 'total', value: source?.total_cost, hint: period },
  ]
})
</script>

<style scoped>
.acc-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 16px; }
.acc-head h1 { margin: 0 0 7px; font-size: 27px; font-weight: 800; }
.acc-head p { margin: 0; font-size: 13px; }
.acc-year { width: 140px; }
.acc-tabs { display: flex; flex-wrap: wrap; gap: 4px; padding: 8px; margin-bottom: 14px; }
.acc-tabs button { flex: 1 1 64px; border: 0; border-radius: 8px; background: transparent; padding: 9px 6px; font-size: 13px; font-weight: 700; color: var(--erp-muted); cursor: pointer; white-space: nowrap; }
.acc-tabs button.on { background: var(--erp-accent); color: #fff; }
.acc-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin-bottom: 16px; }
.acc-card { padding: 15px 18px; border: 1px solid var(--erp-border); border-radius: 12px; background: var(--erp-panel); box-shadow: var(--erp-shadow-panel); font-size: 13px; }
.acc-card b { display: block; margin: 8px 0 6px; font-size: 27px; font-weight: 800; line-height: 1; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.acc-card small { font-size: 12px; }
</style>
