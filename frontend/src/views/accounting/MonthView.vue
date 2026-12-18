<template>
  <div v-if="valid">
    <div v-if="payable" class="panel strip">
      <span>{{ t('accounting.monthStrip.due', { month }) }} <b>{{ formatMoney(payable.due) }}</b></span>
      <span>{{ t('accounting.monthStrip.paid') }} <b class="auto">{{ formatMoney(payable.paid) }}</b></span>
      <span>{{ t('accounting.monthStrip.unpaid') }} <b :class="{ neg: Number(payable.unpaid) > 0 }">{{ formatMoney(payable.unpaid) }}</b></span>
      <span class="muted small">{{ t('accounting.monthStrip.hint') }}</span>
    </div>
    <div class="panel sub-tabs">
      <button v-for="key in TABS" :key="key" type="button" :class="{ on: tab === key }" @click="setTab(key)">
        {{ tabLabel(key) }}
        <i v-if="badge(key)" class="badge">{{ t('accounting.unpaidBadge', { amount: badge(key) }) }}</i>
      </button>
    </div>
    <SalesPanel v-if="tab === 'sales'" :key="`s${year}-${month}`" :year="year" :month="month" @changed="emit('changed')" />
    <PayrollPanel v-else-if="tab === 'payroll'" :key="`p${year}-${month}`" :year="year" :month="month" @changed="emit('changed')" />
    <ExpensePanel v-else :key="`${tab}${year}-${month}`" :category="tab" :year="year" :month="month" @changed="emit('changed')" />
  </div>
</template>

<script setup>
import { computed, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import ExpensePanel from './ExpensePanel.vue'
import PayrollPanel from './PayrollPanel.vue'
import SalesPanel from './SalesPanel.vue'
import { formatMoney2 as formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, summary: { type: Object, default: null } })
const emit = defineEmits(['changed'])
const { t } = useI18n()
const route = useRoute()
const router = useRouter()

const TABS = ['sales', 'goods', 'payroll', 'social', 'rent', 'meal', 'sample', 'defect', 'other']
const month = computed(() => Number(route.params.month))
const valid = computed(() => Number.isInteger(month.value) && month.value >= 1 && month.value <= 12)
const tab = computed(() => (TABS.includes(route.query.tab) ? route.query.tab : 'sales'))

const payable = computed(() => props.summary?.months?.[month.value - 1]?.payable ?? null)
// 页签上的未付角标：只在有未付时显示；销售与成本没有
function badge(key) {
  const value = payable.value?.unpaid_by?.[key]
  return Number(value) > 0 ? Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : ''
}

watchEffect(() => {
  if (route.name === 'accounting-month' && !valid.value) router.replace({ name: 'accounting-ledger' })
})

function tabLabel(key) {
  if (key === 'sales') return t('accounting.payroll.salesTab')
  if (key === 'payroll') return t('accounting.payroll.tab')
  return t(`accounting.expense.tabs.${key}`)
}
function setTab(key) {
  router.push({ name: 'accounting-month', params: { month: month.value }, query: { ...route.query, tab: key } })
}
</script>

<style scoped>
.sub-tabs { display: flex; flex-wrap: wrap; gap: 4px; padding: 8px; margin-bottom: 14px; }
.sub-tabs button { border: 0; border-radius: 8px; background: transparent; padding: 8px 14px; font-size: 13px; font-weight: 700; color: var(--erp-muted); cursor: pointer; }
.strip { display: flex; flex-wrap: wrap; align-items: baseline; gap: 20px; padding: 12px 16px; margin-bottom: 14px; font-size: 13px; }
.strip b { font-size: 18px; margin-left: 4px; }
.strip .auto { color: #2a5f9f; }
.strip .neg { color: #a52e41; }
.small { font-size: 12px; }
.badge { display: inline-block; margin-left: 6px; padding: 1px 6px; border-radius: 5px; background: #fbe9ec; color: #a52e41; font-size: 11px; font-style: normal; font-weight: 800; white-space: nowrap; }
.sub-tabs button.on { background: var(--erp-accent-soft); color: var(--erp-accent); }
</style>
