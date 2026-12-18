<template>
  <div class="panel" v-loading="loading">
    <h3>{{ t('accounting.expense.monthTotal', { name: t(`accounting.expense.tabs.${category}`), month }) }}</h3>
    <div class="sums">
      <span>{{ t('accounting.expense.totalAmount') }} <b>{{ formatMoney(totals.amount) }}</b></span>
      <span>{{ t('accounting.expense.totalPaid') }} <b class="auto">{{ formatMoney(totals.paid) }}</b></span>
      <span>{{ t('accounting.expense.totalUnpaid') }} <b :class="{ neg: Number(totals.unpaid) > 0 }">{{ formatMoney(totals.unpaid) }}</b></span>
    </div>
    <p class="muted small">{{ t('accounting.expense.hint') }}</p>

    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>{{ goods ? t('accounting.expense.goodsDescription') : t('accounting.expense.description') }}</th>
            <th v-if="goods">{{ t('accounting.expense.settlement') }}</th>
            <th class="num">{{ t('accounting.expense.amount') }}</th>
            <th class="num">{{ t('accounting.expense.paid') }}</th>
            <th class="num">{{ t('accounting.expense.unpaid') }}</th>
            <th>{{ t('accounting.expense.paidOn') }}</th>
            <th>{{ t('accounting.expense.account') }}</th>
            <th>{{ t('accounting.expense.note') }}</th>
            <th>{{ t('accounting.expense.voucher') }}</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!loading && !items.length">
            <td :colspan="colspan" class="muted">{{ t('accounting.expense.empty') }}</td>
          </tr>
          <template v-for="item in items" :key="item.id">
            <tr>
              <td class="desc">
                <template v-if="goods">
                  <EditableCell :value="item.supplier" :label="t('accounting.expense.supplier')" :placeholder="t('accounting.expense.supplier')" @save="(v) => patch(item, { supplier: v || '' })">{{ item.supplier || '—' }}</EditableCell>
                  <span class="muted"> · </span>
                </template>
                <EditableCell :value="item.description" :label="t('accounting.expense.description')" @save="(v) => v && patch(item, { description: v })">{{ item.description }}</EditableCell>
              </td>
              <td v-if="goods">
                <el-select :model-value="item.settlement" size="small" class="f-settle" @change="(v) => patch(item, { settlement: v })">
                  <el-option v-for="s in SETTLEMENTS" :key="s" :value="s" :label="t(`accounting.expense.settlements.${s}`)" />
                </el-select>
              </td>
              <td class="num manual">
                <EditableCell money :value="item.amount" :label="t('accounting.expense.amount')" @save="(v) => v && patch(item, { amount: v })">{{ formatMoney(item.amount) }}</EditableCell>
              </td>
              <td class="num">
                <button type="button" class="lnk" :class="{ auto: item.payout_count > 0 }" :aria-expanded="open.has(item.id)" @click="toggle(item.id)">
                  <template v-if="item.payout_count > 0">
                    {{ t('accounting.expense.paidLink', { amount: formatMoney(item.paid), count: item.payout_count }) }} {{ open.has(item.id) ? '▴' : '▾' }}
                  </template>
                  <template v-else>{{ t('accounting.expense.recordPayout') }}</template>
                </button>
              </td>
              <td class="num" :class="{ neg: Number(item.unpaid) > 0 }">{{ formatMoney(item.unpaid) }}</td>
              <td class="auto">{{ item.paid_on || '—' }}</td>
              <td><span v-if="item.account" class="tag" :class="item.account">{{ t(`accounting.expense.accounts.${item.account}`) }}</span><span v-else class="muted">—</span></td>
              <td class="manual">
                <EditableCell :value="item.note" :label="t('accounting.expense.note')" @save="(v) => patch(item, { note: v || '' })">{{ item.note || '—' }}</EditableCell>
              </td>
              <td><AttachmentBox owner-type="expense" :owner-id="item.id" /></td>
              <td><el-button size="small" type="danger" text @click="remove(item)">{{ t('common.delete') }}</el-button></td>
            </tr>
            <tr v-if="open.has(item.id)" class="detail">
              <td :colspan="colspan">
                <PayoutList :owner="{ expense: item.id }" :limit="item.unpaid" @changed="refresh" />
              </td>
            </tr>
          </template>
        </tbody>
        <tfoot v-if="items.length">
          <tr>
            <td :colspan="goods ? 2 : 1">{{ t('accounting.expense.total') }}</td>
            <td class="num">{{ formatMoney(totals.amount) }}</td>
            <td class="num auto">{{ formatMoney(totals.paid) }}</td>
            <td class="num" :class="{ neg: Number(totals.unpaid) > 0 }">{{ formatMoney(totals.unpaid) }}</td>
            <td :colspan="5"></td>
          </tr>
        </tfoot>
      </table>
    </div>

    <div class="line add">
      <el-input v-if="goods" v-model="draft.supplier" maxlength="100" class="f-sup" :placeholder="t('accounting.expense.supplier')" />
      <el-input v-model="draft.description" maxlength="200" class="f-desc" :placeholder="t('accounting.expense.description')" />
      <el-select v-if="goods" v-model="draft.settlement" class="f-settle" :placeholder="t('accounting.expense.settlement')">
        <el-option v-for="s in SETTLEMENTS" :key="s" :value="s" :label="t(`accounting.expense.settlements.${s}`)" />
      </el-select>
      <el-input v-model="draft.amount" inputmode="decimal" class="f-amt" :placeholder="t('accounting.expense.amount')" />
      <el-input v-model="draft.paid" inputmode="decimal" class="f-amt" :placeholder="t('accounting.expense.paidOptional')" />
      <el-date-picker v-model="draft.paid_on" type="date" value-format="YYYY-MM-DD" class="f-date" :placeholder="t('accounting.expense.paidOn')" />
      <el-select v-model="draft.account" class="f-account" :placeholder="t('accounting.expense.accountPick')">
        <el-option v-for="a in ACCOUNTS" :key="a" :value="a" :label="t(`accounting.expense.accounts.${a}`)" />
      </el-select>
      <el-input v-model="draft.note" maxlength="200" class="f-note" :placeholder="t('accounting.expense.note')" />
      <el-button type="primary" :disabled="!canAdd" :title="paidPartial ? t('accounting.expense.firstPaidRule') : ''" :loading="busy" @click="add">
        {{ goods ? t('accounting.expense.addGoods') : t('accounting.expense.add') }}
      </el-button>
    </div>
    <p v-if="paidPartial" class="muted small warn">{{ t('accounting.expense.firstPaidRule') }}</p>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { expenseCreateApi, expenseDeleteApi, expenseUpdateApi, expensesApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import EditableCell from './EditableCell.vue'
import PayoutList from './PayoutList.vue'
import { errorText, formatMoney2 as formatMoney } from './money'

const props = defineProps({
  category: { type: String, required: true },
  year: { type: Number, required: true },
  month: { type: Number, required: true },
})
const emit = defineEmits(['changed'])
const { t } = useI18n()
const SETTLEMENTS = ['cash', 'monthly']
const ACCOUNTS = ['public', 'private']

const goods = computed(() => props.category === 'goods')
const colspan = computed(() => (goods.value ? 10 : 9))
const items = ref([])
const totals = ref({ amount: '0.00', paid: '0.00', unpaid: '0.00' })
const loading = ref(false)
const open = ref(new Set())
const blank = () => ({ supplier: '', description: '', settlement: '', amount: '', paid: '', paid_on: '', account: '', note: '' })
const draft = reactive(blank())

// 已付、付款时间、付款账户：要么全填，要么全空
const paidFilled = computed(() => [draft.paid, draft.paid_on, draft.account].filter(Boolean).length)
const paidPartial = computed(() => paidFilled.value > 0 && paidFilled.value < 3)
const canAdd = computed(
  () => draft.description.trim() && draft.amount && !paidPartial.value && (!goods.value || draft.settlement),
)

async function load() {
  loading.value = true
  try {
    const data = (await expensesApi({ year: props.year, month: props.month, category: props.category })).data
    items.value = data.items
    totals.value = data.totals
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
load()

function toggle(id) {
  const next = new Set(open.value)
  if (!next.delete(id)) next.add(id)
  open.value = next
}

// 付款记录变化后：刷新本表和上方的应付小结、未付角标
async function refresh() {
  await load()
  emit('changed')
}

// 单元格失焦即保存：保存排队依次执行，进行中再改的不会丢；每次各自提示成功或失败
const pending = ref(0)
const busy = computed(() => pending.value > 0)
let queue = Promise.resolve()
function run(action) {
  pending.value += 1
  queue = queue.then(async () => {
    try {
      await action()
      await refresh()
      ElMessage.success(t('accounting.saved'))
    } catch (e) {
      // 超限等错误带专用错误码，errorText 显示具体原因
      ElMessage.error(errorText(e, t('common.error')))
    } finally {
      pending.value -= 1
    }
  })
  return queue
}

const add = () =>
  run(async () => {
    const payload = {
      category: props.category,
      year: props.year,
      month: props.month,
      description: draft.description.trim(),
      amount: draft.amount,
    }
    if (draft.note.trim()) payload.note = draft.note.trim()
    if (goods.value) {
      payload.settlement = draft.settlement
      if (draft.supplier.trim()) payload.supplier = draft.supplier.trim()
    }
    if (paidFilled.value === 3) payload.first_payout = { paid_on: draft.paid_on, amount: draft.paid, account: draft.account }
    await expenseCreateApi(payload)
    Object.assign(draft, blank())
  })
const patch = (item, data) => run(() => expenseUpdateApi(item.id, data))
async function remove(item) {
  try {
    const text = item.payout_count > 0
      ? t('accounting.expense.deleteWithPayouts', { count: item.payout_count })
      : t('accounting.deleteConfirm')
    await ElMessageBox.confirm(text, t('common.delete'), { type: 'warning' })
  } catch {
    return
  }
  await run(() => expenseDeleteApi(item.id))
}
</script>

<style scoped>
h3 { margin: 0 0 6px; font-size: 16px; }
.small { font-size: 12px; }
.warn { color: #a4560a; }
.sums { display: flex; flex-wrap: wrap; gap: 20px; margin: 10px 0 6px; font-size: 13px; }
.sums b { font-size: 18px; margin-left: 4px; }
table { width: 100%; min-width: 1000px; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px; border-bottom: 1px solid var(--erp-border); text-align: left; white-space: nowrap; vertical-align: middle; }
thead th { background: #f8fafb; color: var(--erp-muted); font-size: 12px; }
tfoot td { background: #f4f8f8; font-weight: 700; border-top: 2px solid var(--erp-accent); }
tr.detail > td { padding: 0; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.neg { color: #a52e41; }
.auto { color: #2a5f9f; }
.manual { color: #a4560a; }
.lnk { border: 0; background: none; padding: 2px 6px; font: inherit; color: var(--erp-accent); cursor: pointer; }
.lnk.auto { color: #2a5f9f; font-weight: 700; }
.tag { display: inline-block; border-radius: 6px; padding: 1px 8px; font-size: 12px; font-weight: 700; }
.tag.public { background: #e3eef9; color: #2a5f9f; }
.tag.private { background: #fdf0dc; color: #8a5200; }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.line.add { padding: 10px; margin: 12px 0 0; border: 1px dashed var(--erp-border); border-radius: 8px; }
.line :deep(.f-date) { width: 150px; }
.f-desc { flex: 1 1 180px; width: auto; }
.f-sup { width: 150px; }
.f-settle { width: 110px; }
.f-amt { width: 130px; }
.f-account { width: 140px; }
.f-note { flex: 1 1 140px; width: auto; }
</style>
