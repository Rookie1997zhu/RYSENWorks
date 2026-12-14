<template>
  <el-dialog
    :model-value="Boolean(row)"
    :title="row ? t('accounting.dialog.paymentsTitle', { no: row.order_no }) : ''"
    width="min(820px, 96vw)"
    destroy-on-close
    @close="emit('close')"
  >
    <template v-if="row">
      <p class="muted">
        {{ row.name }} · {{ row.customer_name }} · {{ row.quantity }} · {{ formatMoney(row.amount) }} ·
        {{ t('accounting.dialog.balance') }} {{ row.settled ? t('accounting.ledger.settled') : formatMoney(row.balance) }}
      </p>

      <h4>{{ t('accounting.dialog.payments') }}</h4>
      <div v-for="p in payments" :key="p.id" class="rec">
        <div class="rec-line">
          <el-date-picker v-model="p.paid_on" type="date" value-format="YYYY-MM-DD" :clearable="false" class="f-date" />
          <el-input v-model="p.amount" inputmode="decimal" class="f-amt" :placeholder="t('accounting.dialog.amount')" />
          <el-input v-model="p.note" maxlength="200" class="f-note" :placeholder="t('accounting.dialog.memo')" />
          <el-button size="small" @click="savePayment(p)">{{ t('common.save') }}</el-button>
          <el-button size="small" type="danger" @click="removePayment(p)">{{ t('common.delete') }}</el-button>
        </div>
        <AttachmentBox owner-type="payment" :owner-id="p.id" />
      </div>
      <div class="rec-line add">
        <el-date-picker v-model="draft.paid_on" type="date" value-format="YYYY-MM-DD" :placeholder="t('accounting.dialog.paidOn')" class="f-date" />
        <el-input v-model="draft.amount" inputmode="decimal" class="f-amt" :placeholder="t('accounting.dialog.amount')" />
        <el-input v-model="draft.note" maxlength="200" class="f-note" :placeholder="t('accounting.dialog.memo')" />
        <el-button type="primary" size="small" :disabled="!draft.paid_on || !draft.amount" @click="addPayment" :loading="busy">
          {{ t('accounting.dialog.addPayment') }}
        </el-button>
      </div>

      <h4>{{ t('accounting.dialog.shipments') }}</h4>
      <div v-for="s in shipments" :key="s.id" class="rec-line">
        <el-date-picker v-model="s.shipped_on" type="date" value-format="YYYY-MM-DD" :clearable="false" class="f-date" />
        <el-input v-model="s.quantity" inputmode="numeric" class="f-amt" :placeholder="t('accounting.dialog.qty')" />
        <el-button size="small" @click="saveShipment(s)">{{ t('common.save') }}</el-button>
        <el-button size="small" type="danger" @click="removeShipment(s)">{{ t('common.delete') }}</el-button>
      </div>
      <div class="rec-line add">
        <el-date-picker v-model="batch.shipped_on" type="date" value-format="YYYY-MM-DD" :placeholder="t('accounting.dialog.shippedOn')" class="f-date" />
        <el-input v-model="batch.quantity" inputmode="numeric" class="f-amt" :placeholder="t('accounting.dialog.qty')" />
        <el-button type="primary" size="small" :disabled="!batch.shipped_on || !batch.quantity" @click="addShipment" :loading="busy">
          {{ t('accounting.dialog.addShipment') }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  paymentCreateApi,
  paymentDeleteApi,
  paymentUpdateApi,
  paymentsApi,
  shipmentCreateApi,
  shipmentDeleteApi,
  shipmentUpdateApi,
} from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import { errorText, formatMoney } from './money'

const props = defineProps({ row: { type: Object, default: null } })
const emit = defineEmits(['close', 'changed'])
const { t } = useI18n()
const payments = ref([])
const shipments = ref([])
const draft = reactive({ paid_on: '', amount: '', note: '' })
const batch = reactive({ shipped_on: '', quantity: '' })

async function loadPayments() {
  payments.value = (await paymentsApi(props.row.order_id)).data.items
}

watch(
  () => props.row?.order_id,
  (id) => {
    Object.assign(draft, { paid_on: '', amount: '', note: '' })
    Object.assign(batch, { shipped_on: '', quantity: '' })
    payments.value = []
    if (id) loadPayments().catch((e) => ElMessage.error(errorText(e, t('common.error'))))
  },
  { immediate: true },
)
watch(
  () => props.row?.shipments,
  (rows) => {
    shipments.value = (rows || []).map((s) => ({ ...s }))
  },
  { immediate: true },
)

const busy = ref(false)
async function run(action, { reload = true } = {}) {
  if (busy.value) return
  busy.value = true
  try {
    await action()
    if (reload) await loadPayments()
    emit('changed')
    ElMessage.success(t('accounting.saved'))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    busy.value = false
  }
}
async function confirmed() {
  try {
    await ElMessageBox.confirm(t('accounting.deleteConfirm'), t('common.delete'), { type: 'warning' })
    return true
  } catch {
    return false
  }
}

const addPayment = () =>
  run(async () => {
    await paymentCreateApi(props.row.order_id, { ...draft })
    Object.assign(draft, { paid_on: '', amount: '', note: '' })
  })
const savePayment = (p) => run(() => paymentUpdateApi(p.id, { paid_on: p.paid_on, amount: p.amount, note: p.note }))
async function removePayment(p) {
  if (await confirmed()) await run(() => paymentDeleteApi(p.id))
}
const addShipment = () =>
  run(
    async () => {
      await shipmentCreateApi(props.row.order_id, { ...batch })
      Object.assign(batch, { shipped_on: '', quantity: '' })
    },
    { reload: false },
  )
const saveShipment = (s) =>
  run(() => shipmentUpdateApi(s.id, { shipped_on: s.shipped_on, quantity: s.quantity }), { reload: false })
async function removeShipment(s) {
  if (await confirmed()) await run(() => shipmentDeleteApi(s.id), { reload: false })
}
</script>

<style scoped>
h4 { margin: 18px 0 8px; }
.rec { padding-bottom: 8px; border-bottom: 1px solid var(--erp-border); margin-bottom: 8px; }
.rec-line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
.rec-line.add { padding: 10px; border: 1px dashed var(--erp-border); border-radius: 8px; }
.rec-line :deep(.f-date) { width: 150px; }
.f-amt { width: 140px; }
.f-note { flex: 1 1 180px; width: auto; }
</style>
