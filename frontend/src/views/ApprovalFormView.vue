<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">
        {{ t(`approval.types.${formType}`) }}<small class="page-sub">{{ t('approval.formSubtitle') }}</small>
      </h2>
      <el-button @click="router.push({ name: 'approvals' })">{{ t('approval.back') }}</el-button>
    </div>
    <LeaveBalanceCard v-if="formType === 'leave'" :balance="balance" />
    <div class="panel">
      <div class="card-head">
        <h3>{{ t('approval.contentTitle') }}</h3>
        <el-tag v-if="isDateForm" type="primary" effect="light">
          {{ t('approval.estimatedDays', { days: estimatedDays }) }}
        </el-tag>
      </div>
      <el-form
        ref="formRef"
        class="responsive-form form-grid"
        label-position="top"
        :model="form"
        :rules="rules"
        scroll-to-error
        @submit.prevent="submit"
      >
        <LeaveForm v-if="formType === 'leave'" v-model="form" />
        <SickLeaveForm v-else-if="formType === 'sick_leave'" v-model="form" />
        <IncidentForm v-else-if="formType === 'incident'" v-model="form" />
        <ExpenseForm v-else-if="formType === 'expense'" v-model="form" />
        <SupplyPurchaseForm v-else-if="formType === 'supply_purchase'" v-model="form" />
        <ProposalForm v-else v-model="form" />
        <el-form-item class="is-full" :label="t('approval.attachments')" :required="formType === 'expense'">
          <ApprovalAttachments v-model="newFiles" :existing="keptAttachments" @remove-existing="markRemove" />
        </el-form-item>
        <p v-if="fieldError" class="field-error">{{ fieldError }}</p>
        <el-form-item class="is-full">
          <el-button type="primary" :loading="saving" @click="submit">{{ t('approval.submit') }}</el-button>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import LeaveForm from '@/components/approvals/LeaveForm.vue'
import SickLeaveForm from '@/components/approvals/SickLeaveForm.vue'
import IncidentForm from '@/components/approvals/IncidentForm.vue'
import ExpenseForm from '@/components/approvals/ExpenseForm.vue'
import SupplyPurchaseForm from '@/components/approvals/SupplyPurchaseForm.vue'
import ProposalForm from '@/components/approvals/ProposalForm.vue'
import ApprovalAttachments from '@/components/approvals/ApprovalAttachments.vue'
import LeaveBalanceCard from '@/components/approvals/LeaveBalanceCard.vue'
import {
  approvalAttachmentDeleteApi,
  approvalAttachmentUploadApi,
  approvalCreateApi,
  approvalDetailApi,
  approvalUpdateApi,
  leaveBalanceApi,
} from '@/api'
import { countLeaveDays } from '@/utils/workdays'
import { refreshApprovalTodo } from '@/composables/useApprovalTodo'

const route = useRoute()
const router = useRouter()
const { t } = useI18n()
const formType = computed(() => String(route.params.type || 'leave'))
const editingId = computed(() => (route.query.request ? String(route.query.request) : ''))
const isDateForm = computed(() => formType.value === 'leave' || formType.value === 'sick_leave')
const formRef = ref(null)
const saving = ref(false)
const fieldError = ref('')
const balance = ref(null)
const newFiles = ref([])
const existingAttachments = ref([])
const removedIds = ref([])
const keptAttachments = computed(() =>
  existingAttachments.value.filter((item) => !removedIds.value.includes(item.id)),
)

function blankLine() {
  return { name: '', quantity: 1, unit_price: 0, remark: '' }
}

function buildForm() {
  const content = {
    leave: { leave_category: 'annual', reason: '', handover: '', emergency_phone: '' },
    sick_leave: { symptom: '', hospital: '' },
    incident: { when: '', where: '', who: '', what: '', why: '', how: '', loss_amount: null },
    expense: {
      expense_date: '',
      category: 'traffic',
      items: [blankLine()],
      pay_method: 'cash',
      payee: '',
      reason: '',
    },
    proposal: {
      category: 'project',
      background: '',
      purpose: '',
      plan: '',
      items: [blankLine()],
      expected_effect: '',
      risk: '',
      execute_date: '',
    },
    supply_purchase: {
      need_by_date: '',
      category: 'office',
      reason: '',
      items: [blankLine()],
    },
  }
  return {
    title: '',
    start_date: '',
    end_date: '',
    start_half: 'am',
    end_half: 'pm',
    content: content[formType.value] || {},
  }
}

const form = reactive(buildForm())

function requiredRule() {
  return {
    required: true,
    trigger: 'blur',
    validator: (_rule, value, callback) => {
      if (value == null || !String(value).trim()) callback(new Error(t('order.fillRequired')))
      else callback()
    },
  }
}

const rules = computed(() => {
  const fill = requiredRule()
  const change = { ...fill, trigger: 'change' }
  if (formType.value === 'leave') {
    return {
      'content.leave_category': [change],
      start_date: [change],
      end_date: [change],
      'content.reason': [fill],
      'content.handover': [fill],
      'content.emergency_phone': [fill],
    }
  }
  if (formType.value === 'sick_leave') {
    return { start_date: [change], end_date: [change], 'content.symptom': [fill] }
  }
  if (formType.value === 'incident') {
    return {
      title: [fill],
      'content.when': [change],
      'content.where': [fill],
      'content.who': [fill],
      'content.what': [fill],
      'content.why': [fill],
      'content.how': [fill],
    }
  }
  const itemsRule = [
    {
      trigger: 'change',
      validator: (_rule, value, callback) => {
        const rows = value || []
        if (!rows.length || rows.some((row) => !String(row.name || '').trim())) {
          callback(new Error(t('approval.itemsRequired')))
          return
        }
        callback()
      },
    },
  ]
  if (formType.value === 'expense') {
    return {
      'content.expense_date': [change],
      'content.category': [change],
      'content.pay_method': [change],
      'content.payee': [fill],
      'content.reason': [fill],
      'content.items': itemsRule,
    }
  }
  if (formType.value === 'supply_purchase') {
    return {
      'content.need_by_date': [change],
      'content.category': [change],
      'content.reason': [fill],
      'content.items': itemsRule,
    }
  }
  return {
    title: [fill],
    'content.category': [change],
    'content.background': [fill],
    'content.purpose': [fill],
    'content.plan': [fill],
    'content.expected_effect': [fill],
    'content.items': itemsRule,
  }
})

const estimatedDays = computed(() =>
  countLeaveDays(form.start_date, form.end_date, form.start_half, form.end_half),
)

function markRemove(id) {
  removedIds.value = [...removedIds.value, id]
}

function payload() {
  const content = { ...form.content }
  if (Array.isArray(content.items)) {
    content.items = content.items.map((row) => ({
      name: String(row.name || '').trim(),
      quantity: row.quantity,
      unit_price: row.unit_price,
      remark: row.remark || '',
    }))
  }
  return {
    form_type: formType.value,
    title: form.title,
    start_date: form.start_date || null,
    end_date: form.end_date || null,
    start_half: form.start_half,
    end_half: form.end_half,
    content,
  }
}

async function submit() {
  fieldError.value = ''
  try {
    await formRef.value?.validate()
  } catch {
    return
  }
  const receiptCount = keptAttachments.value.length + newFiles.value.length
  if (formType.value === 'expense' && receiptCount < 1) {
    fieldError.value = t('approval.receiptRequired')
    return
  }
  saving.value = true
  try {
    let id = editingId.value
    if (id) {
      if (newFiles.value.length) {
        const formData = new FormData()
        newFiles.value.forEach((file) => formData.append('files', file))
        await approvalAttachmentUploadApi(id, formData)
      }
      await approvalUpdateApi(id, payload())
      for (const attachmentId of removedIds.value) {
        await approvalAttachmentDeleteApi(id, attachmentId)
      }
    } else if (newFiles.value.length) {
      const formData = new FormData()
      formData.append('data', JSON.stringify(payload()))
      newFiles.value.forEach((file) => formData.append('files', file))
      const res = await approvalCreateApi(formData)
      id = res.data.id
    } else {
      const res = await approvalCreateApi(payload())
      id = res.data.id
    }
    ElMessage.success(t('approval.submitted'))
    refreshApprovalTodo()
    router.push({ name: 'approval-detail', params: { id } })
  } catch (e) {
    const hasFieldError = Boolean(
      e?.errors?.leave_days || e?.errors?.start_date || e?.errors?.end_date || e?.errors?.end_half || e?.errors?.files,
    )
    fieldError.value = hasFieldError ? (e?.message || '') : ''
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    saving.value = false
  }
}

async function loadExisting() {
  if (!editingId.value) return
  const res = await approvalDetailApi(editingId.value)
  const row = res.data
  form.title = row.title || ''
  form.start_date = row.start_date || ''
  form.end_date = row.end_date || ''
  form.start_half = row.start_half || 'am'
  form.end_half = row.end_half || 'pm'
  form.content = { ...form.content, ...(row.content || {}) }
  if (Array.isArray(form.content.items)) {
    form.content.items = form.content.items.map((item) => ({
      ...item,
      quantity: Number(item.quantity),
      unit_price: Number(item.unit_price),
    }))
  }
  if (form.content.loss_amount != null && form.content.loss_amount !== '') {
    form.content.loss_amount = Number(form.content.loss_amount)
  }
  existingAttachments.value = row.attachments || []
}

onMounted(async () => {
  if (formType.value === 'leave') {
    try {
      const res = await leaveBalanceApi()
      balance.value = res.data
    } catch {
      balance.value = null
    }
  }
  try {
    await loadExisting()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 16px;
  max-width: 760px;
}
.form-grid :deep(.el-form-item.is-full),
.form-grid :deep(.el-form-item:has(textarea)),
.form-grid :deep(.el-form-item:has(.el-table)),
.form-grid :deep(.el-form-item:has(.el-input__count)),
.form-grid :deep(.el-form-item:first-child:has(.el-select)) {
  grid-column: 1 / -1;
}
.field-error {
  grid-column: 1 / -1;
  color: var(--el-color-danger);
  margin: 0 0 12px;
}
@media (max-width: 640px) {
  .form-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
