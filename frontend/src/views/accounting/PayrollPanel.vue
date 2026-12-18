<template>
  <div class="panel" v-loading="loading">
    <h3>{{ t('accounting.payroll.title') }}</h3>
    <p class="muted small">{{ t('accounting.payroll.hint') }}</p>

    <div class="sums">
      <span>{{ t('accounting.payroll.groups.management') }} <b>{{ formatMoney(totals?.management) }}</b></span>
      <span>{{ t('accounting.payroll.groups.production') }} <b>{{ formatMoney(totals?.production) }}</b></span>
      <span>{{ t('accounting.cards.labor') }} <b>{{ formatMoney(totals?.labor) }}</b></span>
      <span>{{ t('accounting.payroll.totalPaid') }} <b class="auto">{{ formatMoney(totals?.paid) }}</b></span>
      <span>{{ t('accounting.payroll.totalUnpaid') }} <b :class="{ neg: Number(totals?.unpaid) > 0 }">{{ formatMoney(totals?.unpaid) }}</b></span>
    </div>

    <p v-if="!loading && !employees.length" class="muted">{{ t('accounting.payroll.empty') }}</p>
    <div v-for="emp in employees" :key="emp.id" class="emp">
      <div class="line">
        <strong class="name">{{ emp.name }}</strong>
        <el-select :model-value="emp.current_group" size="small" class="f-group" @change="(v) => changeGroup(emp, v)">
          <el-option v-for="g in GROUPS" :key="g" :value="g" :label="t(`accounting.payroll.groups.${g}`)" />
        </el-select>
        <span v-if="!emp.active" class="muted small">{{ t('accounting.payroll.inactive') }}</span>
        <el-input v-model="emp.payInput" inputmode="decimal" class="f-pay" :placeholder="t('accounting.payroll.pay')" />
        <el-button size="small" :disabled="emp.payInput === ''" @click="savePay(emp)">{{ t('common.save') }}</el-button>
        <el-button size="small" text @click="toggle(emp.id)">
          {{ t('accounting.payroll.summaryLine', { days: emp.days, hours: emp.hours }) }} {{ open === emp.id ? '▲' : '▼' }}
        </el-button>
        <el-button v-if="emp.active" size="small" type="danger" @click="removeEmployee(emp)">
          {{ t('accounting.payroll.deactivate') }}
        </el-button>
      </div>
      <AttachmentBox owner-type="pay" :owner-id="emp.pay?.id ?? null" :hint="t('accounting.payroll.attachAfterPay')" />

      <div v-if="open === emp.id" class="attendance">
        <div class="table-scroll">
          <table v-if="emp.records.length">
            <thead>
              <tr>
                <th v-for="key in ['date', 'clockIn', 'clockOut', 'breakMinutes', 'status', 'hours']" :key="key">
                  {{ t(`accounting.payroll.${key}`) }}
                </th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="rec in emp.records" :key="rec.id">
                <td>{{ rec.work_date }}</td>
                <td>{{ rec.clock_in?.slice(0, 5) || '—' }}</td>
                <td>{{ rec.clock_out?.slice(0, 5) || '—' }}</td>
                <td>{{ rec.break_minutes }}</td>
                <td>{{ t(`accounting.payroll.statuses.${rec.status}`) }}</td>
                <td>{{ rec.hours }}</td>
                <td><el-button size="small" type="danger" text @click="removeRecord(rec)">{{ t('common.delete') }}</el-button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="line add">
          <el-date-picker v-model="record.work_date" type="date" value-format="YYYY-MM-DD" class="f-date" :placeholder="t('accounting.payroll.date')" />
          <el-time-picker v-model="record.clock_in" format="HH:mm" value-format="HH:mm" class="f-time" :placeholder="t('accounting.payroll.clockIn')" />
          <el-time-picker v-model="record.clock_out" format="HH:mm" value-format="HH:mm" class="f-time" :placeholder="t('accounting.payroll.clockOut')" />
          <label class="small">{{ t('accounting.payroll.breakMinutes') }}
            <el-input-number v-model="record.break_minutes" :min="0" :max="1440" :controls="false" class="f-break" />
          </label>
          <el-select v-model="record.status" class="f-group">
            <el-option v-for="s in STATUSES" :key="s" :value="s" :label="t(`accounting.payroll.statuses.${s}`)" />
          </el-select>
          <el-button type="primary" size="small" :disabled="!record.work_date" @click="addRecord(emp)" :loading="busy">
            {{ t('accounting.payroll.addAttendance') }}
          </el-button>
        </div>
      </div>
    </div>

    <div class="line add">
      <el-input v-model="person.name" maxlength="100" class="f-pay" :placeholder="t('accounting.payroll.name')" />
      <el-select v-model="person.group" class="f-group">
        <el-option v-for="g in GROUPS" :key="g" :value="g" :label="t(`accounting.payroll.groups.${g}`)" />
      </el-select>
      <el-button type="primary" size="small" :disabled="!person.name.trim()" @click="addEmployee" :loading="busy">
        {{ t('accounting.payroll.addEmployee') }}
      </el-button>
    </div>

    <h3 class="payouts-title">{{ t('accounting.payroll.payoutsTitle') }}</h3>
    <p class="muted small">{{ t('accounting.payroll.payoutsHint') }}</p>
    <PayoutList :owner="{ wage_year: year, wage_month: month }" :limit="totals?.unpaid || ''" @changed="onPayoutChanged" />
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  attendanceCreateApi,
  attendanceDeleteApi,
  employeeCreateApi,
  employeeDeleteApi,
  employeeUpdateApi,
  paySaveApi,
  payrollApi,
} from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import PayoutList from './PayoutList.vue'
import { defaultDate } from './dates'
import { errorText, formatMoney2 as formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, month: { type: Number, required: true } })
const emit = defineEmits(['changed'])
const { t } = useI18n()
const GROUPS = ['management', 'production']
const STATUSES = ['normal', 'overtime', 'leave', 'absent']

const employees = ref([])
const totals = ref(null)
const loading = ref(false)
const open = ref(null)
const person = reactive({ name: '', group: 'production' })
const record = reactive({ work_date: '', clock_in: '', clock_out: '', break_minutes: 0, status: 'normal' })

async function load() {
  loading.value = true
  try {
    const data = (await payrollApi(props.year, props.month)).data
    employees.value = data.employees.map((e) => ({ ...e, payInput: e.pay?.amount ?? '' }))
    totals.value = data.totals
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
load()

// 发放记录变化后：刷新本月合计，并通知上方的应付小结和未付角标
async function onPayoutChanged() {
  await load()
  emit('changed')
}

const busy = ref(false)
async function run(action) {
  if (busy.value) return
  busy.value = true
  try {
    await action()
    await load()
    emit('changed')
    ElMessage.success(t('accounting.saved'))
  } catch (e) {
    // 被拒绝时（如本月应发小于已发）显示后端提示，并恢复输入框里的旧值
    ElMessage.error(errorText(e, t('common.error')))
    await load()
  } finally {
    busy.value = false
  }
}
async function confirmed(message) {
  try {
    await ElMessageBox.confirm(message, t('common.delete'), { type: 'warning' })
    return true
  } catch {
    return false
  }
}

function toggle(id) {
  open.value = open.value === id ? null : id
  Object.assign(record, {
    work_date: defaultDate(props.year, props.month),
    clock_in: '08:30',
    clock_out: '17:30',
    break_minutes: 60,
    status: 'normal',
  })
}
const savePay = (emp) => run(() => paySaveApi(props.year, props.month, emp.id, emp.payInput))
const changeGroup = (emp, group) => run(() => employeeUpdateApi(emp.id, { group }))
const addEmployee = () =>
  run(async () => {
    await employeeCreateApi({ name: person.name.trim(), group: person.group })
    person.name = ''
  })
async function removeEmployee(emp) {
  if (await confirmed(t('accounting.payroll.deactivateConfirm', { name: emp.name }))) {
    await run(() => employeeDeleteApi(emp.id))
  }
}
const addRecord = (emp) => {
  const off = record.status === 'leave' || record.status === 'absent'
  return run(() =>
    attendanceCreateApi({
      ...record,
      employee: emp.id,
      clock_in: off ? null : record.clock_in || null,
      clock_out: off ? null : record.clock_out || null,
      break_minutes: record.break_minutes || 0,
    }),
  )
}
async function removeRecord(rec) {
  if (await confirmed(t('accounting.deleteConfirm'))) await run(() => attendanceDeleteApi(rec.id))
}
</script>

<style scoped>
h3 { margin: 0 0 6px; font-size: 16px; }
.small { font-size: 12px; }
.sums { display: flex; flex-wrap: wrap; gap: 20px; margin: 10px 0 14px; font-size: 13px; }
.sums b { font-size: 18px; margin-left: 4px; }
.auto { color: #2a5f9f; }
.neg { color: #a52e41; }
.payouts-title { margin-top: 18px; }
.emp { padding: 10px 0; border-top: 1px solid var(--erp-border); }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
.line.add { padding: 10px; margin: 10px 0 0; border: 1px dashed var(--erp-border); border-radius: 8px; }
.name { min-width: 90px; }
.f-group { width: 130px; }
.f-pay { width: 180px; }
.line :deep(.f-date) { width: 150px; }
.line :deep(.f-time) { width: 120px; }
.f-break { width: 70px; }
.attendance table { width: 100%; min-width: 560px; border-collapse: collapse; font-size: 13px; }
.attendance th, .attendance td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--erp-border); white-space: nowrap; }
</style>
