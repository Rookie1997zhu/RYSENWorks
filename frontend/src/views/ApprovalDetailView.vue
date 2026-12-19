<template>
  <div class="page" v-loading="loading">
    <div class="header-row no-print">
      <div class="title-block">
        <h2 class="page-title">
          {{ detail ? t(`approval.types.${detail.form_type}`) : '' }}
          <span v-if="detail" class="status-tag" :class="`is-${detail.status}`">{{ t(`approval.statuses.${detail.status}`) }}</span>
        </h2>
        <p v-if="detail" class="detail-sub">
          {{ t('approval.docNo') }} {{ detail.doc_no }} · {{ t('approval.applicant') }} {{ applicantName }} · {{ formatDateTime(detail.created_at, locale) }}
        </p>
      </div>
      <div class="actions">
        <el-button @click="router.push({ name: 'approvals' })">{{ t('approval.back') }}</el-button>
        <el-button v-if="canEdit" @click="edit">{{ t('approval.editResubmit') }}</el-button>
        <el-button v-if="canWithdraw" @click="withdraw">{{ t('approval.withdraw') }}</el-button>
        <el-button :loading="translating" @click="toggleTranslation">
          {{ translationButtonLabel }}
        </el-button>
        <el-button @click="printSheet">{{ t('approval.print') }}</el-button>
        <el-button v-if="canDecide" type="danger" plain @click="rejectVisible = true">{{ t('approval.reject') }}</el-button>
        <el-button v-if="canDecide" type="success" @click="approve">{{ t('approval.approve') }}</el-button>
      </div>
    </div>
    <div class="detail-grid">
      <div class="detail-main panel">
        <ApprovalPrintSheet :detail="detail" :translation="translationVisible ? translationFields : null" />
      </div>
      <aside class="detail-side no-print">
        <LeaveBalanceCard v-if="detail?.form_type === 'leave'" :balance="balance" />
        <div v-if="detail?.attachments?.length" class="panel attachments">
          <div class="card-head"><h3>{{ t('approval.attachments') }}</h3></div>
          <ul>
            <li v-for="item in detail.attachments" :key="item.id">
              <a :href="item.url" target="_blank" rel="noopener">{{ item.original_name || item.id }}</a>
            </li>
          </ul>
        </div>
      </aside>
    </div>

    <el-dialog v-model="rejectVisible" :title="t('approval.reject')" width="420px" class="no-print">
      <el-form ref="rejectRef" :model="rejectForm" :rules="rejectRules" @submit.prevent="reject">
        <el-form-item :label="t('approval.decisionComment')" prop="comment">
          <el-input v-model="rejectForm.comment" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="rejectVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="danger" :loading="acting" @click="reject">{{ t('approval.reject') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import ApprovalPrintSheet from '@/components/approvals/ApprovalPrintSheet.vue'
import LeaveBalanceCard from '@/components/approvals/LeaveBalanceCard.vue'
import { approvalDecisionApi, approvalDetailApi, approvalTranslationApi, approvalWithdrawalApi, leaveBalanceApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/formatDateTime'
import { refreshApprovalTodo } from '@/composables/useApprovalTodo'

const route = useRoute()
const router = useRouter()
const { t, locale } = useI18n()
const auth = useAuthStore()
const loading = ref(false)
const acting = ref(false)
const detail = ref(null)
const balance = ref(null)
const rejectVisible = ref(false)
const rejectRef = ref(null)
const rejectForm = reactive({ comment: '' })
const translating = ref(false)
const translationVisible = ref(false)
const translationFields = ref(null)
const translationButtonLabel = computed(() => {
  if (translating.value) return t('approval.translating')
  if (translationVisible.value) return t('approval.hideTranslation')
  return t('approval.aiTranslate')
})
const rejectRules = computed(() => ({
  comment: [
    {
      required: true,
      trigger: 'blur',
      validator: (_rule, value, callback) => {
        if (!String(value || '').trim()) callback(new Error(t('approval.rejectCommentRequired')))
        else callback()
      },
    },
  ],
}))

const applicantName = computed(() => {
  const a = detail.value?.applicant
  return a?.first_name || a?.username || a?.name || ''
})
const isMine = computed(() => detail.value?.applicant?.id === auth.user?.id)
const canEdit = computed(
  () => isMine.value && (detail.value?.status === 'pending' || detail.value?.status === 'rejected'),
)
const canWithdraw = computed(() => isMine.value && detail.value?.status === 'pending')
const canDecide = computed(() => {
  if (detail.value?.status !== 'pending') return false
  if (auth.isAdmin) return true
  return auth.isPurchase && detail.value?.form_type === 'supply_purchase'
})

function clearTranslation() {
  translationVisible.value = false
  translationFields.value = null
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
  } catch (e) {
    if (e?.code === 'GEMINI_NOT_CONFIGURED') {
      ElMessage.error(t('approval.translationNotConfigured'))
    } else {
      ElMessage.error(t('approval.translationFailed'))
    }
  } finally {
    translating.value = false
  }
}

async function loadBalance(row) {
  if (row?.form_type !== 'leave') {
    balance.value = null
    return
  }
  const params = {}
  const applicantId = row.applicant?.id
  if (auth.isAdmin && applicantId && applicantId !== auth.user?.id) {
    params.user = applicantId
  }
  if (row.start_date) {
    const year = Number(String(row.start_date).slice(0, 4))
    if (year) params.year = year
  }
  try {
    const res = await leaveBalanceApi(params)
    balance.value = res.data
  } catch {
    balance.value = null
  }
}

async function load() {
  loading.value = true
  clearTranslation()
  try {
    const res = await approvalDetailApi(route.params.id)
    detail.value = res.data
    await loadBalance(res.data)
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    loading.value = false
  }
}

function edit() {
  router.push({
    name: 'approval-new',
    params: { type: detail.value.form_type },
    query: { request: String(detail.value.id) },
  })
}

async function withdraw() {
  try {
    await ElMessageBox.confirm(t('approval.withdrawConfirm'), t('approval.withdraw'))
  } catch {
    return
  }
  acting.value = true
  try {
    await approvalWithdrawalApi(detail.value.id)
    ElMessage.success(t('approval.withdrawn'))
    refreshApprovalTodo()
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    acting.value = false
  }
}

async function approve() {
  acting.value = true
  try {
    await approvalDecisionApi(detail.value.id, { decision: 'approve', comment: '' })
    ElMessage.success(t('approval.approved'))
    refreshApprovalTodo()
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    acting.value = false
  }
}

async function reject() {
  try {
    await rejectRef.value?.validate()
  } catch {
    return
  }
  acting.value = true
  try {
    await approvalDecisionApi(detail.value.id, { decision: 'reject', comment: rejectForm.comment.trim() })
    rejectVisible.value = false
    ElMessage.success(t('approval.rejected'))
    refreshApprovalTodo()
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    acting.value = false
  }
}

function printSheet() {
  window.print()
}

watch(locale, clearTranslation)
onMounted(load)
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}
.header-row {
  flex-wrap: wrap;
  align-items: flex-start;
}
.title-block .page-title {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 10px;
}
.detail-sub {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--erp-muted);
}
.status-tag {
  padding: 2px 10px;
  border-radius: 999px;
  background: #e9eff1;
  color: #4d6067;
  font-size: 12px;
  font-weight: 700;
}
.status-tag.is-pending {
  background: #fff1da;
  color: #85500f;
}
.status-tag.is-approved {
  background: #e0f3eb;
  color: #136a52;
}
.status-tag.is-rejected {
  background: #fce8eb;
  color: #a52e41;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 16px;
  align-items: start;
}
.detail-main,
.detail-side {
  min-width: 0;
}
.detail-side :deep(.balance) {
  margin-bottom: 14px;
}
.detail-side :deep(.stats) {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px 12px;
}
.detail-side :deep(.year) {
  grid-column: 1 / -1;
}
.detail-main {
  overflow-x: auto;
  padding: 16px;
}
@media (max-width: 960px) {
  .detail-grid {
    grid-template-columns: 1fr;
  }
}
.attachments ul {
  margin: 8px 0 0;
  padding-left: 18px;
}
@media print {
  .detail-grid {
    display: block;
  }
  .no-print {
    display: none !important;
  }
  :global(.topbar),
  :global(.el-overlay) {
    display: none !important;
  }
}
</style>
