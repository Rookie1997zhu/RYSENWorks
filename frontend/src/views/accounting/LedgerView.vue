<template>
  <div>
    <div class="panel tools">
      <el-select v-model="customer" class="f-cust" clearable :placeholder="t('accounting.ledger.allCustomers')" @change="load">
        <el-option v-for="c in customers" :key="c.id" :value="c.id" :label="c.name" />
      </el-select>
      <label>{{ t('accounting.ledger.yearFrom') }}
        <el-input-number v-model="yearFrom" :min="2000" :max="yearTo" :controls="false" class="f-year" @change="load" />
      </label>
      <label>{{ t('accounting.ledger.yearTo') }}
        <el-input-number v-model="yearTo" :min="yearFrom" :max="2100" :controls="false" class="f-year" @change="load" />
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
              <th v-for="key in COLUMNS" :key="key">{{ t(`accounting.ledger.${key}`) }}</th>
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
              <td class="num auto">{{ row.quantity.toLocaleString() }}</td>
              <td class="num">
                <button type="button" class="cell-btn" :class="row.amount_source === 'manual' ? 'manual' : 'auto'" :title="t('accounting.ledger.edit')" @click="openEdit(row)">
                  {{ formatMoney(row.amount) }}
                </button>
                <small v-if="row.amount_source === 'pi_draft'" class="draft">{{ t('accounting.ledger.draft') }}</small>
              </td>
              <td class="num manual">{{ formatMoney(row.paid) }}</td>
              <td class="num" :class="{ over: Number(row.balance) < 0 }">
                {{ row.settled ? t('accounting.ledger.settled') : formatMoney(row.balance) }}
              </td>
              <td class="manual">{{ row.paid_on || '—' }}</td>
              <td>
                <template v-if="row.shipments.length">
                  <div v-for="s in row.shipments" :key="s.id" class="manual">{{ s.shipped_on }}</div>
                </template>
                <span v-else class="auto">{{ row.stage_shipped_on || '—' }}</span>
              </td>
              <td class="num">
                <div v-for="s in row.shipments" :key="s.id" class="manual">{{ s.quantity.toLocaleString() }}</div>
                <span v-if="!row.shipments.length">—</span>
              </td>
              <td class="num">{{ row.shipped_qty.toLocaleString() }}</td>
              <td class="num" :class="{ over: row.unshipped_qty < 0 }">{{ row.unshipped_qty.toLocaleString() }}</td>
              <td class="auto">{{ row.delivery_date || '—' }}</td>
              <td class="note manual">
                <button type="button" class="cell-btn manual" :title="t('accounting.ledger.edit')" @click="openEdit(row)">{{ row.note || '＋' }}</button>
              </td>
              <td>
                <el-button size="small" @click="current = row.order_id">{{ t('accounting.ledger.register') }} · {{ row.payment_count }}</el-button>
              </td>
            </tr>
            <tr class="sub">
              <td></td>
              <td class="sum-label">{{ t('accounting.ledger.subtotal', { name: group.customer_name, count: group.subtotal.count }) }}</td>
              <td colspan="2"></td>
              <td class="num">{{ group.subtotal.quantity.toLocaleString() }}</td>
              <td class="num">{{ formatMoney(group.subtotal.amount) }}</td>
              <td class="num">{{ formatMoney(group.subtotal.paid) }}</td>
              <td class="num">{{ formatMoney(group.subtotal.balance) }}</td>
              <td colspan="3"></td>
              <td class="num">{{ group.subtotal.shipped_qty.toLocaleString() }}</td>
              <td class="num">{{ group.subtotal.unshipped_qty.toLocaleString() }}</td>
              <td colspan="3"></td>
            </tr>
          </tbody>
          <tfoot v-if="totals">
            <tr>
              <td></td>
              <td class="sum-label">{{ t('accounting.ledger.total', { count: totals.count }) }}</td>
              <td colspan="2"></td>
              <td class="num">{{ totals.quantity.toLocaleString() }}</td>
              <td class="num">{{ formatMoney(totals.order_amount) }}</td>
              <td class="num">{{ formatMoney(totals.received) }}</td>
              <td class="num">{{ formatMoney(totals.balance) }}</td>
              <td colspan="3"></td>
              <td class="num">{{ totals.shipped_qty.toLocaleString() }}</td>
              <td class="num">{{ totals.unshipped_qty.toLocaleString() }}</td>
              <td colspan="3"></td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p class="muted foot">{{ t('accounting.ledger.footnote') }}</p>
    </div>

    <PaymentDialog :row="currentRow" @close="current = null" @changed="load" />

    <el-dialog :model-value="Boolean(editing)" :title="editing ? t('accounting.dialog.editTitle', { no: editing.order_no }) : ''" width="min(460px, 96vw)" @close="editing = null">
      <el-form label-position="top" @submit.prevent>
        <el-form-item :label="t('accounting.dialog.amountOverride')">
          <el-input v-model="form.amount_override" inputmode="decimal" clearable :placeholder="t('accounting.dialog.amountHint')" />
        </el-form-item>
        <el-form-item :label="t('accounting.ledger.note')">
          <el-input v-model="form.note" type="textarea" :rows="3" maxlength="2000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editing = null">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="saveEdit">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ledgerApi, ledgerSettleApi, ledgerUpdateApi } from '@/api/accounting'
import PaymentDialog from './PaymentDialog.vue'
import { errorText, formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, summary: { type: Object, default: null } })
const emit = defineEmits(['changed'])
const { t } = useI18n()

const COLUMNS = ['orderNo', 'customer', 'product', 'quantity', 'amount', 'paid', 'balance', 'paidOn', 'shippedOn', 'batchQty', 'shippedQty', 'unshippedQty', 'deliveryDate', 'note', 'records']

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
const editing = ref(null)
const form = reactive({ amount_override: '', note: '' })

const rows = computed(() => groups.value.flatMap((g) => g.rows))
const currentRow = computed(() => rows.value.find((r) => r.order_id === current.value) || null)
const allSelected = computed(() => rows.value.length > 0 && selected.value.length === rows.value.length)
const totalCards = computed(() => [
  { key: 'amount', label: 'orderAmountTotal', value: totals.value?.order_amount },
  { key: 'received', label: 'received', value: totals.value?.received },
  { key: 'outstanding', label: 'outstanding', value: totals.value?.outstanding },
  { key: 'overpaid', label: 'overpaid', value: totals.value?.overpaid },
])

async function load() {
  loading.value = true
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

function openEdit(row) {
  editing.value = row
  form.amount_override = row.amount_source === 'manual' ? row.amount : ''
  form.note = row.note
}
async function saveEdit() {
  try {
    await ledgerUpdateApi(editing.value.order_id, {
      amount_override: String(form.amount_override ?? '').trim() || null,
      note: form.note,
    })
    editing.value = null
    await load()
    ElMessage.success(t('accounting.saved'))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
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
.ledger { width: 100%; min-width: 1500px; border-collapse: collapse; font-size: 13px; }
.ledger th { background: #f8fafb; color: var(--erp-muted); font-size: 12px; text-align: left; padding: 9px 8px; white-space: nowrap; }
.ledger td { padding: 9px 8px; border-bottom: 1px solid var(--erp-border); vertical-align: top; white-space: nowrap; }
.ledger td small { display: block; font-size: 12px; }
.ledger .num { text-align: right; font-variant-numeric: tabular-nums; }
/* 横向滚动时固定勾选框和订单编号 */
.ledger tr > :nth-child(1) { position: sticky; left: 0; z-index: 1; width: 34px; min-width: 34px; box-sizing: border-box; background: var(--erp-panel); }
.ledger tr > :nth-child(2) { position: sticky; left: 34px; z-index: 1; }
.ledger tbody tr:not(.sub) > :nth-child(2) { background: var(--erp-panel); }
.ledger td.sum-label { max-width: 170px; white-space: normal; background: #f4f8f8; }
.ledger thead tr > :nth-child(-n + 2) { background: #f8fafb; }
.ledger tr.sub > :nth-child(1), .ledger tfoot tr > :nth-child(1) { background: #f4f8f8; }
.ledger tr.sub td, .ledger tfoot td { background: #f4f8f8; font-weight: 700; }
.ledger tfoot td { border-top: 2px solid var(--erp-accent); }
.ledger td.note { max-width: 200px; overflow: hidden; text-overflow: ellipsis; }
.auto { color: #2a5f9f; }
.manual { color: #a4560a; }
.over { color: #a52e41; font-weight: 700; }
.strong { font-weight: 700; }
.draft { color: #a4560a; }
.cell-btn { border: 0; background: none; padding: 0; font: inherit; cursor: pointer; text-decoration: underline dotted; }
.prod { display: flex; align-items: center; gap: 8px; max-width: 240px; white-space: normal; }
.prod img { width: 34px; height: 34px; border-radius: 6px; object-fit: cover; flex: none; }
.foot { margin: 12px 0 0; font-size: 12px; }
</style>
