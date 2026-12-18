<template>
  <div>
    <div v-if="flow && flow.unassigned.count > 0" class="note">
      {{ t('accounting.flow.unassigned', { count: flow.unassigned.count, amount: formatMoney2(flow.unassigned.amount) }) }}
      <button type="button" class="lnk" @click="unassignedOpen = true">{{ t('accounting.flow.unassignedOpen') }}</button>
    </div>

    <div class="panel" v-loading="loading">
      <div class="bar">
        <div class="seg">
          <button v-for="a in ACCOUNTS" :key="a" type="button" :class="{ on: account === a }" @click="setQuery({ account: a })">
            {{ t(`accounting.flow.accounts.${a}`) }}
          </button>
        </div>
        <el-select :model-value="month" class="f-month" :aria-label="t('accounting.flow.allYear')" @update:model-value="(v) => setQuery({ month: v })">
          <el-option :value="0" :label="t('accounting.flow.allYear')" />
          <el-option v-for="m in 12" :key="m" :value="m" :label="t('accounting.month', { month: m })" />
        </el-select>
        <span class="grow"></span>
        <span class="muted sm">{{ t('accounting.flow.settings') }} <button type="button" class="lnk" @click="settingsOpen = true">{{ t('accounting.flow.settingsLink') }}</button></span>
        <el-button type="primary" size="small" :disabled="flow && !flow.configured" @click="openEntry(null)">{{ t('accounting.flow.addEntry') }}</el-button>
      </div>

      <template v-if="flow">
        <div v-if="!flow.configured" class="empty">
          <p>{{ t('accounting.flow.notConfigured') }}</p>
          <el-button type="primary" size="small" @click="settingsOpen = true">{{ t('accounting.flow.openSettings') }}</el-button>
        </div>
        <template v-else>
          <div class="sums">
            <span>{{ t('accounting.flow.currentBalance') }}<b class="auto">{{ formatMoney2(flow.current_balance) }}</b></span>
            <span>{{ t('accounting.flow.periodIn', { period }) }}<b>{{ formatMoney2(flow.totals.in) }}</b></span>
            <span>{{ t('accounting.flow.periodOut', { period }) }}<b>{{ formatMoney2(flow.totals.out) }}</b></span>
            <span>{{ t('accounting.flow.periodEnd', { period }) }}<b>{{ formatMoney2(flow.totals.closing) }}</b></span>
          </div>
          <div class="table-scroll">
            <table>
              <thead>
                <tr>
                  <th class="num">{{ t('accounting.flow.cols.in') }}</th>
                  <th>{{ t('accounting.flow.cols.inOn') }}</th>
                  <th>{{ t('accounting.flow.cols.remitter') }}</th>
                  <th class="num">{{ t('accounting.flow.cols.out') }}</th>
                  <th>{{ t('accounting.flow.cols.outOn') }}</th>
                  <th>{{ t('accounting.flow.cols.purpose') }}</th>
                  <th>{{ t('accounting.flow.cols.payee') }}</th>
                  <th class="num">{{ t('accounting.flow.cols.balance') }}</th>
                  <th>{{ t('accounting.flow.cols.source') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr class="carry">
                  <td colspan="7">{{ t(flow.carry.label === 'year' ? 'accounting.flow.carryYear' : 'accounting.flow.carryMonth') }}</td>
                  <td class="num">{{ formatMoney2(flow.carry.balance) }}</td>
                  <td></td>
                </tr>
                <tr v-if="!flow.rows.length">
                  <td colspan="9" class="muted">{{ t('accounting.flow.empty') }}</td>
                </tr>
                <tr v-for="(row, i) in flow.rows" :key="`${row.source}-${row.entry_id}-${i}`" :class="row.source === 'manual' ? 'manual' : 'auto'">
                  <template v-if="row.direction === 'in'">
                    <td class="num">{{ formatMoney2(row.amount) }}</td><td>{{ row.date }}</td><td>{{ row.title }}</td>
                    <td></td><td></td><td></td><td>{{ row.payee }}</td>
                  </template>
                  <template v-else>
                    <td></td><td></td><td></td>
                    <td class="num">{{ formatMoney2(row.amount) }}</td><td>{{ row.date }}</td><td>{{ flowLabel(t, row) }}</td><td>{{ row.payee }}</td>
                  </template>
                  <td class="num bal">{{ formatMoney2(row.balance) }}</td>
                  <td class="src">
                    <template v-if="row.source === 'manual'">
                      <span class="tag">{{ t('accounting.flow.manualTag', { kind: t(`accounting.flow.kinds.${row.kind}`) }) }}</span>
                      <span v-if="row.note" class="muted"> {{ row.note }}</span>
                      <el-button v-if="row.kind !== 'transfer'" size="small" text @click="openEntry(row)">{{ t('common.edit') }}</el-button>
                      <el-button size="small" type="danger" text @click="removeEntry(row)">{{ t('common.delete') }}</el-button>
                    </template>
                    <template v-else>
                      <button v-if="sourceText(row)" type="button" class="lnk" @click="openLink(row)">{{ sourceText(row) }}</button>
                      <span v-if="row.note" class="muted"> {{ row.note }}</span>
                    </template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </template>
      <p class="muted sm foot">{{ t('accounting.flow.note') }}</p>
    </div>

    <CashEntryDialog :visible="entryOpen" :entry="editing" :account="account" :default-date="defaultDate" @close="entryOpen = false" @saved="afterChange(() => (entryOpen = false))" />
    <AccountSettingsDialog :visible="settingsOpen" @close="settingsOpen = false" @saved="afterChange(() => (settingsOpen = false))" />
    <UnassignedDialog :visible="unassignedOpen" @close="unassignedOpen = false" @changed="afterChange()" />
  </div>
</template>

<script setup>
// 资金流水：公账 / 私账各一张，蓝色行自动生成，橙色行手动录入。
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { cashEntryDeleteApi, cashflowApi } from '@/api/accounting'
import AccountSettingsDialog from './AccountSettingsDialog.vue'
import CashEntryDialog from './CashEntryDialog.vue'
import UnassignedDialog from './UnassignedDialog.vue'
import { errorText, flowLabel, formatMoney2 } from './money'

const props = defineProps({ year: { type: Number, required: true } })
const emit = defineEmits(['changed'])
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const ACCOUNTS = ['public', 'private']

const account = computed(() => (ACCOUNTS.includes(route.query.account) ? route.query.account : 'public'))
const month = computed(() => {
  const m = Number(route.query.month)
  return m >= 1 && m <= 12 ? m : 0
})
const period = computed(() => (month.value ? t('accounting.month', { month: month.value }) : t('accounting.flow.yearPeriod')))
const defaultDate = computed(() => {
  const today = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  const sameMonth = today.getFullYear() === props.year && (!month.value || month.value === today.getMonth() + 1)
  if (sameMonth) return `${props.year}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`
  return `${props.year}-${pad(month.value || 1)}-01`
})

const flow = ref(null)
const loading = ref(false)
const entryOpen = ref(false)
const editing = ref(null)
const settingsOpen = ref(false)
const unassignedOpen = ref(false)
let seq = 0

async function load() {
  const mine = ++seq
  loading.value = true
  try {
    const params = { account: account.value, year: props.year, ...(month.value ? { month: month.value } : {}) }
    const data = (await cashflowApi(params)).data
    if (mine === seq) flow.value = data
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    if (mine === seq) loading.value = false
  }
}
// 换账户 / 年 / 月时先清空，加载失败也不会留着别的账户的流水
watch(
  [account, () => props.year, month],
  () => {
    if (route.name !== 'accounting-flow') return
    flow.value = null
    load()
  },
  { immediate: true },
)

function setQuery(patch) {
  router.replace({ query: { ...route.query, year: props.year, ...patch, ...(patch.month === 0 ? { month: undefined } : {}) } })
}

async function afterChange(done) {
  done?.()
  await load()
  emit('changed')
}

function openEntry(row) {
  editing.value = row ? { ...row, account: account.value } : null
  entryOpen.value = true
}

async function removeEntry(row) {
  try {
    await ElMessageBox.confirm(t('accounting.flow.deleteConfirm'), t('common.delete'), { type: 'warning' })
  } catch {
    return
  }
  try {
    await cashEntryDeleteApi(row.entry_id)
    ElMessage.success(t('accounting.saved'))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
  await afterChange()
}

function sourceText(row) {
  const link = row.link || {}
  if (link.order_id) return t('accounting.flow.receipt', { no: link.order_no })
  if (!link.tab || !link.month) return ''
  const tab = t(`accounting.flow.tabs.${link.tab}`)
  return t('accounting.flow.sources.payout', { month: link.month, tab })
}
function openLink(row) {
  const link = row.link
  if (!link) return
  // 台账按下单日期归年：去订单所在的那一年
  if (link.order_id) router.push({ name: 'accounting-ledger', query: { year: link.year || props.year } })
  else router.push({ name: 'accounting-month', params: { month: link.month }, query: { tab: link.tab, year: link.year } })
}
</script>

<style scoped>
.note { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 10px 14px; margin-bottom: 14px; border: 1px solid #f0d8a8; border-radius: 10px; background: #fff8e8; color: #7a4a05; font-size: 13px; }
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 12px; }
.grow { flex: 1 1 auto; }
.seg { display: inline-flex; border: 1px solid var(--erp-border); border-radius: 8px; overflow: hidden; }
.seg button { border: 0; background: transparent; padding: 7px 18px; font-size: 13px; font-weight: 700; color: var(--erp-muted); cursor: pointer; }
.seg button.on { background: var(--erp-accent); color: #fff; }
.f-month { width: 110px; }
.sums { display: flex; flex-wrap: wrap; gap: 8px 28px; margin-bottom: 12px; font-size: 13px; color: var(--erp-muted); }
.sums b { margin-left: 8px; font-size: 16px; color: var(--erp-text, inherit); font-variant-numeric: tabular-nums; }
.sums b.auto { color: #2a5f9f; }
.empty { padding: 28px 0; text-align: center; color: var(--erp-muted); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px; border-bottom: 1px solid var(--erp-border); white-space: nowrap; text-align: left; }
thead th { background: #f8fafb; color: var(--erp-muted); font-size: 12px; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
tr.carry td { background: #f4f8f8; font-weight: 700; }
tr.auto td { color: #2a5f9f; }
tr.manual td { color: #a4560a; }
td.bal { font-weight: 700; }
.src { white-space: normal; min-width: 180px; }
.lnk { border: 0; background: transparent; padding: 0; color: #2a5f9f; font-weight: 700; font-size: 13px; cursor: pointer; text-decoration: underline; }
.note .lnk { color: #7a4a05; }
.tag { display: inline-block; padding: 1px 8px; border-radius: 6px; background: #fbeedd; color: #a4560a; font-size: 12px; font-weight: 700; }
.muted { color: var(--erp-muted); }
.sm { font-size: 12px; }
.foot { margin: 12px 0 0; }
</style>
