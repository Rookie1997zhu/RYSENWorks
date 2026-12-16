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
        <SearchCapsule
          v-model="keyword"
          :placeholder="t('accounting.ledger.searchPlaceholder')"
          :button-label="t('common.search')"
        />
        <select v-model="statusFilter" class="filter-select" :aria-label="t('accounting.ledger.status')">
          <option value="all">{{ t('accounting.ledger.allStatus') }}</option>
          <option v-for="(label, key) in STATUS_KEYS" :key="key" :value="key">{{ t(`accounting.ledger.${label}`) }}</option>
        </select>
        <el-button class="export-btn" :loading="exporting" :disabled="!rows.length" @click="exportSheet">
          {{ t('accounting.ledger.export') }}
        </el-button>
        <label>{{ t('accounting.ledger.before') }}
          <el-date-picker v-model="before" type="date" value-format="YYYY-MM-DD" class="f-before" />
        </label>
        <el-button size="small" :disabled="!before" @click="selectBefore">{{ t('accounting.ledger.selectBefore') }}</el-button>
        <span class="muted">{{ t('accounting.ledger.selected', { count: selected.length }) }}</span>
        <el-button size="small" type="primary" :disabled="!selected.length" @click="settle(true)">{{ t('accounting.ledger.settle') }}</el-button>
        <el-button size="small" :disabled="!selected.length" @click="settle(false)">{{ t('accounting.ledger.unsettle') }}</el-button>
      </div>

      <p v-if="!loading && !groups.length" class="muted">{{ t('accounting.ledger.empty') }}</p>
      <p v-else-if="!sortedGroups.length" class="muted">{{ t('accounting.ledger.noMatch') }}</p>
      <div v-else ref="tableBox" class="table-scroll">
        <table class="ledger">
          <thead>
            <tr>
              <th><input type="checkbox" :checked="allSelected" :aria-label="t('accounting.ledger.settle')" @change="toggleAll" /></th>
              <th v-for="key in COLUMNS" :key="key" :class="[`col-${key}`, { num: NUMBER_COLUMNS.includes(key) }]">
                <template v-if="key === 'orderNo'">
                  <template v-for="(name, i) in SORT_KEYS" :key="name">
                    <span v-if="i"> / </span>
                    <button type="button" class="sort" :class="{ on: sort.key === name }" @click="toggleSort(name)">
                      {{ t(`accounting.ledger.${name}`) }}<span v-if="sort.key === name">{{ sort.asc ? ' ▲' : ' ▼' }}</span>
                    </button>
                  </template>
                </template>
                <template v-else>{{ t(`accounting.ledger.${key}`) }}</template>
              </th>
            </tr>
          </thead>
          <tbody v-for="group in sortedGroups" :key="group.customer_id">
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
              <td class="num">{{ row.shipped_qty?.toLocaleString() ?? '—' }}</td>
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
                <button type="button" class="pay-btn" :title="t('accounting.ledger.payments')" @click="paying = row.order_id">
                  {{ formatMoney(row.paid) }}
                </button>
              </td>
              <td class="col-paidOn manual">
                <button type="button" class="pay-btn" :title="t('accounting.ledger.payments')" @click="paying = row.order_id">
                  <template v-if="row.payment_count">
                    {{ row.paid_on || '—' }}<span class="muted">{{ t('accounting.ledger.times', { count: row.payment_count }) }}</span>
                  </template>
                  <span v-else class="muted">{{ t('accounting.ledger.addPayment') }}</span>
                </button>
              </td>
              <td class="num" :class="{ over: Number(row.balance) < 0 }">{{ formatMoney(row.balance) }}</td>
              <td><span class="status" :class="row.pay_status">{{ t(`accounting.ledger.${STATUS_KEYS[row.pay_status]}`) }}</span></td>
              <td class="col-shipDate">
                <el-date-picker
                  class="f-cell-date"
                  :class="row.shipped_source === 'manual' ? 'manual' : 'auto'"
                  type="date"
                  value-format="YYYY-MM-DD"
                  :clearable="row.shipped_source === 'manual'"
                  :model-value="row.shipped_on"
                  :placeholder="t('accounting.ledger.pickDate')"
                  :aria-label="t('accounting.ledger.shipDate')"
                  @update:model-value="save(row, { shipped_on: $event || null })"
                />
              </td>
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
              <td colspan="3"></td>
              <td class="num">{{ formatMoney(group.subtotal.amount) }}</td>
              <td class="num">{{ formatMoney(group.subtotal.paid) }}</td>
              <td></td>
              <td class="num">{{ formatMoney(group.subtotal.balance) }}</td>
              <td colspan="4"></td>
            </tr>
          </tbody>
          <tfoot v-if="shownTotals">
            <tr>
              <td></td>
              <td class="sum-label">{{ t('accounting.ledger.total', { count: shownTotals.count }) }}</td>
              <td colspan="3"></td>
              <td class="num">{{ formatMoney(shownTotals.order_amount) }}</td>
              <td class="num">{{ formatMoney(shownTotals.received) }}</td>
              <td></td>
              <td class="num">{{ formatMoney(shownTotals.balance) }}</td>
              <td colspan="4"></td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p class="muted foot">{{ t('accounting.ledger.footnote') }}</p>
    </div>

    <PaymentDialog :row="payingRow" @close="paying = null" @changed="onPaymentsChanged" />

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
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ledgerApi, ledgerExportApi, ledgerSettleApi, ledgerUpdateApi } from '@/api/accounting'
import { saveBlob } from '@/utils/fileDownload'
import AttachmentBox from './AttachmentBox.vue'
import EditableCell from './EditableCell.vue'
import PaymentDialog from './PaymentDialog.vue'
import SearchCapsule from '@/components/SearchCapsule.vue'
import { errorText, formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, summary: { type: Object, default: null } })
const emit = defineEmits(['changed'])
const { t, locale } = useI18n()

const COLUMNS = ['orderNo', 'customer', 'product', 'shipQty', 'amount', 'paid', 'paidOn', 'balance', 'status', 'shipDate', 'note', 'voucher']
const NUMBER_COLUMNS = ['shipQty', 'amount', 'paid', 'balance']
const SORT_KEYS = ['orderNo', 'orderDate']
const STATUS_KEYS = { paid: 'statusPaid', partial: 'statusPartial', unpaid: 'statusUnpaid' }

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
const paying = ref(null)
const sort = ref({ key: 'orderNo', asc: true })

// 按数字大小比较编号：169 → 169A → 170
const byOrderNo = (a, b) => a.order_no.localeCompare(b.order_no, undefined, { numeric: true })

// 搜索（订单号/客户/品名/备注）+ 付款状态筛选，都在前端过滤，打字即时生效
const keyword = ref('')
const statusFilter = ref('all')
const filterActive = computed(() => Boolean(keyword.value.trim()) || statusFilter.value !== 'all')
function matchRow(row) {
  if (statusFilter.value !== 'all' && row.pay_status !== statusFilter.value) return false
  const word = keyword.value.trim().toLowerCase()
  if (!word) return true
  return [row.order_no, row.customer_name, row.name, row.note].some((v) => String(v || '').toLowerCase().includes(word))
}
const sumOf = (list, key) => list.reduce((acc, r) => (r[key] == null ? acc : acc + Number(r[key])), 0).toFixed(2)
const subtotalOf = (list) => ({ count: list.length, amount: sumOf(list, 'amount'), paid: sumOf(list, 'paid'), balance: sumOf(list, 'balance') })
const sortedGroups = computed(() => {
  const compare =
    sort.value.key === 'orderDate' ? (a, b) => a.order_date.localeCompare(b.order_date) || byOrderNo(a, b) : byOrderNo
  const direction = sort.value.asc ? 1 : -1
  return groups.value
    .map((g) => {
      const list = filterActive.value ? g.rows.filter(matchRow) : g.rows
      return { ...g, rows: [...list].sort((a, b) => direction * compare(a, b)), subtotal: filterActive.value ? subtotalOf(list) : g.subtotal }
    })
    .filter((g) => g.rows.length)
})
// 筛选时，小计和合计只算看得到的订单；上方四张卡片仍是全年汇总
const shownTotals = computed(() => {
  if (!totals.value) return null
  if (!filterActive.value) return totals.value
  const sub = subtotalOf(rows.value)
  return { count: sub.count, order_amount: sub.amount, received: sub.paid, balance: sub.balance }
})
const rows = computed(() => sortedGroups.value.flatMap((g) => g.rows))
// 筛选变化后，看不到的订单不能留在已勾选里（否则"标记已付"会误伤）
watch([keyword, statusFilter], () => {
  const visible = new Set(rows.value.map((r) => r.order_id))
  selected.value = selected.value.filter((id) => visible.has(id))
  nextTick(fitTable)
})
const payingRow = computed(() => rows.value.find((r) => r.order_id === paying.value) || null)
function toggleSort(key) {
  sort.value = { key, asc: sort.value.key === key ? !sort.value.asc : true }
}
const currentRow = computed(() => rows.value.find((r) => r.order_id === current.value) || null)
const allSelected = computed(() => rows.value.length > 0 && selected.value.length === rows.value.length)
const totalCards = computed(() => [
  { key: 'amount', label: 'orderAmountTotal', value: totals.value?.order_amount },
  { key: 'received', label: 'received', value: totals.value?.received },
  { key: 'outstanding', label: 'outstanding', value: totals.value?.outstanding },
  { key: 'overpaid', label: 'overpaid', value: totals.value?.overpaid },
])

// 表格区高度 = 从表格顶部到窗口底部，表格自己上下滚动，表头吸顶不消失
const tableBox = ref(null)
const TOPBAR = 62
function fitTable() {
  const el = tableBox.value
  if (!el) return
  const top = Math.max(el.getBoundingClientRect().top, TOPBAR)
  el.style.maxHeight = `${Math.max(320, window.innerHeight - top - 16)}px`
}
onMounted(() => {
  window.addEventListener('scroll', fitTable, { passive: true })
  window.addEventListener('resize', fitTable)
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', fitTable)
  window.removeEventListener('resize', fitTable)
})

async function load({ silent = false } = {}) {
  loading.value = !silent
  try {
    const params = { year_from: yearFrom.value, year_to: yearTo.value }
    if (customer.value) params.customer = customer.value
    const data = (await ledgerApi(params)).data
    groups.value = data.groups
    totals.value = data.totals
    nextTick(fitTable)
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
// 导出页面上当前看到的订单（含搜索、筛选和排序）
const exporting = ref(false)
async function exportSheet() {
  exporting.value = true
  try {
    const blob = await ledgerExportApi({
      year_from: yearFrom.value,
      year_to: yearTo.value,
      order_ids: rows.value.map((r) => r.order_id),
      lang: locale.value.startsWith('ko') ? 'ko' : 'zh',
    })
    const now = new Date()
    const day = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, '0')).join('-')
    saveBlob(blob, `${t('accounting.ledger.exportName')}_${day}.xlsx`)
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    exporting.value = false
  }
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

async function onPaymentsChanged() {
  emit('changed')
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
.ledger .col-paidOn, .ledger .col-shipDate, .ledger .col-note { padding-left: 15px; }
.ledger td.col-paidOn, .ledger td.col-shipDate { padding-left: 8px; }
/* 多出来的宽度全给备注列，其余列按内容收紧 */
.ledger th.col-note { width: 100%; min-width: 160px; }
.ledger td.note { padding-left: 8px; }
/* 横向滚动时固定勾选框和订单编号 */
.ledger tr > :nth-child(1) { position: sticky; left: 0; z-index: 1; width: 34px; min-width: 34px; box-sizing: border-box; background: var(--erp-panel); }
.ledger tr > :nth-child(2) { position: sticky; left: 34px; z-index: 1; }
.ledger tbody tr:not(.sub) > :nth-child(2) { background: var(--erp-panel); }
.ledger td.sum-label { min-width: 170px; max-width: 170px; white-space: normal; background: #f4f8f8; }
.ledger thead tr > :nth-child(-n + 2) { background: #f8fafb; z-index: 3; }
/* 表头固定：表格区自己负责上下滚动，表头吸在顶部 */
.table-scroll { min-height: 320px; overflow: auto; }
.ledger thead tr > th { position: sticky; top: 0; z-index: 2; box-shadow: 0 1px 0 var(--erp-border); }
.ledger tr.sub > :nth-child(1), .ledger tfoot tr > :nth-child(1) { background: #f4f8f8; }
.ledger tr.sub td, .ledger tfoot td { background: #f4f8f8; font-weight: 700; }
.ledger tfoot td { border-top: 2px solid var(--erp-accent); }
.ledger td.note { max-width: 0; }
.ledger td.note :deep(.cell-input) { min-width: 180px; }
.filter-select { flex: 0 1 130px; height: 32px; padding: 0 8px; border: 1px solid var(--erp-border); border-radius: 8px; background: #fff; color: #1b2b32; font: inherit; font-size: 13px; cursor: pointer; }
.ledger :deep(.f-cell-date) { width: 122px; }
.ledger :deep(.f-cell-date .el-input__prefix) { display: none; }
.ledger :deep(.f-cell-date .el-input__wrapper) { padding: 0 7px; box-shadow: none; background: transparent; }
.ledger :deep(.f-cell-date .el-input__wrapper:hover), .ledger :deep(.f-cell-date .el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px var(--erp-border) inset; }
.ledger :deep(.f-cell-date.auto input) { color: #2a5f9f; }
.ledger :deep(.f-cell-date.manual input) { color: #a4560a; }
.pay-btn { border: 1px dashed transparent; border-radius: 6px; background: none; padding: 2px 6px; font: inherit; color: inherit; cursor: pointer; }
.pay-btn:hover, .pay-btn:focus-visible { border-color: var(--erp-border); background: var(--erp-panel); }
.sort { border: 0; background: none; padding: 0; font: inherit; color: inherit; cursor: pointer; }
.sort.on { color: var(--erp-accent); font-weight: 700; }
.status { display: inline-block; border-radius: 999px; padding: 1px 10px; font-size: 12px; font-weight: 700; }
.status.paid { background: #e3f4ea; color: #1f6b45; }
.status.unpaid { background: #fbe9ec; color: #a52e41; }
.status.partial { background: #fdf0dc; color: #8a5200; }
.auto { color: #2a5f9f; }
.manual { color: #a4560a; }
.over { color: #a52e41; font-weight: 700; }
.strong { font-weight: 700; }
.draft { color: #a4560a; }
.prod { display: flex; align-items: center; gap: 8px; width: 230px; white-space: normal; }
.prod img { width: 34px; height: 34px; border-radius: 6px; object-fit: cover; flex: none; }
.foot { margin: 12px 0 0; font-size: 12px; }
</style>
