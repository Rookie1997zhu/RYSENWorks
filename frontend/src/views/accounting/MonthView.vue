<template>
  <div v-if="valid">
    <div class="panel sub-tabs">
      <button v-for="key in TABS" :key="key" type="button" :class="{ on: tab === key }" @click="setTab(key)">
        {{ tabLabel(key) }}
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

defineProps({ year: { type: Number, required: true }, summary: { type: Object, default: null } })
const emit = defineEmits(['changed'])
const { t } = useI18n()
const route = useRoute()
const router = useRouter()

const TABS = ['sales', 'payroll', 'rent', 'sample', 'defect', 'other']
const month = computed(() => Number(route.params.month))
const valid = computed(() => Number.isInteger(month.value) && month.value >= 1 && month.value <= 12)
const tab = computed(() => (TABS.includes(route.query.tab) ? route.query.tab : 'sales'))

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
.sub-tabs button.on { background: var(--erp-accent-soft); color: var(--erp-accent); }
</style>
