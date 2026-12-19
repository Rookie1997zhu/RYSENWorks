<template>
  <div class="sales" v-loading="loading">
    <div class="panel">
      <h3>{{ t('accounting.sales.title', { month }) }}</h3>
      <div class="sums">
        <span>{{ t('accounting.sales.salesTotal') }} <b class="auto">{{ formatMoney(totals.sales) }}</b></span>
        <span>{{ t('accounting.sales.costTotal') }} <b class="auto">{{ formatMoney(totals.cost) }}</b></span>
        <span>{{ t('accounting.sales.profit') }} <b class="auto">{{ formatMoney(totals.profit) }}</b></span>
        <span class="muted small">{{ t('accounting.sales.sumsHint') }}</span>
      </div>
      <p v-if="totals.missing_count > 0" class="banner" role="alert">
        {{ t('accounting.sales.missingBanner', { count: totals.missing_count, amount: formatMoney(totals.missing_sales) }) }}
      </p>
      <p v-if="totals.held_count > 0" class="banner" role="status">
        {{ t('accounting.sales.heldBanner', { count: totals.held_count, amount: formatMoney(totals.held_cost) }) }}
      </p>

      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>{{ t('accounting.sales.orderNo') }}</th>
              <th>{{ t('accounting.sales.customer') }}</th>
              <th>{{ t('accounting.sales.name') }}</th>
              <th class="num">{{ t('accounting.sales.quantity') }}</th>
              <th class="num">{{ t('accounting.sales.amount') }}</th>
              <th class="num">{{ t('accounting.sales.cost') }}</th>
              <th>{{ t('accounting.sales.costSource') }}</th>
              <th class="num">{{ t('accounting.sales.profit') }}</th>
              <th class="num">{{ t('accounting.sales.marginRate') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loaded && !orders.length">
              <td colspan="9" class="muted">{{ t('accounting.sales.empty') }}</td>
            </tr>
            <tr v-for="o in orders" :key="o.order_id">
              <td>
                <router-link class="auto strong" :to="{ name: 'order-detail', params: { id: o.order_id } }">{{ o.order_no }}</router-link>
              </td>
              <td>{{ o.customer_name || '—' }}</td>
              <td class="name">{{ o.name || '—' }}</td>
              <td class="num">{{ qty(o.quantity) }}</td>
              <td class="num" :class="{ auto: o.amount != null }">
                <small v-if="o.amount_source === 'pi_draft'" class="tag un">{{ t('accounting.sales.draft') }}</small>
                {{ formatMoney(o.amount) }}
              </td>
              <td class="num" :class="costClass(o)">
                <EditableCell
                  money
                  :value="o.cost_source === 'manual' ? o.cost : ''"
                  :placeholder="o.cost || ''"
                  :label="t('accounting.sales.costLabel')"
                  @save="(v) => saveCost(o, v)"
                >
                  <span v-if="o.cost_source" class="cost-val">{{ formatMoney(o.cost) }}</span>
                  <span v-else class="fill">{{ t('accounting.sales.fillCost') }}</span>
                </EditableCell>
              </td>
              <td>
                <template v-if="o.cost_source === 'manual'">
                  <span class="tag man">{{ t('accounting.sales.manual') }}</span>
                  <button type="button" class="lnk" @click="saveCost(o, null)">{{ t('accounting.sales.clear') }}</button>
                  <span v-if="o.bom" class="muted small bomref">{{ bomText(o.bom, true) }}</span>
                </template>
                <template v-else-if="o.cost_source === 'bom' || o.cost_source === 'bom_draft'">
                  <span class="tag pub">{{ t('accounting.sales.bom') }}</span>
                  <span v-if="o.cost_source === 'bom_draft'" class="tag un">{{ t('accounting.sales.draft') }}</span>
                  <span v-if="o.bom?.price_missing" class="tag un">{{ t('accounting.sales.priceMissing') }}</span>
                  <span class="muted small">{{ bomText(o.bom) }}</span>
                </template>
                <template v-else>
                  <span class="tag un">{{ t('accounting.sales.pending') }}</span>
                  <span class="muted small">{{ o.has_bom ? t('accounting.sales.bomIncomplete') : t('accounting.sales.noBom') }}</span>
                </template>
              </td>
              <td class="num" :class="{ muted: o.profit == null }">{{ formatMoney(o.profit) }}</td>
              <td class="num" :class="{ muted: o.margin == null }">{{ pct(o.margin) }}</td>
            </tr>
          </tbody>
          <tfoot v-if="orders.length">
            <tr>
              <td colspan="4">{{ t('accounting.sales.total', { count: orders.length }) }}</td>
              <td class="num">{{ formatMoney(totals.sales) }}</td>
              <td class="num">{{ formatMoney(totals.cost) }}</td>
              <td></td>
              <td class="num">{{ formatMoney(totals.profit) }}</td>
              <td class="num">{{ pct(totals.margin) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p class="muted small">{{ t('accounting.sales.footHint') }}</p>

      <h4>{{ t('accounting.sales.noteTitle') }}</h4>
      <el-input v-model="note" type="textarea" :rows="2" maxlength="2000" :placeholder="t('accounting.sales.note')" />
      <!-- 本月还没有记录时也能保存（备注可空），保存后才能上传凭证 -->
      <el-button class="save" type="primary" :loading="saving" :disabled="!loaded || (recordId != null && note === savedNote)" @click="saveNote">{{ t('common.save') }}</el-button>
      <AttachmentBox owner-type="sales" :owner-id="recordId" />
    </div>

    <div class="panel">
      <h3>{{ t('accounting.sales.summary') }}</h3>
      <dl>
        <dt>{{ t('accounting.sales.summarySales') }}</dt>
        <dd>{{ formatMoney(totals.sales) }}</dd>
        <dt>{{ t('accounting.sales.summaryCost') }}</dt>
        <dd>{{ formatMoney(totals.cost) }}</dd>
        <dt>{{ t('accounting.sales.margin') }}</dt>
        <dd>{{ pct(totals.margin) }}</dd>
        <dt>{{ t('accounting.sales.received') }}</dt>
        <dd>{{ formatMoney(received) }}</dd>
      </dl>
      <p class="muted small">{{ t('accounting.sales.allAuto') }}</p>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { ledgerUpdateApi, salesApi, salesSaveApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import EditableCell from './EditableCell.vue'
import { errorText, formatMoney2 as formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, month: { type: Number, required: true } })
const emit = defineEmits(['changed'])
const { t } = useI18n()

const orders = ref([])
const totals = ref({})
const received = ref(null)
const recordId = ref(null)
const note = ref('')
const savedNote = ref('')
const loading = ref(false)
const loaded = ref(false)
const saving = ref(false)

const num = (v, digits = 2) => Number(v).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: 4 })
const qty = (v) => (v == null ? '—' : Number(v).toLocaleString('en-US'))
const pct = (v) => (v == null ? '—' : `${(Number(v) * 100).toFixed(1)}%`)
const costClass = (o) => (o.cost_source === 'manual' ? 'manual' : o.cost_source ? 'auto' : '')
// “单件 × 数量”
const bomText = (bom, ref = false) => {
  const part = bom.unit != null && bom.quantity != null ? `${num(bom.unit)} × ${qty(bom.quantity)}` : ''
  return ref ? `${t('accounting.sales.bomRef')} ${part}`.trim() : part
}

async function load() {
  loading.value = true
  try {
    const data = (await salesApi(props.year, props.month)).data
    orders.value = data.orders
    totals.value = data.totals
    received.value = data.received
    recordId.value = data.record?.id ?? null
    // 只在没有未保存的修改时才用服务器上的备注覆盖输入框
    const serverNote = data.record?.note ?? ''
    if (note.value === savedNote.value) note.value = serverNote
    savedNote.value = serverNote
    loaded.value = true
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
load()

// 成本失焦即保存：排队依次执行，上一笔还在保存时再改的不会丢
let queue = Promise.resolve()
function saveCost(order, value) {
  queue = queue.then(async () => {
    try {
      await ledgerUpdateApi(order.order_id, { cost_override: value })
      await load()
      emit('changed')
      ElMessage.success(t('accounting.saved'))
    } catch (e) {
      ElMessage.error(errorText(e, t('common.error')))
    }
  })
  return queue
}

async function saveNote() {
  saving.value = true
  try {
    await salesSaveApi(props.year, props.month, { note: note.value })
    await load()
    emit('changed')
    ElMessage.success(t('accounting.saved'))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.sales { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 1fr); gap: 14px; align-items: start; }
@media (max-width: 860px) { .sales { grid-template-columns: minmax(0, 1fr); } }
h3 { margin: 0 0 6px; font-size: 16px; }
h4 { margin: 18px 0 8px; }
.small { font-size: 12px; }
.sums { display: flex; flex-wrap: wrap; gap: 20px; margin: 10px 0 6px; font-size: 13px; }
.sums b { font-size: 18px; margin-left: 4px; }
.banner { margin: 8px 0; padding: 8px 12px; border-radius: 8px; background: #fdf0dc; color: #8a5200; font-size: 13px; }
table { width: 100%; min-width: 900px; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px; border-bottom: 1px solid var(--erp-border); text-align: left; white-space: nowrap; vertical-align: middle; }
thead th { background: #f8fafb; color: var(--erp-muted); font-size: 12px; }
tfoot td { background: #f4f8f8; font-weight: 700; border-top: 2px solid var(--erp-accent); }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.name { max-width: 180px; overflow: hidden; text-overflow: ellipsis; }
.auto { color: #2a5f9f; }
.manual { color: #a4560a; }
.strong { font-weight: 700; }
.fill { color: #a4560a; font-size: 12px; }
.tag { display: inline-block; margin-right: 4px; border-radius: 6px; padding: 1px 8px; font-size: 12px; font-weight: 700; }
.tag.pub { background: #e3eef9; color: #2a5f9f; }
.tag.man { background: #fdf0dc; color: #8a5200; }
.tag.un { background: #f1f1f1; color: #666; }
.lnk { border: 0; background: none; padding: 2px 6px; font: inherit; font-size: 12px; color: var(--erp-accent); cursor: pointer; }
.bomref { margin-left: 4px; }
.save { margin-top: 8px; }
dl { margin: 0; }
dt { font-size: 12px; color: var(--erp-muted); }
dd { margin: 4px 0 14px; font-size: 22px; font-weight: 800; color: #2a5f9f; font-variant-numeric: tabular-nums; }
</style>
