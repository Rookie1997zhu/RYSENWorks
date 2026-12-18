<template>
  <div class="payouts" v-loading="loading">
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>{{ t('accounting.payout.paidOn') }}</th>
            <th class="num">{{ t('accounting.payout.amount') }}</th>
            <th>{{ t('accounting.payout.account') }}</th>
            <th>{{ t('accounting.payout.note') }}</th>
            <th>{{ t('accounting.payout.voucher') }}</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!loading && !items.length">
            <td colspan="6" class="muted">{{ t('accounting.payout.empty') }}</td>
          </tr>
          <tr v-for="(row, i) in items" :key="row.id">
            <td>
              <el-date-picker
                :model-value="row.paid_on"
                type="date"
                value-format="YYYY-MM-DD"
                :clearable="false"
                size="small"
                class="f-date manual"
                :aria-label="t('accounting.payout.paidOn')"
                @update:model-value="(v) => v && v !== row.paid_on && update(row, { paid_on: v })"
              />
            </td>
            <td class="num manual">
              <EditableCell
                money
                :value="row.amount"
                :label="`${t('accounting.payout.index', { n: i + 1 })} · ${t('accounting.payout.amount')}`"
                @save="(v) => v && update(row, { amount: v })"
              >{{ formatMoney(row.amount) }}</EditableCell>
            </td>
            <td>
              <el-select
                :model-value="row.account"
                size="small"
                class="f-account"
                @change="(v) => update(row, { account: v })"
              >
                <el-option v-for="a in ACCOUNTS" :key="a" :value="a" :label="t(`accounting.expense.accounts.${a}`)" />
              </el-select>
            </td>
            <td>
              <EditableCell
                :value="row.note"
                :label="`${t('accounting.payout.index', { n: i + 1 })} · ${t('accounting.payout.note')}`"
                @save="(v) => update(row, { note: v || '' })"
              >{{ row.note || '—' }}</EditableCell>
            </td>
            <td><AttachmentBox owner-type="payout" :owner-id="row.id" /></td>
            <td><el-button size="small" type="danger" text @click="remove(row)">{{ t('common.delete') }}</el-button></td>
          </tr>
          <tr class="add">
            <td>
              <el-date-picker v-model="draft.paid_on" type="date" value-format="YYYY-MM-DD" size="small" class="f-date" :placeholder="t('accounting.payout.paidOn')" />
            </td>
            <td class="num">
              <el-input v-model="draft.amount" size="small" inputmode="decimal" class="f-amt" :placeholder="t('accounting.payout.amount')" @input="touched = true" />
            </td>
            <td>
              <el-select v-model="draft.account" size="small" class="f-account" :placeholder="t('accounting.expense.accountPick')">
                <el-option v-for="a in ACCOUNTS" :key="a" :value="a" :label="t(`accounting.expense.accounts.${a}`)" />
              </el-select>
            </td>
            <td><el-input v-model="draft.note" size="small" maxlength="200" :placeholder="t('accounting.payout.note')" /></td>
            <td class="muted small">{{ limit ? t('accounting.payout.remaining', { amount: formatMoney(limit) }) : '' }}</td>
            <td>
              <el-button type="primary" size="small" :loading="busy" :disabled="!draft.paid_on || !draft.amount || !draft.account" @click="add">
                {{ t('accounting.payout.add') }}
              </el-button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
// 付款记录：费用和工资共用。owner 是 { expense: id } 或 { wage_year, wage_month }。
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { payoutCreateApi, payoutDeleteApi, payoutUpdateApi, payoutsApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import EditableCell from './EditableCell.vue'
import { errorText, formatMoney2 as formatMoney } from './money'

const props = defineProps({
  owner: { type: Object, required: true },
  limit: { type: String, default: '' },
})
const emit = defineEmits(['changed'])
const { t } = useI18n()
const ACCOUNTS = ['public', 'private']

const items = ref([])
const loading = ref(false)
const draft = reactive({ paid_on: '', amount: '', account: '', note: '' })

async function load() {
  loading.value = true
  try {
    items.value = (await payoutsApi(props.owner)).data.items
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
watch(() => JSON.stringify(props.owner), load, { immediate: true })
// 剩余可付变化后，新增行的金额跟着带出（用户没动过时）
const touched = ref(false)
const fillAmount = () => {
  draft.amount = props.limit && Number(props.limit) > 0 ? props.limit.replace(/\.00$/, '') : ''
}
watch(() => props.limit, () => !touched.value && fillAmount(), { immediate: true })

// 保存排队依次执行：上一笔还在保存时再改的不会丢，每次各自提示
const pending = ref(0)
const busy = computed(() => pending.value > 0)
let queue = Promise.resolve()
function run(action) {
  pending.value += 1
  queue = queue.then(async () => {
    try {
      await action()
      await load()
      emit('changed')
      ElMessage.success(t('accounting.saved'))
    } catch (e) {
      // 超限等错误带专用错误码，errorText 显示具体原因
      ElMessage.error(errorText(e, t('common.error')))
      await load()
    } finally {
      pending.value -= 1
    }
  })
  return queue
}

const add = () =>
  run(async () => {
    const note = draft.note.trim()
    await payoutCreateApi({
      ...props.owner,
      paid_on: draft.paid_on,
      amount: draft.amount,
      account: draft.account,
      ...(note ? { note } : {}),
    })
    Object.assign(draft, { paid_on: '', account: '', note: '' })
    touched.value = false
    fillAmount()
  })
const update = (row, patch) => run(() => payoutUpdateApi(row.id, patch))
async function remove(row) {
  try {
    await ElMessageBox.confirm(t('accounting.deleteConfirm'), t('common.delete'), { type: 'warning' })
  } catch {
    return
  }
  await run(() => payoutDeleteApi(row.id))
}
</script>

<style scoped>
.payouts { padding: 8px 8px 8px 24px; background: #f8fafb; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 6px 8px; border-bottom: 1px solid var(--erp-border); text-align: left; white-space: nowrap; }
thead th { color: var(--erp-muted); font-size: 12px; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.manual { color: #a4560a; }
.small { font-size: 12px; }
tr.add td { border-bottom: 0; }
.f-date { width: 140px; }
.f-amt { width: 130px; }
.f-account { width: 120px; }
</style>
