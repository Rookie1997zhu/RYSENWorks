<template>
  <el-dialog
    :model-value="visible"
    :title="entry ? t('accounting.cashEntry.editTitle') : t('accounting.cashEntry.addTitle')"
    width="min(560px, 96vw)"
    destroy-on-close
    @close="emit('close')"
  >
    <el-form label-position="top" @submit.prevent>
      <div class="grid">
        <el-form-item :label="t('accounting.cashEntry.account')">
          <el-select v-model="form.account">
            <el-option v-for="a in ACCOUNTS" :key="a" :value="a" :label="t(`accounting.flow.accounts.${a}`)" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('accounting.cashEntry.kind')">
          <el-select v-model="form.kind">
            <el-option v-for="k in kinds" :key="k" :value="k" :label="t(`accounting.flow.kinds.${k}`)" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="isTransfer" :label="t('accounting.cashEntry.toAccount')">
          <el-select v-model="form.to_account">
            <el-option v-for="a in otherAccounts" :key="a" :value="a" :label="t(`accounting.flow.accounts.${a}`)" />
          </el-select>
        </el-form-item>
        <el-form-item v-else-if="chooseDirection" :label="t('accounting.cashEntry.direction')">
          <el-select v-model="form.direction">
            <el-option v-for="d in ['in', 'out']" :key="d" :value="d" :label="t(`accounting.cashEntry.directions.${d}`)" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('accounting.cashEntry.date')">
          <el-date-picker v-model="form.entry_on" type="date" value-format="YYYY-MM-DD" :clearable="false" />
        </el-form-item>
        <el-form-item :label="t('accounting.cashEntry.amount')">
          <el-input v-model="form.amount" inputmode="decimal" />
        </el-form-item>
        <el-form-item :label="t('accounting.cashEntry.title')">
          <el-input v-model="form.title" maxlength="200" />
        </el-form-item>
        <el-form-item v-if="!isTransfer" :label="t('accounting.cashEntry.payee')">
          <el-input v-model="form.payee" maxlength="200" />
        </el-form-item>
      </div>
      <el-form-item :label="t('accounting.cashEntry.note')">
        <el-input v-model="form.note" maxlength="200" />
      </el-form-item>
      <p v-if="isTransfer" class="muted hint">{{ t('accounting.cashEntry.transferHint') }}</p>
      <el-form-item :label="t('accounting.cashEntry.attachments')">
        <AttachmentBox owner-type="entry" :owner-id="entry ? entry.entry_id : null" :hint="t('accounting.cashEntry.attachAfterSave')" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="emit('close')">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="busy" @click="save">{{ t('common.save') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
// 手动流水：新增（含账户互转）与修改。entry 为空即新增；互转行不能修改。
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { cashEntryCreateApi, cashEntryUpdateApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import { errorText } from './money'

const props = defineProps({
  visible: { type: Boolean, default: false },
  entry: { type: Object, default: null },
  account: { type: String, default: 'public' },
  defaultDate: { type: String, default: '' },
})
const emit = defineEmits(['close', 'saved'])
const { t } = useI18n()
const ACCOUNTS = ['public', 'private']
const busy = ref(false)
const form = reactive({})

const isTransfer = computed(() => form.kind === 'transfer')
const chooseDirection = computed(() => form.kind === 'tax_refund' || form.kind === 'other')
const kinds = computed(() => (props.entry ? ['loan_in', 'loan_out', 'tax_refund', 'other'] : ['loan_in', 'loan_out', 'transfer', 'tax_refund', 'other']))
const otherAccounts = computed(() => ACCOUNTS.filter((a) => a !== form.account))

watch(
  () => props.visible,
  (open) => {
    if (!open) return
    const e = props.entry
    Object.assign(form, {
      account: e ? e.account : props.account,
      kind: e ? e.kind : 'other',
      direction: e ? e.direction : 'in',
      to_account: '',
      entry_on: e ? e.date : props.defaultDate,
      amount: e ? e.amount : '',
      title: e ? e.title : '',
      payee: e ? e.payee : '',
      note: e ? e.note : '',
    })
  },
  { immediate: true },
)
watch(() => form.account, () => {
  if (form.to_account === form.account) form.to_account = ''
})

async function save() {
  if (busy.value) return
  const amount = String(form.amount).replace(/[,¥￥\s]/g, '')
  if (!form.entry_on || !amount || !form.title.trim() || (isTransfer.value && !form.to_account)) {
    ElMessage.warning(t('accounting.cashEntry.needFields'))
    return
  }
  const payload = {
    account: form.account,
    kind: form.kind,
    entry_on: form.entry_on,
    amount,
    title: form.title.trim(),
    payee: form.payee.trim(),
    note: form.note.trim(),
  }
  if (isTransfer.value) {
    payload.to_account = form.to_account
    payload.payee = ''
  } else if (chooseDirection.value) {
    payload.direction = form.direction
  }
  busy.value = true
  try {
    if (props.entry) await cashEntryUpdateApi(props.entry.entry_id, payload)
    else await cashEntryCreateApi(payload)
    ElMessage.success(t('accounting.saved'))
    emit('saved')
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0 14px; }
.grid :deep(.el-select), .grid :deep(.el-date-editor) { width: 100%; }
.hint { margin: 0 0 12px; font-size: 12px; color: var(--erp-muted); }
</style>
