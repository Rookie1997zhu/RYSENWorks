<template>
  <article v-if="detail" class="sheet">
    <header class="sheet-head">
      <p class="company">{{ t('appName') }}</p>
      <h1>{{ t(`approval.types.${detail.form_type}`) }}</h1>
      <p class="doc-no">{{ t('approval.docNo') }}：{{ detail.doc_no }}</p>
    </header>
    <table class="grid">
      <tbody>
        <tr>
          <th>{{ t('approval.applicant') }}</th>
          <td>{{ applicantName }}</td>
          <th>{{ t('approval.submittedAt') }}</th>
          <td>{{ formatDate(detail.created_at) }}</td>
        </tr>
        <template v-if="detail.form_type === 'leave'">
          <tr>
            <th>{{ t('approval.leaveCategory') }}</th>
            <td>{{ t(`approval.leaveCategories.${detail.leave_category}`) }}</td>
            <th>{{ t('approval.leaveDays') }}</th>
            <td>{{ detail.leave_days }}</td>
          </tr>
          <tr>
            <th>{{ t('approval.period') }}</th>
            <td colspan="3">{{ periodText }}</td>
          </tr>
          <tr>
            <th>{{ t('approval.reason') }}</th>
            <td colspan="3">
              {{ detail.content?.reason }}
              <span v-if="fieldText('content.reason')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.reason') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.handover') }}</th>
            <td>
              {{ detail.content?.handover }}
              <span v-if="fieldText('content.handover')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.handover') }}</span>
            </td>
            <th>{{ t('approval.emergencyPhone') }}</th>
            <td>{{ detail.content?.emergency_phone }}</td>
          </tr>
        </template>
        <template v-else-if="detail.form_type === 'sick_leave'">
          <tr>
            <th>{{ t('approval.leaveDays') }}</th>
            <td>{{ detail.leave_days }}</td>
            <th>{{ t('approval.hospital') }}</th>
            <td>
              {{ detail.content?.hospital || '—' }}
              <span v-if="fieldText('content.hospital')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.hospital') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.period') }}</th>
            <td colspan="3">{{ periodText }}</td>
          </tr>
          <tr>
            <th>{{ t('approval.symptom') }}</th>
            <td colspan="3">
              {{ detail.content?.symptom }}
              <span v-if="fieldText('content.symptom')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.symptom') }}</span>
            </td>
          </tr>
        </template>
        <template v-else-if="detail.form_type === 'incident'">
          <tr>
            <th>{{ t('approval.docTitle') }}</th>
            <td colspan="3">
              {{ detail.title }}
              <span v-if="fieldText('title')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('title') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.when') }}</th>
            <td>{{ detail.content?.when }}</td>
            <th>{{ t('approval.where') }}</th>
            <td>
              {{ detail.content?.where }}
              <span v-if="fieldText('content.where')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.where') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.who') }}</th>
            <td colspan="3">
              {{ detail.content?.who }}
              <span v-if="fieldText('content.who')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.who') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.what') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.what }}
              <span v-if="fieldText('content.what')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.what') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.why') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.why }}
              <span v-if="fieldText('content.why')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.why') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.how') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.how }}
              <span v-if="fieldText('content.how')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.how') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.lossAmount') }}</th>
            <td colspan="3">{{ detail.content?.loss_amount || '—' }}</td>
          </tr>
        </template>
        <template v-else-if="detail.form_type === 'expense'">
          <tr>
            <th>{{ t('approval.expenseDate') }}</th>
            <td>{{ detail.content?.expense_date }}</td>
            <th>{{ t('approval.expenseCategory') }}</th>
            <td>{{ t(`approval.expenseCategories.${detail.content?.category}`) }}</td>
          </tr>
          <tr>
            <th>{{ t('approval.reason') }}</th>
            <td colspan="3">
              {{ detail.content?.reason }}
              <span v-if="fieldText('content.reason')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.reason') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.payMethod') }}</th>
            <td>{{ t(`approval.payMethods.${detail.content?.pay_method}`) }}</td>
            <th>{{ t('approval.payee') }}</th>
            <td>
              {{ detail.content?.payee }}
              <span v-if="fieldText('content.payee')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.payee') }}</span>
            </td>
          </tr>
        </template>
        <template v-else-if="detail.form_type === 'supply_purchase'">
          <tr>
            <th>{{ t('approval.needByDate') }}</th>
            <td>{{ detail.content?.need_by_date }}</td>
            <th>{{ t('approval.supplyCategory') }}</th>
            <td>{{ t(`approval.supplyCategories.${detail.content?.category}`) }}</td>
          </tr>
          <tr>
            <th>{{ t('approval.reason') }}</th>
            <td colspan="3">
              {{ detail.content?.reason }}
              <span v-if="fieldText('content.reason')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.reason') }}</span>
            </td>
          </tr>
        </template>
        <template v-else>
          <tr>
            <th>{{ t('approval.docTitle') }}</th>
            <td colspan="3">
              {{ detail.title }}
              <span v-if="fieldText('title')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('title') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.proposalCategory') }}</th>
            <td colspan="3">{{ t(`approval.proposalCategories.${detail.content?.category}`) }}</td>
          </tr>
          <tr>
            <th>{{ t('approval.background') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.background }}
              <span v-if="fieldText('content.background')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.background') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.purpose') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.purpose }}
              <span v-if="fieldText('content.purpose')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.purpose') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.plan') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.plan }}
              <span v-if="fieldText('content.plan')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.plan') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.expectedEffect') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.expected_effect }}
              <span v-if="fieldText('content.expected_effect')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.expected_effect') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.risk') }}</th>
            <td colspan="3" class="multiline">
              {{ detail.content?.risk || '—' }}
              <span v-if="fieldText('content.risk')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('content.risk') }}</span>
            </td>
          </tr>
          <tr>
            <th>{{ t('approval.executeDate') }}</th>
            <td colspan="3">{{ detail.content?.execute_date || '—' }}</td>
          </tr>
        </template>
      </tbody>
    </table>

    <table v-if="lines.length" class="grid lines">
      <thead>
        <tr>
          <th>{{ t('approval.lineName') }}</th>
          <th>{{ t('approval.quantity') }}</th>
          <th>{{ t('approval.unitPrice') }}</th>
          <th>{{ t('approval.lineAmount') }}</th>
          <th>{{ t('approval.remark') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, index) in lines" :key="index">
          <td>
            {{ row.name }}
            <span v-if="fieldText(`content.items.${index}.name`)" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText(`content.items.${index}.name`) }}</span>
          </td>
          <td>{{ row.quantity }}</td>
          <td>{{ row.unit_price }}</td>
          <td>{{ row.amount }}</td>
          <td>
            {{ row.remark }}
            <span v-if="fieldText(`content.items.${index}.remark`)" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText(`content.items.${index}.remark`) }}</span>
          </td>
        </tr>
        <tr>
          <th colspan="3">{{ t('approval.total') }}</th>
          <td colspan="2">{{ detail.amount }}　{{ words }}</td>
        </tr>
      </tbody>
    </table>

    <table class="grid sign">
      <tbody>
        <tr>
          <th>{{ t('approval.applicantSign') }}</th>
          <td>{{ applicantName }}</td>
          <th>{{ t('approval.decision') }}</th>
          <td>{{ t(`approval.statuses.${detail.status}`) }}</td>
        </tr>
        <tr>
          <th>{{ t('approval.approver') }}</th>
          <td>{{ detail.decided_by?.first_name || detail.decided_by?.username || '' }}</td>
          <th>{{ t('approval.decidedAt') }}</th>
          <td>{{ formatDate(detail.decided_at) }}</td>
        </tr>
        <tr>
          <th>{{ t('approval.decisionComment') }}</th>
          <td colspan="3" class="multiline">
            {{ detail.decision_comment }}
            <span v-if="fieldText('decision_comment')" class="translated no-print">{{ t('approval.translationLabel') }}：{{ fieldText('decision_comment') }}</span>
          </td>
        </tr>
      </tbody>
    </table>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { amountInWords } from '@/utils/amountInWords'

const props = defineProps({
  detail: { type: Object, default: null },
  translation: { type: Object, default: null },
})
const { t } = useI18n()

function fieldText(key) {
  const value = props.translation?.[key]
  return value ? String(value) : ''
}

const applicantName = computed(
  () => props.detail?.applicant?.first_name || props.detail?.applicant?.username || '',
)
const lines = computed(() => props.detail?.content?.items || [])
const words = computed(() => (props.detail?.amount != null ? amountInWords(props.detail.amount) : ''))
const periodText = computed(() => {
  const row = props.detail
  if (!row?.start_date) return ''
  return `${row.start_date} ${t(`approval.${row.start_half}`)} — ${row.end_date} ${t(`approval.${row.end_half}`)}`
})

function formatDate(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}
</script>

<style scoped>
.sheet {
  width: min(190mm, 100%);
  margin: 0 auto;
  color: #111;
  background: #fff;
}
.sheet-head {
  text-align: center;
  margin-bottom: 12px;
}
.company {
  margin: 0;
  letter-spacing: 0.12em;
  font-size: 14px;
}
.sheet-head h1 {
  margin: 6px 0;
  font-size: 22px;
  font-weight: 700;
}
.doc-no {
  margin: 0;
  text-align: right;
  font-size: 13px;
}
.grid {
  width: 100%;
  border-collapse: collapse;
  margin-bottom: 10px;
  font-size: 13px;
}
.grid th,
.grid td {
  border: 1px solid #222;
  padding: 8px 10px;
  vertical-align: top;
  text-align: left;
}
.grid th {
  width: 18%;
  background: #f5f5f5;
  font-weight: 600;
  white-space: nowrap;
}
.multiline {
  white-space: pre-wrap;
  min-height: 48px;
}
.translated {
  display: block;
  margin-top: 4px;
  color: #666;
  font-size: 12px;
  font-weight: 400;
}
.lines th,
.lines td {
  width: auto;
}
@media print {
  .sheet {
    width: auto;
  }
  .grid th {
    background: #fff;
  }
  .no-print {
    display: none !important;
  }
}
</style>
