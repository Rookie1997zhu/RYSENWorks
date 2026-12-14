<template>
  <div>
    <div class="panel tools">
      <el-select v-model="customer" class="f-cust" clearable :placeholder="t('accounting.ledger.allCustomers')" @change="load()">
        <el-option v-for="c in customers" :key="c.id" :value="c.id" :label="c.name" />
      </el-select>
      <label>{{ t('accounting.ledger.yearFrom') }}
        <el-input-number v-model="yearFrom" :min="2000" :max="yearTo" :controls="false" class="f-year" @change="load()" />
      </label>
      <label>{{ t('accounting.ledger.yearTo') }}
        <el-input-number v-model="yearTo" :min="yearFrom" :max="2100" :controls="false" class="f-year" @change="load()" />
      </label>
      <span class="legend">{{ t('accounting.legend') }}</span>
    </div>

    <div class="totals">
      <div v-for="card in totalCards" :key="card.key" class="total" :class="card.key">
        <span class="muted">{{ t(`accounting.ledger.${card.label}`) }}</span>
        <b>{{ formatMoney(card.value) }}</b>
      </div>
    </div>

    <div class="panel" v-loading="loading">
      <div class="tools">
        <label>{{ t('accounting.ledger.before') }}
          <el-date-picker v-model="before" type="date" value-format="YYYY-MM-DD" class="f-before" />
        </label>
        <el-button size="small" :disabled="!before" @click="selectBefore">{{ t('accounting.ledger.selectBefore') }}</el-button>
        <span class="muted">{{ t('accounting.ledger.selected', { count: selected.length }) }}</span>
        <el-button size="small" type="primary" :disabled="!selected.length" @click="settle(true)">{{ t('accounting.ledger.settle') }}</el-button>
        <el-button size="small" :disabled="!selected.length" @click="settle(false)">{{ t('accounting.ledger.unsettle') }}</el-button>
      </div>

      <p v-if="!loading && !groups.length" class="muted">{{ t('accounting.ledger.empty') }}</p>
      <div v-else class="table-scroll">
        <table class="ledger">
          <thead>
            <tr>
              <th><input type="checkbox" :checked="allSelected" :aria-label="t('accounting.ledger.settle')" @change="toggleAll" /></th>
              <th v-for="key in COLUMNS" :key="key" :class="[`col-${key}`, { num: MONEY_COLUMNS.includes(key) }]">{{ t(`accounting.ledger.${key}`) }}</th>
            </tr>
          </thead>
          <tbody v-for="group in groups" :key="group.customer_id">
            <tr v-for="row in group.rows" :key="row.order_id">
              <td><input v-model="selected" type="checkbox" :value="row.order_id" :aria-label="row.order_no" /></td>
              <td>
                <router-link class="auto strong" :to="{ name: 'order-detail', params: { id: row.order_id } }">{{ row.order_no }}</router-link>
                <small class="muted">{{ row.order_date }}</small>
              </td>
              <td class="auto">{{ row.customer_name }}</td>
              <td>
                <div class="prod">
                  <img v-if="row.cover_image_url" :src="row.cover_image_url" alt="" loading="lazy" />
                  <span class="auto">{{ row.name || '—' }}</span>
                </div>
              </td>
              <td class="num edit" :class="row.amount_source === 'manual' ? 'manual' : 'auto'">
                <small v-if="row.amount_source === 'pi_draft'" class="draft">{{ t('accounting.ledger.draft') }}</small>
                <EditableCell
                  money
                  :value="row.amount_source === 'manual' ? row.amount : ''"
                  :placeholder="row.amount || ''"
                  :label="t('accounting.ledger.amount')"
                  @save="save(row, { amount_override: $event })"
                >{{ formatMoney(row.amount) }}</EditableCell>
              </td>
              <td class="num edit manual">
                <EditableCell money :value="row.paid || ''" :label="t('accounting.ledger.paid')" @save="save(row, { paid_amount: $event })">
                  {{ formatMoney(row.paid) }}
                </EditableCell>
              </td>
              <td class="col-paidOn">
                <el-date-picker
                  class="f-paid-on"
                  type="date"
                  value-format="YYYY-MM-DD"
                  :model-value="row.paid_on"
                  :placeholder="t('accounting.ledger.pickDate')"
                  :aria-label="t('accounting.ledger.paidOn')"
                  @update:model-value="save(row, { paid_on: $event || null })"
                />
              </td>
              <td class="num" :class="{ over: Number(row.balance) < 0 }">{{ formatMoney(row.balance) }}</td>
              <td><span class="status" :class="row.pay_status">{{ t(row.pay_status === 'paid' ? 'accounting.ledger.statusPaid' : 'accounting.ledger.statusUnpaid') }}</span></td>
              <td class="note manual">
                <EditableCell :value="row.note" :label="t('accounting.ledger.note')" @save="save(row, { note: $event || '' })">
                  {{ row.note || '＋' }}
                </EditableCell>
              </td>
              <td>
                <el-button size="small" @click="current = row.order_id">
                  {{ row.voucher_count ? t('accounting.ledger.viewVoucher', { count: row.voucher_count }) : t('accounting.ledger.uploadVoucher') }}
                </el-button>
              </td>
            </tr>
            <tr class="sub">
              <td></td>
              <td class="sum-label">{{ t('accounting.ledger.subtotal', { name: group.customer_name, count: group.subtotal.count }) }}</td>
              <td colspan="2"></td>
              <td class="num">{{ formatMoney(group.subtotal.amount) }}</td>
              <td class="num">{{ formatMoney(group.subtotal.paid) }}</td>
              <td></td>
              <td class="num">{{ formatMoney(group.subtotal.balance) }}</td>
              <td colspan="3"></td>
            </tr>
          </tbody>
          <tfoot v-if="totals">
            <tr>
              <td></td>
              <td class="sum-label">{{ t('accounting.ledger.total', { count: totals.count }) }}</td>
              <td colspan="2"></td>
              <td class="num">{{ formatMoney(totals.order_amount) }}</td>
              <td class="num">{{ formatMoney(totals.received) }}</td>
              <td></td>
              <td class="num">{{ formatMoney(totals.balance) }}</td>
              <td colspan="3"></td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p class="muted foot">{{ t('accounting.ledger.footnote') }}</p>
    </div>

    <el-dialog
      :model-value="Boolean(currentRow)"
      :title="currentRow ? t('accounting.dialog.vouchersTitle', { no: currentRow.order_no }) : ''"
      width="min(520px, 96vw)"
      destroy-on-close
      @close="closeVouchers"
    >
      <AttachmentBox v-if="currentRow" owner-type="order" :owner-id="currentRow.order_id" />
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ledgerApi, ledgerSettleApi, ledgerUpdateApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import EditableCell from './EditableCell.vue'
import { errorText, formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, summary: { type: Object, default: null } })
const emit = defineEmits(['changed'])
const { t } = useI18n()

const COLUMNS = ['orderNo', 'customer', 'product', 'amount', 'paid', 'paidOn', 'balance', 'status', 'note', 'voucher']
const MONEY_COLUMNS = ['amount', 'paid', 'balance']

const yearFrom = ref(props.year)
const yearTo = ref(props.year)
const customer = ref(null)
const customers = ref([])
const groups = ref([])
const totals = ref(null)
const loading = ref(false)
const selected = ref([])
const before = ref('')
const current = ref(null)

const rows = computed(() => groups.value.flatMap((g) => g.rows))
const currentRow = computed(() => rows.value.find((r) => r.order_id === current.value) || null)
const allSelected = computed(() => rows.value.length > 0 && selected.value.length === rows.value.length)
const totalCards = computed(() => [
  { key: 'amount', label: 'orderAmountTotal', value: totals.value?.order_amount },
  { key: 'received', label: 'received', value: totals.value?.received },
  { key: 'outstanding', label: 'outstanding', value: totals.value?.outstanding },
  { key: 'overpaid', label: 'overpaid', value: totals.value?.overpaid },
])

async function load({ silent = false } = {}) {
  loading.value = !silent
  try {
    const params = { year_from: yearFrom.value, year_to: yearTo.value }
    if (customer.value) params.customer = customer.value
    const data = (await ledgerApi(params)).data
    groups.value = data.groups
    totals.value = data.totals
    if (!customer.value) customers.value = data.groups.map((g) => ({ id: g.customer_id, name: g.customer_name }))
    const ids = new Set(rows.value.map((r) => r.order_id))
    selected.value = selected.value.filter((id) => ids.has(id))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}

watch(
  () => props.year,
  (value) => {
    yearFrom.value = value
    yearTo.value = value
    customer.value = null
    selected.value = []
    load()
  },
  { immediate: true },
)

function toggleAll(event) {
  selected.value = event.target.checked ? rows.value.map((r) => r.order_id) : []
}
function selectBefore() {
  selected.value = rows.value.filter((r) => r.order_date < before.value).map((r) => r.order_id)
}

async function settle(settled) {
  const count = selected.value.length
  try {
    await ElMessageBox.confirm(
      t(settled ? 'accounting.ledger.settleConfirm' : 'accounting.ledger.unsettleConfirm', { count }),
      t(settled ? 'accounting.ledger.settle' : 'accounting.ledger.unsettle'),
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await ledgerSettleApi(selected.value, settled)
    selected.value = []
    await load()
    emit('changed')
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
}

// 静默刷新：保存时用户可能已经在改下一格，不能盖住表格
async function save(row, payload) {
  try {
    await ledgerUpdateApi(row.order_id, payload)
    emit('changed')
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
  await load({ silent: true })
}

async function closeVouchers() {
  current.value = null
  await load({ silent: true })
}
</script>

<style scoped>
.tools { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 12px; font-size: 13px; }
.panel.tools { padding: 12px 16px; }
.tools label { display: inline-flex; align-items: center; gap: 6px; }
.f-cust { width: 220px; }
.f-year { width: 90px; }
.tools :deep(.f-before) { width: 150px; }
.legend { margin-left: auto; font-size: 12px; color: var(--erp-muted); }
.totals { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 14px; }
.total { padding: 12px 16px; border: 1px solid var(--erp-border); border-radius: 12px; background: var(--erp-panel); font-size: 13px; }
.total b { display: block; margin-top: 6px; font-size: 22px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.total.outstanding b { color: #a52e41; }
.ledger { width: 100%; min-width: 1100px; border-collapse: collapse; font-size: 13px; }
.ledger th { background: #f8fafb; color: var(--erp-muted); font-size: 12px; text-align: left; padding: 9px 8px; white-space: nowrap; }
.ledger td { padding: 9px 8px; border-bottom: 1px solid var(--erp-border); vertical-align: middle; white-space: nowrap; }
.ledger td small { display: block; font-size: 12px; }
.ledger td.num small { display: inline; margin-right: 4px; }
.ledger .num { text-align: right; font-variant-numeric: tabular-nums; padding-right: 15px; }
/* 可编辑格子自带 7px 内边距和边框，这里扣掉，让数字与表头、合计右边对齐 */
.ledger td.num.edit { padding-right: 8px; }
.ledger .col-paidOn, .ledger .col-note { padding-left: 15px; }
.ledger td.col-paidOn { padding-left: 8px; }
.ledger td.note { padding-left: 8px; }
/* 横向滚动时固定勾选框和订单编号 */
.ledger tr > :nth-child(1) { position: sticky; left: 0; z-index: 1; width: 34px; min-width: 34px; box-sizing: border-box; background: var(--erp-panel); }
.ledger tr > :nth-child(2) { position: sticky; left: 34px; z-index: 1; }
.ledger tbody tr:not(.sub) > :nth-child(2) { background: var(--erp-panel); }
.ledger td.sum-label { max-width: 170px; white-space: normal; background: #f4f8f8; }
.ledger thead tr > :nth-child(-n + 2) { background: #f8fafb; }
.ledger tr.sub > :nth-child(1), .ledger tfoot tr > :nth-child(1) { background: #f4f8f8; }
.ledger tr.sub td, .ledger tfoot td { background: #f4f8f8; font-weight: 700; }
.ledger tfoot td { border-top: 2px solid var(--erp-accent); }
.ledger td.note { max-width: 200px; }
.ledger td.note :deep(.cell-input) { min-width: 180px; }
.ledger :deep(.f-paid-on) { width: 130px; }
.ledger :deep(.f-paid-on .el-input__prefix) { display: none; }
.ledger :deep(.f-paid-on .el-input__wrapper) { padding: 0 7px; }
.ledger :deep(.f-paid-on .el-input__wrapper) { box-shadow: none; background: transparent; }
.ledger :deep(.f-paid-on .el-input__wrapper:hover), .ledger :deep(.f-paid-on .el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px var(--erp-border) inset; }
.ledger :deep(.f-paid-on input) { color: #a4560a; }
.status { display: inline-block; border-radius: 999px; padding: 1px 10px; font-size: 12px; font-weight: 700; }
.status.paid { background: #e3f4ea; color: #1f6b45; }
.status.unpaid { background: #fbe9ec; color: #a52e41; }
.auto { color: #2a5f9f; }
.manual { color: #a4560a; }
.over { color: #a52e41; font-weight: 700; }
.strong { font-weight: 700; }
.draft { color: #a4560a; }
.prod { display: flex; align-items: center; gap: 8px; max-width: 240px; white-space: normal; }
.prod img { width: 34px; height: 34px; border-radius: 6px; object-fit: cover; flex: none; }
.foot { margin: 12px 0 0; font-size: 12px; }
</style>
