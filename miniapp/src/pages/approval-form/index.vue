<template>
  <view class="page">
    <view v-if="formType === 'leave' && balance" class="card">
      <text class="balance-title">{{ t('approval.balanceYear', { year: balance.year }) }}</text>
      <text v-if="!balance.hire_date" class="hint">{{ t('approval.missingHireDate') }}</text>
      <view class="balance-row">
        <text>{{ t('approval.balanceTotal') }} {{ balance.total }}</text>
        <text>{{ t('approval.balanceUsed') }} {{ balance.used }}</text>
        <text>{{ t('approval.balanceRemaining') }} {{ balance.remaining }}</text>
      </view>
    </view>

    <view v-if="needsTitle" class="field">
      <text class="label">{{ t('approval.docTitle') }}</text>
      <input v-model="form.title" class="input" maxlength="200" />
    </view>

    <template v-if="formType === 'leave'">
      <view class="field">
        <text class="label">{{ t('approval.leaveCategory') }}</text>
        <picker :range="leaveCategoryLabels" :value="leaveCategoryIndex" @change="onLeaveCategory">
          <view class="picker">{{ t(`approval.leaveCategories.${form.content.leave_category}`) }}</view>
        </picker>
      </view>
    </template>

    <template v-if="isDateForm">
      <view class="field">
        <text class="label">{{ t('approval.startDate') }}</text>
        <picker mode="date" :value="form.start_date" @change="onStartDate">
          <view class="picker">{{ form.start_date || t('approval.startDate') }}</view>
        </picker>
      </view>
      <view class="field">
        <text class="label">{{ t('approval.startHalf') }}</text>
        <view class="halves">
          <text :class="{ on: form.start_half === 'am' }" @click="form.start_half = 'am'">{{ t('approval.am') }}</text>
          <text :class="{ on: form.start_half === 'pm' }" @click="form.start_half = 'pm'">{{ t('approval.pm') }}</text>
        </view>
      </view>
      <view class="field">
        <text class="label">{{ t('approval.endDate') }}</text>
        <picker mode="date" :value="form.end_date" @change="onEndDate">
          <view class="picker">{{ form.end_date || t('approval.endDate') }}</view>
        </picker>
      </view>
      <view class="field">
        <text class="label">{{ t('approval.endHalf') }}</text>
        <view class="halves">
          <text :class="{ on: form.end_half === 'am' }" @click="form.end_half = 'am'">{{ t('approval.am') }}</text>
          <text :class="{ on: form.end_half === 'pm' }" @click="form.end_half = 'pm'">{{ t('approval.pm') }}</text>
        </view>
      </view>
      <text v-if="form.start_date && form.end_date" class="hint">
        {{ t('approval.estimatedDays', { days: estimatedDays }) }}
      </text>
    </template>

    <template v-if="formType === 'leave'">
      <view class="field">
        <text class="label">{{ t('approval.reason') }}</text>
        <textarea v-model="form.content.reason" class="area" maxlength="2000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.handover') }}</text>
        <input v-model="form.content.handover" class="input" maxlength="100" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.emergencyPhone') }}</text>
        <input v-model="form.content.emergency_phone" class="input" maxlength="30" />
      </view>
    </template>

    <template v-if="formType === 'sick_leave'">
      <view class="field">
        <text class="label">{{ t('approval.symptom') }}</text>
        <textarea v-model="form.content.symptom" class="area" maxlength="2000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.hospital') }}</text>
        <input v-model="form.content.hospital" class="input" maxlength="200" />
      </view>
    </template>

    <template v-if="formType === 'incident'">
      <view class="field">
        <text class="label">{{ t('approval.when') }}</text>
        <view class="halves">
          <picker mode="date" :value="whenDate" @change="onWhenDate">
            <view class="picker">{{ whenDate || '-' }}</view>
          </picker>
          <picker mode="time" :value="whenTime" @change="onWhenTime">
            <view class="picker">{{ whenTime || '-' }}</view>
          </picker>
        </view>
      </view>
      <view class="field">
        <text class="label">{{ t('approval.where') }}</text>
        <input v-model="form.content.where" class="input" maxlength="200" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.who') }}</text>
        <input v-model="form.content.who" class="input" maxlength="200" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.what') }}</text>
        <textarea v-model="form.content.what" class="area" maxlength="4000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.why') }}</text>
        <textarea v-model="form.content.why" class="area" maxlength="4000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.how') }}</text>
        <textarea v-model="form.content.how" class="area" maxlength="4000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.lossAmount') }}</text>
        <input v-model="form.content.loss_amount" class="input" type="digit" />
      </view>
    </template>

    <template v-if="formType === 'expense'">
      <view class="field">
        <text class="label">{{ t('approval.expenseDate') }}</text>
        <picker mode="date" :value="form.content.expense_date" @change="onExpenseDate">
          <view class="picker">{{ form.content.expense_date || t('approval.expenseDate') }}</view>
        </picker>
      </view>
      <view class="field">
        <text class="label">{{ t('approval.expenseCategory') }}</text>
        <picker :range="expenseCategoryLabels" :value="expenseCategoryIndex" @change="onExpenseCategory">
          <view class="picker">{{ t(`approval.expenseCategories.${form.content.category}`) }}</view>
        </picker>
      </view>
    </template>

    <template v-if="formType === 'proposal'">
      <view class="field">
        <text class="label">{{ t('approval.proposalCategory') }}</text>
        <picker :range="proposalCategoryLabels" :value="proposalCategoryIndex" @change="onProposalCategory">
          <view class="picker">{{ t(`approval.proposalCategories.${form.content.category}`) }}</view>
        </picker>
      </view>
      <view class="field">
        <text class="label">{{ t('approval.background') }}</text>
        <textarea v-model="form.content.background" class="area" maxlength="4000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.purpose') }}</text>
        <textarea v-model="form.content.purpose" class="area" maxlength="4000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.plan') }}</text>
        <textarea v-model="form.content.plan" class="area" maxlength="4000" />
      </view>
    </template>

    <view v-if="hasLines" class="field">
      <text class="label">{{ t('approval.lines') }}</text>
      <view v-for="(row, index) in form.content.items" :key="index" class="line">
        <input v-model="row.name" class="input" :placeholder="t('approval.lineName')" maxlength="200" />
        <view class="line-nums">
          <input v-model="row.quantity" class="input" type="digit" :placeholder="t('approval.quantity')" />
          <input v-model="row.unit_price" class="input" type="digit" :placeholder="t('approval.unitPrice')" />
        </view>
        <text class="hint">{{ t('approval.lineAmount') }} {{ lineAmount(row) }}</text>
        <input v-model="row.remark" class="input" :placeholder="t('approval.remark')" maxlength="200" />
        <text v-if="form.content.items.length > 1" class="link" @click="removeLine(index)">
          {{ t('approval.removeLine') }}
        </text>
      </view>
      <text class="link" @click="addLine">{{ t('approval.addLine') }}</text>
      <text class="hint">{{ t('approval.total') }} {{ linesTotal }}</text>
    </view>

    <template v-if="formType === 'expense'">
      <view class="field">
        <text class="label">{{ t('approval.payMethod') }}</text>
        <picker :range="payMethodLabels" :value="payMethodIndex" @change="onPayMethod">
          <view class="picker">{{ t(`approval.payMethods.${form.content.pay_method}`) }}</view>
        </picker>
      </view>
      <view class="field">
        <text class="label">{{ t('approval.payee') }}</text>
        <input v-model="form.content.payee" class="input" maxlength="200" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.reason') }}</text>
        <textarea v-model="form.content.reason" class="area" maxlength="2000" />
      </view>
    </template>

    <template v-if="formType === 'proposal'">
      <view class="field">
        <text class="label">{{ t('approval.expectedEffect') }}</text>
        <textarea v-model="form.content.expected_effect" class="area" maxlength="4000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.risk') }}</text>
        <textarea v-model="form.content.risk" class="area" maxlength="4000" />
      </view>
      <view class="field">
        <text class="label">{{ t('approval.executeDate') }}</text>
        <picker mode="date" :value="form.content.execute_date" @change="onExecuteDate">
          <view class="picker">{{ form.content.execute_date || t('approval.executeDate') }}</view>
        </picker>
      </view>
    </template>

    <view class="field">
      <text class="label">{{ t('approval.attachments') }}</text>
      <text class="hint">{{ t('approval.uploadHint') }}</text>
      <view v-for="file in keptAttachments" :key="file.id" class="file-row">
        <text class="file-name">{{ file.original_name }}</text>
        <text class="link" @click="toggleRemove(file.id)">{{ t('common.delete') }}</text>
      </view>
      <view v-for="(file, index) in newFiles" :key="file.path" class="file-row">
        <text class="file-name">{{ file.name }}</text>
        <text class="link" @click="removeNew(index)">{{ t('common.delete') }}</text>
      </view>
      <text class="link" @click="pickFile">{{ t('approval.upload') }}</text>
    </view>

    <button class="submit" :loading="saving" :disabled="saving" @click="submit">
      {{ editingId ? t('approval.editResubmit') : t('approval.submit') }}
    </button>
  </view>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  approvalAttachmentDeleteApi,
  approvalAttachmentUploadApi,
  approvalCreateApi,
  approvalCreateWithFileApi,
  approvalDetailApi,
  approvalUpdateApi,
  holidayListApi,
  leaveBalanceApi,
} from '../../api/index.js'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { approvalErrorText } from '../../utils/approvalError.js'
import { extOf } from '../../utils/fileKind.js'
import { isCustomer } from '../../utils/permissions.js'
import { countLeaveDays } from '../../utils/workdays.js'

const FORM_TYPES = ['leave', 'sick_leave', 'incident', 'expense', 'proposal']
const LEAVE_CATEGORIES = ['annual', 'personal', 'marriage_funeral', 'other']
const EXPENSE_CATEGORIES = ['traffic', 'meal', 'office', 'express', 'entertainment', 'other']
const PAY_METHODS = ['cash', 'transfer', 'other']
const PROPOSAL_CATEGORIES = ['project', 'equipment', 'expense', 'other']
const ALLOWED = new Set(['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'pdf', 'heic', 'heif'])
const MAX_BYTES = 10 * 1024 * 1024
const MAX_FILES = 9

const { t, te } = useI18n()
const formType = ref('')
const editingId = ref('')
const saving = ref(false)
const balance = ref(null)
const holidays = ref({})
const existingAttachments = ref([])
const removedIds = ref([])
const newFiles = ref([])
const whenDate = ref('')
const whenTime = ref('')

const form = reactive({
  title: '',
  start_date: '',
  end_date: '',
  start_half: 'am',
  end_half: 'pm',
  content: {},
})

const isDateForm = computed(() => formType.value === 'leave' || formType.value === 'sick_leave')
const needsTitle = computed(() => formType.value === 'incident' || formType.value === 'proposal')
const hasLines = computed(() => formType.value === 'expense' || formType.value === 'proposal')
const leaveCategoryLabels = computed(() => LEAVE_CATEGORIES.map((key) => t(`approval.leaveCategories.${key}`)))
const expenseCategoryLabels = computed(() => EXPENSE_CATEGORIES.map((key) => t(`approval.expenseCategories.${key}`)))
const payMethodLabels = computed(() => PAY_METHODS.map((key) => t(`approval.payMethods.${key}`)))
const proposalCategoryLabels = computed(() => PROPOSAL_CATEGORIES.map((key) => t(`approval.proposalCategories.${key}`)))
const leaveCategoryIndex = computed(() => Math.max(0, LEAVE_CATEGORIES.indexOf(form.content.leave_category)))
const expenseCategoryIndex = computed(() => Math.max(0, EXPENSE_CATEGORIES.indexOf(form.content.category)))
const payMethodIndex = computed(() => Math.max(0, PAY_METHODS.indexOf(form.content.pay_method)))
const proposalCategoryIndex = computed(() => Math.max(0, PROPOSAL_CATEGORIES.indexOf(form.content.category)))
const keptAttachments = computed(() =>
  existingAttachments.value.filter((file) => !removedIds.value.includes(file.id)),
)
const estimatedDays = computed(() =>
  countLeaveDays(form.start_date, form.end_date, form.start_half, form.end_half, holidays.value),
)
const linesTotal = computed(() => {
  const items = form.content.items || []
  const total = items.reduce((sum, row) => sum + lineNumber(row), 0)
  return total.toFixed(2)
})

function blankLine() {
  return { name: '', quantity: '1', unit_price: '', remark: '' }
}

function emptyContent(type) {
  if (type === 'leave') {
    return { leave_category: 'annual', reason: '', handover: '', emergency_phone: '' }
  }
  if (type === 'sick_leave') return { symptom: '', hospital: '' }
  if (type === 'incident') {
    return { when: '', where: '', who: '', what: '', why: '', how: '', loss_amount: '' }
  }
  if (type === 'expense') {
    return {
      expense_date: '',
      category: 'traffic',
      items: [blankLine()],
      pay_method: 'cash',
      payee: '',
      reason: '',
    }
  }
  return {
    category: 'project',
    background: '',
    purpose: '',
    plan: '',
    items: [blankLine()],
    expected_effect: '',
    risk: '',
    execute_date: '',
  }
}

function deny() {
  uni.showToast({ title: t('common.noPermission'), icon: 'none' })
  setTimeout(() => uni.navigateBack({ fail: () => uni.switchTab({ url: '/pages/profile/index' }) }), 400)
}

function toast(title) {
  uni.showToast({ title, icon: 'none' })
}

function filled(value) {
  return String(value || '').trim().length > 0
}

function lineNumber(row) {
  const quantity = Number(row.quantity)
  const price = Number(row.unit_price)
  if (!Number.isFinite(quantity) || !Number.isFinite(price)) return 0
  return quantity * price
}

function lineAmount(row) {
  return lineNumber(row).toFixed(2)
}

function fileNameOf(path) {
  const parts = String(path || '').split(/[/\\]/)
  return parts[parts.length - 1] || 'file'
}

function fileSize(path, fallback) {
  if (fallback) return Promise.resolve(fallback)
  return new Promise((resolve) => {
    uni.getFileInfo({
      filePath: path,
      success: (res) => resolve(res.size || 0),
      fail: () => resolve(0),
    })
  })
}

function syncWhen() {
  if (whenDate.value && whenTime.value) {
    form.content.when = `${whenDate.value} ${whenTime.value}`
  } else {
    form.content.when = ''
  }
}

function onLeaveCategory(event) {
  form.content.leave_category = LEAVE_CATEGORIES[Number(event.detail.value)] || 'annual'
}
function onExpenseCategory(event) {
  form.content.category = EXPENSE_CATEGORIES[Number(event.detail.value)] || 'traffic'
}
function onPayMethod(event) {
  form.content.pay_method = PAY_METHODS[Number(event.detail.value)] || 'cash'
}
function onProposalCategory(event) {
  form.content.category = PROPOSAL_CATEGORIES[Number(event.detail.value)] || 'project'
}
function onStartDate(event) {
  form.start_date = event.detail.value
}
function onEndDate(event) {
  form.end_date = event.detail.value
}
function onExpenseDate(event) {
  form.content.expense_date = event.detail.value
}
function onExecuteDate(event) {
  form.content.execute_date = event.detail.value
}
function onWhenDate(event) {
  whenDate.value = event.detail.value
  syncWhen()
}
function onWhenTime(event) {
  whenTime.value = event.detail.value
  syncWhen()
}

function addLine() {
  if (!Array.isArray(form.content.items)) form.content.items = []
  if (form.content.items.length >= 50) return
  form.content.items.push(blankLine())
}

function removeLine(index) {
  form.content.items.splice(index, 1)
}

function receiptCount() {
  return keptAttachments.value.length + newFiles.value.length
}

function toggleRemove(id) {
  if (removedIds.value.includes(id)) {
    removedIds.value = removedIds.value.filter((item) => item !== id)
    return
  }
  if (formType.value === 'expense' && receiptCount() <= 1) {
    toast(t('approval.receiptRequired'))
    return
  }
  removedIds.value = [...removedIds.value, id]
}

function removeNew(index) {
  newFiles.value.splice(index, 1)
}

async function acceptFiles(files) {
  const room = MAX_FILES - receiptCount()
  if (room <= 0) {
    toast(t('errors.APPROVAL_ATTACHMENT_LIMIT'))
    return
  }
  for (const file of files.slice(0, room)) {
    const name = file.name || fileNameOf(file.path)
    const ext = extOf(name) || extOf(file.path) || 'jpg'
    if (!ALLOWED.has(ext)) {
      toast(t('approval.fileType'))
      continue
    }
    const size = await fileSize(file.path, file.size)
    if (size > MAX_BYTES) {
      toast(t('approval.fileTooLarge'))
      continue
    }
    newFiles.value.push({ path: file.path, name: extOf(name) ? name : `${name}.${ext}`, size })
  }
}

function pickFile() {
  const room = MAX_FILES - receiptCount()
  if (room <= 0) {
    toast(t('errors.APPROVAL_ATTACHMENT_LIMIT'))
    return
  }
  uni.showActionSheet({
    itemList: [t('approval.pickImage'), t('approval.pickPdf')],
    success(res) {
      if (res.tapIndex === 0) {
        uni.chooseImage({
          count: room,
          sizeType: ['original', 'compressed'],
          sourceType: ['album', 'camera'],
          success(result) {
            const files = (result.tempFiles || []).map((item, index) => ({
              path: item.path || (result.tempFilePaths || [])[index],
              size: item.size,
              name: item.name,
            }))
            acceptFiles(files.filter((item) => item.path))
          },
        })
        return
      }
      uni.chooseMessageFile({
        count: room,
        type: 'file',
        extension: ['pdf'],
        success(result) {
          const files = (result.tempFiles || []).map((item) => ({
            path: item.path,
            size: item.size,
            name: item.name,
          }))
          acceptFiles(files.filter((item) => item.path))
        },
      })
    },
  })
}

function validLines(items) {
  if (!items?.length) return false
  return items.every((row) => {
    const quantity = Number(row.quantity)
    const price = Number(row.unit_price)
    return filled(row.name) && quantity >= 0.01 && Number.isFinite(price) && price >= 0
  })
}

function validate() {
  if (formType.value === 'leave') {
    return (
      filled(form.start_date) &&
      filled(form.end_date) &&
      filled(form.content.reason) &&
      filled(form.content.handover) &&
      filled(form.content.emergency_phone)
    )
  }
  if (formType.value === 'sick_leave') {
    return filled(form.start_date) && filled(form.end_date) && filled(form.content.symptom)
  }
  if (formType.value === 'incident') {
    return (
      filled(form.title) &&
      filled(form.content.when) &&
      filled(form.content.where) &&
      filled(form.content.who) &&
      filled(form.content.what) &&
      filled(form.content.why) &&
      filled(form.content.how)
    )
  }
  if (formType.value === 'expense') {
    return (
      filled(form.content.expense_date) &&
      validLines(form.content.items) &&
      filled(form.content.payee) &&
      filled(form.content.reason)
    )
  }
  if (formType.value === 'proposal') {
    return (
      filled(form.title) &&
      filled(form.content.background) &&
      filled(form.content.purpose) &&
      filled(form.content.plan) &&
      filled(form.content.expected_effect) &&
      validLines(form.content.items)
    )
  }
  return false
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
  if (formType.value === 'incident') {
    content.loss_amount = filled(content.loss_amount) ? content.loss_amount : null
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

async function loadHolidays() {
  if (!isDateForm.value || !form.start_date || !form.end_date) {
    holidays.value = {}
    return
  }
  try {
    const res = await holidayListApi({ from_date: form.start_date, to_date: form.end_date })
    const map = {}
    for (const row of res.data || []) map[row.date] = row.day_type
    holidays.value = map
  } catch {
    holidays.value = {}
  }
}

async function loadBalance() {
  if (formType.value !== 'leave') return
  try {
    const res = await leaveBalanceApi()
    balance.value = res.data || null
  } catch {
    balance.value = null
  }
}

async function loadExisting() {
  if (!editingId.value) return true
  const res = await approvalDetailApi(editingId.value)
  const row = res.data || {}
  formType.value = row.form_type || formType.value
  form.title = row.title || ''
  form.start_date = row.start_date || ''
  form.end_date = row.end_date || ''
  form.start_half = row.start_half || 'am'
  form.end_half = row.end_half || 'pm'
  form.content = { ...emptyContent(formType.value), ...(row.content || {}) }
  if (Array.isArray(form.content.items)) {
    form.content.items = form.content.items.map((item) => ({
      name: item.name || '',
      quantity: item.quantity,
      unit_price: item.unit_price,
      remark: item.remark || '',
    }))
  }
  if (formType.value === 'incident' && form.content.when) {
    const [date, time] = String(form.content.when).split(' ')
    whenDate.value = date || ''
    whenTime.value = (time || '').slice(0, 5)
  }
  const me = getUser()
  if (String(row.applicant?.id) !== String(me?.id) || (row.status !== 'pending' && row.status !== 'rejected')) {
    return false
  }
  existingAttachments.value = row.attachments || []
  removedIds.value = []
  newFiles.value = []
  return true
}

async function submit() {
  if (saving.value) return
  if (formType.value === 'expense' && !validLines(form.content.items)) {
    toast(t('approval.itemsRequired'))
    return
  }
  if (formType.value === 'proposal' && !validLines(form.content.items)) {
    toast(t('approval.itemsRequired'))
    return
  }
  if (!validate()) {
    toast(t('approval.fillRequired'))
    return
  }
  if (formType.value === 'expense' && receiptCount() < 1) {
    toast(t('approval.receiptRequired'))
    return
  }
  saving.value = true
  let id = editingId.value
  try {
    if (id) {
      for (const file of newFiles.value) {
        await approvalAttachmentUploadApi(id, file.path)
      }
      for (const attachmentId of removedIds.value) {
        await approvalAttachmentDeleteApi(id, attachmentId)
      }
      await approvalUpdateApi(id, payload())
    } else if (newFiles.value.length) {
      const res = await approvalCreateWithFileApi(payload(), newFiles.value[0].path)
      id = res.data?.id
      editingId.value = id
      for (const file of newFiles.value.slice(1)) {
        await approvalAttachmentUploadApi(id, file.path)
      }
    } else {
      const res = await approvalCreateApi(payload())
      id = res.data?.id
    }
    toast(t('approval.submitted'))
    setTimeout(() => {
      uni.redirectTo({ url: `/pages/approval-detail/index?id=${id}` })
    }, 400)
  } catch (err) {
    if (id) editingId.value = id
    toast(approvalErrorText(err, t, te))
  } finally {
    saving.value = false
  }
}

watch(
  () => [form.start_date, form.end_date],
  () => {
    loadHolidays()
  },
)

onLoad(async (options) => {
  const type = options?.type || ''
  if (!FORM_TYPES.includes(type) && !options?.id) {
    deny()
    return
  }
  formType.value = FORM_TYPES.includes(type) ? type : 'leave'
  editingId.value = options?.id || ''
  form.content = emptyContent(formType.value)
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (isCustomer(getUser())) {
    deny()
    return
  }
  try {
    const allowed = await loadExisting()
    if (!allowed) {
      deny()
      return
    }
    await loadBalance()
  } catch (err) {
    if (err?.code === 'AUTH_FORBIDDEN') {
      deny()
      return
    }
    toast(approvalErrorText(err, t, te))
  }
})

onShow(() => {
  setNavTitle('nav.approvalForm')
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx 28rpx calc(40rpx + env(safe-area-inset-bottom));
  background: #f4f6f8;
  box-sizing: border-box;
}
.card,
.field {
  background: #fff;
  border-radius: 14rpx;
  padding: 20rpx 24rpx;
  margin-bottom: 16rpx;
}
.balance-title,
.label {
  display: block;
  font-size: 26rpx;
  color: #5a6f7a;
}
.balance-row,
.halves,
.line-nums,
.file-row {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.balance-row {
  margin-top: 12rpx;
  justify-content: space-between;
  font-size: 24rpx;
  color: #1a3a4a;
}
.hint {
  display: block;
  margin-top: 8rpx;
  font-size: 22rpx;
  color: #889;
}
.input,
.picker,
.area {
  margin-top: 12rpx;
  background: #f4f6f8;
  border-radius: 12rpx;
  padding: 16rpx 20rpx;
  font-size: 28rpx;
  color: #222;
}
.area {
  width: 100%;
  min-height: 160rpx;
  box-sizing: border-box;
}
.halves .picker,
.line-nums .input {
  flex: 1;
}
.halves > text {
  margin-top: 12rpx;
  padding: 12rpx 28rpx;
  border-radius: 999rpx;
  background: #f4f6f8;
  color: #5a6f7a;
  font-size: 26rpx;
}
.halves > text.on {
  background: #1a3a4a;
  color: #fff;
}
.line {
  margin-top: 16rpx;
  padding-top: 12rpx;
  border-top: 1px solid #eef2f5;
}
.link {
  display: inline-block;
  margin-top: 12rpx;
  color: #1a6f8a;
  font-size: 26rpx;
}
.file-row {
  justify-content: space-between;
  margin-top: 12rpx;
}
.file-name {
  flex: 1;
  font-size: 26rpx;
  color: #222;
  word-break: break-all;
}
.submit {
  margin-top: 12rpx;
  background: #1a3a4a !important;
  color: #fff !important;
  border-radius: 14rpx !important;
  font-size: 30rpx !important;
}
</style>
