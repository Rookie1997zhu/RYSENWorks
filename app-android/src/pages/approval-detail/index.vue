<template>
  <AppPage>
    <view v-if="loading" class="empty">{{ t('common.loading') }}</view>
    <template v-else-if="detail">
      <view class="card">
        <view class="row">
          <text class="doc">{{ detail.doc_no }}</text>
          <StatusChip :tone="statusTone(detail.status)" :label="t(`approval.statuses.${detail.status}`)" />
        </view>
        <text class="title">{{ displayTitle }}</text>
        <text class="meta">{{ t(`approval.types.${detail.form_type}`) }}</text>
        <text class="meta">{{ t('approval.applicant') }} {{ personName(detail.applicant) }}</text>
        <text class="meta">{{ t('approval.submittedAt') }} {{ formatTime(detail.created_at) }}</text>
      </view>

      <view v-if="balance" class="card">
        <text class="section">{{ t('approval.balanceYear', { year: balance.year }) }}</text>
        <text v-if="!balance.hire_date" class="meta">{{ t('approval.missingHireDate') }}</text>
        <view class="balance-row">
          <text>{{ t('approval.balanceTotal') }} {{ balance.total }}</text>
          <text>{{ t('approval.balanceUsed') }} {{ balance.used }}</text>
          <text>{{ t('approval.balanceRemaining') }} {{ balance.remaining }}</text>
        </view>
      </view>

      <view class="card">
        <view v-for="field in fields" :key="field.key" class="block">
          <text class="section">{{ field.label }}</text>
          <text class="body">{{ field.value }}</text>
          <text v-if="translated(field.key)" class="trans">
            {{ t('approval.translationLabel') }} {{ translated(field.key) }}
          </text>
        </view>

        <view v-if="lines.length" class="block">
          <text class="section">{{ t('approval.lines') }}</text>
          <view v-for="(row, index) in lines" :key="index" class="line">
            <text class="body">{{ row.name }}</text>
            <text v-if="translated(`content.items.${index}.name`)" class="trans">
              {{ t('approval.translationLabel') }} {{ translated(`content.items.${index}.name`) }}
            </text>
            <text class="meta">
              {{ t('approval.quantity') }} {{ row.quantity }}
              {{ t('approval.unitPrice') }} {{ row.unit_price }}
              {{ t('approval.lineAmount') }} {{ row.amount }}
            </text>
            <text v-if="row.remark" class="meta">{{ t('approval.remark') }} {{ row.remark }}</text>
            <text v-if="translated(`content.items.${index}.remark`)" class="trans">
              {{ t('approval.translationLabel') }} {{ translated(`content.items.${index}.remark`) }}
            </text>
          </view>
          <text class="body">{{ t('approval.total') }} {{ detail.amount || content.amount || '' }}</text>
        </view>
      </view>

      <view v-if="attachments.length" class="card">
        <text class="section">{{ t('approval.attachments') }}</text>
        <view v-for="file in attachments" :key="file.id" class="file" @click="openAttachment(file)">
          <text class="body">{{ file.original_name }}</text>
        </view>
      </view>

      <view v-if="showDecision" class="card">
        <text class="section">{{ t('approval.decision') }}</text>
        <text class="meta">{{ t('approval.approver') }} {{ personName(detail.decided_by) }}</text>
        <text class="meta">{{ t('approval.decidedAt') }} {{ formatTime(detail.decided_at) }}</text>
        <text v-if="detail.decision_comment" class="body">{{ detail.decision_comment }}</text>
        <text v-if="translated('decision_comment')" class="trans">
          {{ t('approval.translationLabel') }} {{ translated('decision_comment') }}
        </text>
      </view>

      <view v-if="rejecting" class="card">
        <text class="section">{{ t('approval.rejectTitle') }}</text>
        <textarea v-model="comment" class="area" maxlength="500" />
        <view class="actions">
          <AppButton variant="secondary" @click="rejecting = false">{{ t('common.cancel') }}</AppButton>
          <AppButton variant="danger" :loading="acting" @click="confirmReject">{{ t('approval.reject') }}</AppButton>
        </view>
      </view>

      <view class="actions">
        <AppButton v-if="canEdit" variant="secondary" @click="edit">{{ t('approval.editResubmit') }}</AppButton>
        <AppButton v-if="canWithdraw" variant="text" :loading="acting" @click="withdraw">
          {{ t('approval.withdraw') }}
        </AppButton>
        <AppButton v-if="canDecide" variant="primary" :loading="acting" @click="approve">
          {{ t('approval.approve') }}
        </AppButton>
        <AppButton v-if="canDecide" variant="danger" @click="rejecting = true">{{ t('approval.reject') }}</AppButton>
        <AppButton variant="text" :loading="translating" @click="toggleTranslation">
          {{ translating ? t('approval.translating') : translationVisible ? t('approval.hideTranslation') : t('approval.aiTranslate') }}
        </AppButton>
      </view>
    </template>
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  approvalDecisionApi,
  approvalDetailApi,
  approvalTranslationApi,
  approvalWithdrawalApi,
  leaveBalanceApi,
} from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import StatusChip from '../../components/app/StatusChip.vue'
import { API_BASE_URL } from '../../config.js'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { approvalErrorText } from '../../utils/approvalError.js'
import { extOf, isImageName, openDocumentFileType } from '../../utils/fileKind.js'
import { isCustomer } from '../../utils/permissions.js'

function statusTone(value) {
  if (value === 'approved') return 'success'
  if (value === 'rejected') return 'danger'
  if (value === 'pending') return 'warn'
  return 'neutral'
}

const DEFAULT_TITLES = {
  leave: '休假申请书',
  sick_leave: '病假申请书',
  expense: '费用支出审批单',
}

const { t, te, locale } = useI18n()
const requestId = ref('')
const opened = ref(false)
const detail = ref(null)
const balance = ref(null)
const loading = ref(true)
const acting = ref(false)
const rejecting = ref(false)
const comment = ref('')
const translating = ref(false)
const translationVisible = ref(false)
const translationFields = ref(null)

const user = computed(() => getUser())
const isAdmin = computed(() => user.value?.role === 'admin')
const content = computed(() => detail.value?.content || {})
const attachments = computed(() => detail.value?.attachments || [])
const lines = computed(() => (Array.isArray(content.value.items) ? content.value.items : []))
const isMine = computed(() => String(detail.value?.applicant?.id || '') === String(user.value?.id || ''))
const canEdit = computed(
  () => isMine.value && (detail.value?.status === 'pending' || detail.value?.status === 'rejected'),
)
const canWithdraw = computed(() => isMine.value && detail.value?.status === 'pending')
const canDecide = computed(() => {
  if (detail.value?.status !== 'pending') return false
  const role = user.value?.role
  if (role === 'admin') return true
  if (role === 'purchase' && detail.value?.form_type === 'supply_purchase') return true
  return false
})
const showDecision = computed(
  () => detail.value?.status === 'approved' || detail.value?.status === 'rejected' || detail.value?.decided_at,
)
const displayTitle = computed(() => {
  const row = detail.value
  if (!row) return ''
  if (!row.title || DEFAULT_TITLES[row.form_type] === row.title) return t(`approval.types.${row.form_type}`)
  return row.title
})

const fields = computed(() => {
  const row = detail.value
  if (!row) return []
  const body = content.value
  const list = []
  const push = (key, label, value) => {
    if (value == null || value === '') return
    list.push({ key, label, value: String(value) })
  }
  if (row.form_type === 'leave' || row.form_type === 'sick_leave') {
    if (row.form_type === 'leave') {
      push('leave_category', t('approval.leaveCategory'), t(`approval.leaveCategories.${body.leave_category || row.leave_category}`))
    }
    push('period', t('approval.period'), periodText(row))
    push('leave_days', t('approval.leaveDays'), row.leave_days)
  }
  if (row.form_type === 'leave') {
    push('content.reason', t('approval.reason'), body.reason)
    push('content.handover', t('approval.handover'), body.handover)
    push('content.emergency_phone', t('approval.emergencyPhone'), body.emergency_phone)
  }
  if (row.form_type === 'sick_leave') {
    push('content.symptom', t('approval.symptom'), body.symptom)
    push('content.hospital', t('approval.hospital'), body.hospital)
  }
  if (row.form_type === 'incident') {
    push('title', t('approval.docTitle'), displayTitle.value)
    push('content.when', t('approval.when'), body.when)
    push('content.where', t('approval.where'), body.where)
    push('content.who', t('approval.who'), body.who)
    push('content.what', t('approval.what'), body.what)
    push('content.why', t('approval.why'), body.why)
    push('content.how', t('approval.how'), body.how)
    push('content.loss_amount', t('approval.lossAmount'), body.loss_amount)
  }
  if (row.form_type === 'expense') {
    push('content.expense_date', t('approval.expenseDate'), body.expense_date)
    push('content.category', t('approval.expenseCategory'), t(`approval.expenseCategories.${body.category}`))
    push('content.pay_method', t('approval.payMethod'), t(`approval.payMethods.${body.pay_method}`))
    push('content.payee', t('approval.payee'), body.payee)
    push('content.reason', t('approval.reason'), body.reason)
  }
  if (row.form_type === 'proposal') {
    push('title', t('approval.docTitle'), displayTitle.value)
    push('content.category', t('approval.proposalCategory'), t(`approval.proposalCategories.${body.category}`))
    push('content.background', t('approval.background'), body.background)
    push('content.purpose', t('approval.purpose'), body.purpose)
    push('content.plan', t('approval.plan'), body.plan)
    push('content.expected_effect', t('approval.expectedEffect'), body.expected_effect)
    push('content.risk', t('approval.risk'), body.risk)
    push('content.execute_date', t('approval.executeDate'), body.execute_date)
  }
  return list
})

function deny() {
  uni.showToast({ title: t('common.noPermission'), icon: 'none' })
  setTimeout(() => uni.navigateBack({ fail: () => uni.switchTab({ url: '/pages/profile/index' }) }), 400)
}

function toast(title) {
  uni.showToast({ title, icon: 'none' })
}

function personName(person) {
  return person?.first_name || person?.username || '-'
}

function formatTime(iso) {
  if (!iso) return ''
  return String(iso).replace('T', ' ').slice(0, 16)
}

function halfLabel(value) {
  if (value === 'am' || value === 'pm') return t(`approval.${value}`)
  return ''
}

function periodText(row) {
  const start = [row.start_date, halfLabel(row.start_half)].filter(Boolean).join(' ')
  const end = [row.end_date, halfLabel(row.end_half)].filter(Boolean).join(' ')
  if (!start && !end) return ''
  return `${start} - ${end}`
}

function translated(key) {
  if (!translationVisible.value || !translationFields.value) return ''
  const value = translationFields.value[key]
  return value ? String(value) : ''
}

function absoluteUrl(url) {
  if (!url) return ''
  if (/^https?:\/\//i.test(url)) return url
  return `${API_BASE_URL}${url.startsWith('/') ? '' : '/'}${url}`
}

function downloadAndOpen(url, fileType) {
  uni.downloadFile({
    url,
    success(res) {
      if (res.statusCode !== 200) {
        toast(t('common.loadFailed'))
        return
      }
      uni.openDocument({
        filePath: res.tempFilePath,
        fileType,
        showMenu: true,
        fail() {
          toast(t('common.loadFailed'))
        },
      })
    },
    fail() {
      toast(t('common.loadFailed'))
    },
  })
}

function openAttachment(file) {
  const url = absoluteUrl(file.url)
  if (!url) return
  const name = file.original_name || ''
  const ext = extOf(name)
  if (isImageName(name) || ext === 'heic' || ext === 'heif') {
    const urls = attachments.value
      .filter((item) => {
        const itemExt = extOf(item.original_name)
        return isImageName(item.original_name) || itemExt === 'heic' || itemExt === 'heif'
      })
      .map((item) => absoluteUrl(item.url))
      .filter(Boolean)
    uni.previewImage({ urls: urls.length ? urls : [url], current: url })
    return
  }
  downloadAndOpen(url, openDocumentFileType(name) || 'pdf')
}

async function loadBalance(row) {
  if (row?.form_type !== 'leave') {
    balance.value = null
    return
  }
  const params = {}
  const applicantId = row.applicant?.id
  if (isAdmin.value && applicantId && String(applicantId) !== String(user.value?.id || '')) params.user = applicantId
  if (row.start_date) {
    const year = Number(String(row.start_date).slice(0, 4))
    if (year) params.year = year
  }
  try {
    const res = await leaveBalanceApi(params)
    balance.value = res.data || null
  } catch {
    balance.value = null
  }
}

function clearTranslation() {
  translationVisible.value = false
  translationFields.value = null
}

async function load() {
  loading.value = true
  clearTranslation()
  rejecting.value = false
  comment.value = ''
  try {
    const res = await approvalDetailApi(requestId.value)
    detail.value = res.data
    await loadBalance(res.data)
  } catch (err) {
    if (err?.code === 'AUTH_FORBIDDEN') {
      deny()
      return
    }
    toast(approvalErrorText(err, t, te))
  } finally {
    loading.value = false
  }
}

async function toggleTranslation() {
  if (translationVisible.value) {
    translationVisible.value = false
    return
  }
  if (translationFields.value) {
    translationVisible.value = true
    return
  }
  translating.value = true
  try {
    const res = await approvalTranslationApi(detail.value.id, locale.value)
    translationFields.value = res.data?.fields || {}
    translationVisible.value = true
  } catch (err) {
    if (err?.code === 'GEMINI_NOT_CONFIGURED') toast(t('approval.translationNotConfigured'))
    else toast(t('approval.translationFailed'))
  } finally {
    translating.value = false
  }
}

function edit() {
  uni.navigateTo({
    url: `/pages/approval-form/index?type=${detail.value.form_type}&id=${detail.value.id}`,
  })
}

function withdraw() {
  uni.showModal({
    title: t('approval.withdraw'),
    content: t('approval.withdrawConfirm'),
    success: async (res) => {
      if (!res.confirm || acting.value) return
      acting.value = true
      try {
        await approvalWithdrawalApi(detail.value.id)
        toast(t('approval.withdrawn'))
        await load()
      } catch (err) {
        toast(approvalErrorText(err, t, te))
      } finally {
        acting.value = false
      }
    },
  })
}

function approve() {
  uni.showModal({
    title: t('approval.approve'),
    content: t('approval.approve'),
    success: async (res) => {
      if (!res.confirm || acting.value) return
      acting.value = true
      try {
        await approvalDecisionApi(detail.value.id, { decision: 'approve', comment: '' })
        toast(t('approval.approved'))
        await load()
      } catch (err) {
        toast(approvalErrorText(err, t, te))
      } finally {
        acting.value = false
      }
    },
  })
}

async function confirmReject() {
  if (!String(comment.value || '').trim()) {
    toast(t('approval.rejectCommentRequired'))
    return
  }
  if (acting.value) return
  acting.value = true
  try {
    await approvalDecisionApi(detail.value.id, { decision: 'reject', comment: comment.value.trim() })
    toast(t('approval.rejected'))
    rejecting.value = false
    await load()
  } catch (err) {
    toast(approvalErrorText(err, t, te))
  } finally {
    acting.value = false
  }
}

onLoad((options) => {
  requestId.value = options?.id || ''
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (isCustomer(getUser()) || !requestId.value) {
    deny()
    return
  }
  load()
})

onShow(() => {
  setNavTitle('nav.approvalDetail')
  if (!opened.value) {
    opened.value = true
    return
  }
  if (requestId.value && !isCustomer(getUser())) load()
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.card {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
  margin-bottom: $rw-space-md;
}
.row,
.balance-row,
.actions {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.row {
  justify-content: space-between;
}
.doc,
.title,
.body {
  color: #1a3a4a;
}
.doc {
  font-size: 26rpx;
  font-weight: 600;
}
.title,
.body {
  display: block;
  margin-top: 8rpx;
  font-size: 28rpx;
}
.section {
  display: block;
  font-size: 24rpx;
  color: #5a6f7a;
}
.meta,
.trans {
  display: block;
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #889;
}
.trans {
  color: #1a6f8a;
}
.status {
  font-size: 22rpx;
  color: #9a6b12;
}
.status.approved {
  color: #1f7a4d;
}
.status.rejected {
  color: #c45c4a;
}
.status.withdrawn {
  color: #889;
}
.block,
.line,
.file {
  padding: 16rpx 0;
  border-bottom: 1px solid #eef2f5;
}
.block:last-child,
.line:last-child,
.file:last-child {
  border-bottom: none;
}
.balance-row {
  margin-top: 12rpx;
  justify-content: space-between;
  font-size: 24rpx;
  color: #1a3a4a;
}
.actions {
  flex-wrap: wrap;
  margin-top: 8rpx;
}
.actions button {
  flex: 1;
  min-width: 40%;
  margin: 0;
  font-size: 26rpx !important;
  border-radius: 12rpx !important;
}
.primary {
  background: #1f7a4d !important;
  color: #fff !important;
}
.danger {
  background: #c45c4a !important;
  color: #fff !important;
}
.ghost {
  background: #fff !important;
  color: #1a3a4a !important;
}
.area {
  width: 100%;
  min-height: 160rpx;
  margin-top: 12rpx;
  background: #f4f6f8;
  border-radius: 12rpx;
  padding: 16rpx 20rpx;
  box-sizing: border-box;
  font-size: 28rpx;
}
.empty {
  text-align: center;
  padding: 80rpx;
  color: #889;
}
</style>
