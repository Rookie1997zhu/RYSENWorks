<template>
  <el-dialog
    :model-value="Boolean(row)"
    :title="row ? t('accounting.dialog.paymentsTitle', { no: row.order_no }) : ''"
    width="min(760px, 96vw)"
    destroy-on-close
    @close="emit('close')"
  >
    <div v-if="row" v-loading="loading">
      <p class="sum">
        <span>{{ t('accounting.ledger.amount') }} <b>{{ formatMoney(row.amount) }}</b></span>
        <span>{{ t('accounting.ledger.paid') }} <b>{{ formatMoney(row.paid) }}</b></span>
        <span>{{ t('accounting.ledger.balance') }} <b>{{ formatMoney(row.balance) }}</b></span>
      </p>

      <p v-if="!loading && !payments.length" class="muted">{{ t('accounting.dialog.noPayments') }}</p>
      <div v-for="p in payments" :key="p.id" class="rec">
        <div class="line">
          <el-date-picker v-model="p.paid_on" type="date" value-format="YYYY-MM-DD" :clearable="false" class="f-date" :placeholder="t('accounting.dialog.paidOn')" @change="update(p, { paid_on: p.paid_on })" />
          <el-input v-model="p.amount" inputmode="decimal" class="f-amt" :aria-label="t('accounting.dialog.amount')" @change="update(p, { amount: clean(p.amount) })" />
          <el-input v-model="p.note" maxlength="200" class="f-note" :placeholder="t('accounting.dialog.memo')" @change="update(p, { note: p.note })" />
          <el-button size="small" type="danger" plain @click="remove(p)">{{ t('common.delete') }}</el-button>
        </div>
        <div class="line">
          <el-input v-model="p.remitter" maxlength="200" class="f-remit" :placeholder="t('accounting.dialog.remitter')" :aria-label="t('accounting.dialog.remitter')" @change="update(p, { remitter: p.remitter })" />
          <el-input v-model="p.voucher_no" maxlength="100" class="f-voucher" :placeholder="t('accounting.dialog.voucherNo')" :aria-label="t('accounting.dialog.voucherNo')" @change="update(p, { voucher_no: p.voucher_no })" />
          <el-select v-model="p.account" class="f-account" :placeholder="t('accounting.dialog.accountPick')" :aria-label="t('accounting.dialog.account')" @change="(v) => v && update(p, { account: v })">
            <el-option v-for="a in ACCOUNTS" :key="a" :value="a" :label="t(`accounting.expense.accounts.${a}`)" />
          </el-select>
        </div>
        <AttachmentBox owner-type="payment" :owner-id="p.id" />
      </div>

      <div class="line add">
        <el-date-picker v-model="draft.paid_on" type="date" value-format="YYYY-MM-DD" class="f-date" :placeholder="t('accounting.dialog.paidOn')" />
        <el-input v-model="draft.amount" inputmode="decimal" class="f-amt" :placeholder="t('accounting.dialog.amount')" />
        <el-input v-model="draft.note" maxlength="200" class="f-note" :placeholder="t('accounting.dialog.memo')" />
        <el-input v-model="draft.remitter" maxlength="200" class="f-remit" :placeholder="t('accounting.dialog.remitter')" />
        <el-input v-model="draft.voucher_no" maxlength="100" class="f-voucher" :placeholder="t('accounting.dialog.voucherNo')" />
        <el-select v-model="draft.account" class="f-account" :placeholder="t('accounting.dialog.account')" :aria-label="t('accounting.dialog.account')">
          <el-option v-for="a in ACCOUNTS" :key="a" :value="a" :label="t(`accounting.expense.accounts.${a}`)" />
        </el-select>
        <el-button type="primary" size="small" class="add-btn" :loading="adding" :disabled="!draft.paid_on || !draft.amount || !draft.account" :title="draft.account ? '' : t('accounting.dialog.accountPickNeeded')" @click="add">
          {{ t('accounting.dialog.addPayment') }}
        </el-button>
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
// 一张订单的分批付款。改日期、金额、备注、汇入名称、凭证号、入账账户离开输入框即保存。
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { paymentCreateApi, paymentDeleteApi, paymentUpdateApi, paymentsApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import { errorText, formatMoney } from './money'

const props = defineProps({ row: { type: Object, default: null } })
const emit = defineEmits(['close', 'changed'])
const { t } = useI18n()
const payments = ref([])
const loading = ref(false)
const adding = ref(false)
const ACCOUNTS = ['public', 'private']
const blankDraft = () => ({ paid_on: '', amount: '', note: '', remitter: '', voucher_no: '', account: '' })
const draft = reactive(blankDraft())

const clean = (text) => String(text).replace(/[,¥￥\s]/g, '')

async function load() {
  const orderId = props.row?.order_id
  if (!orderId) return
  try {
    const items = (await paymentsApi(orderId)).data.items
    if (orderId === props.row?.order_id) payments.value = items
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
}

watch(
  () => props.row?.order_id,
  async () => {
    Object.assign(draft, blankDraft())
    payments.value = []
    loading.value = true
    await load()
    loading.value = false
  },
  { immediate: true },
)

async function run(action) {
  try {
    await action()
    emit('changed')
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
  // 保存失败时也重读，输入框回到库里的值
  await load()
}

const update = (p, payload) => run(() => paymentUpdateApi(p.id, payload))

async function add() {
  if (adding.value) return
  adding.value = true
  await run(async () => {
    await paymentCreateApi(props.row.order_id, { ...draft, amount: clean(draft.amount) })
    Object.assign(draft, blankDraft())
  })
  adding.value = false
}

async function remove(p) {
  try {
    await ElMessageBox.confirm(t('accounting.deleteConfirm'), t('common.delete'), { type: 'warning' })
  } catch {
    return
  }
  await run(() => paymentDeleteApi(p.id))
}
</script>

<style scoped>
.sum { display: flex; flex-wrap: wrap; gap: 8px 24px; margin: 0 0 14px; font-size: 13px; }
.rec { padding-bottom: 8px; border-bottom: 1px solid var(--erp-border); margin-bottom: 10px; }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
.line.add { padding: 10px; border: 1px dashed var(--erp-border); border-radius: 8px; margin-bottom: 0; }
.line :deep(.f-date) { width: 150px; }
.f-amt { width: 130px; }
.f-note { flex: 1 1 160px; width: auto; }
.f-remit { flex: 1 1 160px; width: auto; }
.f-voucher { width: 150px; }
.f-account { width: 130px; }
</style>
