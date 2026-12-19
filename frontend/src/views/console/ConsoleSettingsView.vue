<template>
  <div class="page console-page">
    <el-tabs v-model="activeTab" class="settings-tabs">
      <el-tab-pane name="reminder" :label="t('console.settings.tabs.reminder')">
        <section class="panel" v-loading="reminderLoading">
          <p class="muted hint">{{ t('console.settings.reminder.hint') }}</p>
          <el-form label-width="180px" class="settings-form">
            <el-form-item :label="t('console.settings.reminder.enabled')">
              <el-switch v-model="reminder.enabled" />
            </el-form-item>
            <el-form-item :label="t('console.settings.reminder.runAt')">
              <el-time-select v-model="reminder.run_at" start="00:00" end="23:30" step="00:30" style="width: 140px" />
            </el-form-item>
            <el-form-item :label="t('console.settings.reminder.deliveryOffsets')">
              <el-input v-model="deliveryOffsetsText" style="width: 220px" />
              <span class="field-tip">{{ t('console.settings.reminder.offsetsTip') }}</span>
            </el-form-item>
            <el-form-item :label="t('console.settings.reminder.milestoneOffsets')">
              <el-input v-model="milestoneOffsetsText" style="width: 220px" />
            </el-form-item>
            <el-form-item :label="t('console.settings.reminder.overdueDays')">
              <el-input-number v-model="reminder.overdue_days" :min="0" :max="365" />
            </el-form-item>
            <el-form-item :label="t('console.settings.reminder.attentionAhead')">
              <el-input-number v-model="reminder.attention_ahead_days" :min="1" :max="90" />
            </el-form-item>
            <el-form-item :label="t('console.settings.reminder.attentionOverdue')">
              <el-input-number v-model="reminder.attention_overdue_days" :min="1" :max="365" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="saving === 'reminder'" @click="saveReminder">{{ t('common.save') }}</el-button>
            </el-form-item>
          </el-form>
        </section>
      </el-tab-pane>

      <el-tab-pane name="company" :label="t('console.settings.tabs.company')">
        <section class="panel" v-loading="companyLoading">
          <p class="muted hint">{{ t('console.settings.company.hint') }}</p>
          <el-form label-width="120px" class="settings-form">
            <el-form-item :label="t('console.settings.company.name')">
              <el-input v-model="company.name" maxlength="300" />
            </el-form-item>
            <el-form-item :label="t('console.settings.company.address')">
              <el-input v-model="company.address" type="textarea" :rows="2" maxlength="500" />
            </el-form-item>
            <el-form-item :label="t('console.settings.company.contact')">
              <el-input v-model="company.contact" maxlength="100" />
            </el-form-item>
            <el-form-item :label="t('console.settings.company.phone')">
              <el-input v-model="company.phone" maxlength="50" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="saving === 'company'" @click="saveCompany">{{ t('common.save') }}</el-button>
            </el-form-item>
          </el-form>
        </section>
      </el-tab-pane>

      <el-tab-pane name="freight" :label="t('console.settings.tabs.freight')">
        <section class="panel" v-loading="freightLoading">
          <div class="panel-head">
            <p class="muted hint">{{ t('console.settings.freight.hint') }}</p>
            <el-button type="primary" size="small" @click="openFreight()">{{ t('common.create') }}</el-button>
          </div>
          <div class="table-scroll">
            <el-table :data="freightRates" size="small" :empty-text="t('console.common.noData')">
              <el-table-column :label="t('console.settings.freight.paymentType')" width="100">
                <template #default="{ row }">{{ t(`console.settings.freight.payment.${row.payment_type}`) }}</template>
              </el-table-column>
              <el-table-column :label="t('console.settings.freight.weightRange')" min-width="160">
                <template #default="{ row }">{{ row.weight_from }} – {{ row.weight_to }} kg</template>
              </el-table-column>
              <el-table-column :label="t('console.settings.freight.amount')" width="140">
                <template #default="{ row }">{{ row.amount }} {{ row.currency }}</template>
              </el-table-column>
              <el-table-column :label="t('common.actions')" width="150" fixed="right">
                <template #default="{ row }">
                  <el-button size="small" @click="openFreight(row)">{{ t('common.edit') }}</el-button>
                  <el-button size="small" type="danger" plain @click="removeFreight(row)">{{ t('common.delete') }}</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </section>
      </el-tab-pane>

      <el-tab-pane name="holiday" :label="t('console.settings.tabs.holiday')">
        <section class="panel">
          <p class="muted hint">{{ t('console.settings.holiday.hint') }}</p>
          <div class="inline-row">
            <el-input-number v-model="holidayYear" :min="2020" :max="2100" />
            <el-button type="primary" :loading="saving === 'holiday'" @click="syncHolidays">
              {{ t('console.settings.holiday.sync') }}
            </el-button>
          </div>
        </section>
      </el-tab-pane>

      <el-tab-pane name="ai" :label="t('console.settings.tabs.ai')">
        <section class="panel" v-loading="aiLoading">
          <p class="muted hint">{{ t('console.settings.ai.hint') }}</p>
          <el-form label-width="160px" class="settings-form">
            <el-form-item :label="t('console.settings.ai.provider')">
              <el-select v-model="ai.provider" style="width: 200px" @change="onProviderChange">
                <el-option value="kimi" label="Kimi (Moonshot)" />
                <el-option value="gemini" label="Google Gemini" />
              </el-select>
            </el-form-item>
            <el-form-item :label="t('console.settings.ai.model')">
              <el-input v-model="ai.model" style="width: 260px" maxlength="100" />
            </el-form-item>
            <el-form-item :label="t('console.settings.ai.apiKey')">
              <div class="key-block">
                <div class="key-status">
                  <el-tag size="small" :type="keyStatusType">{{ keyStatusLabel }}</el-tag>
                  <span v-if="ai.api_key_masked" class="mono">{{ ai.api_key_masked }}</span>
                </div>
                <el-input
                  v-model="apiKeyInput"
                  type="password"
                  show-password
                  autocomplete="new-password"
                  style="width: 360px"
                  :placeholder="t('console.settings.ai.apiKeyPlaceholder')"
                />
                <el-button v-if="ai.key_source === 'console'" link type="danger" @click="clearApiKey">
                  {{ t('console.settings.ai.clearKey') }}
                </el-button>
              </div>
            </el-form-item>
            <el-form-item :label="t('console.settings.ai.weeklyEnabled')">
              <el-switch v-model="ai.weekly_report_enabled" />
            </el-form-item>
            <el-form-item :label="t('console.settings.ai.weekday')">
              <el-select v-model="ai.weekly_report_weekday" style="width: 140px">
                <el-option v-for="day in 7" :key="day" :value="day - 1" :label="t(`console.settings.ai.weekdays.${day - 1}`)" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="saving === 'ai'" @click="saveAi">{{ t('common.save') }}</el-button>
            </el-form-item>
          </el-form>
        </section>
      </el-tab-pane>
    </el-tabs>

    <el-dialog v-model="freightDialog" :title="freightForm.id ? t('common.edit') : t('common.create')" width="440px">
      <el-form label-width="110px">
        <el-form-item :label="t('console.settings.freight.paymentType')">
          <el-radio-group v-model="freightForm.payment_type">
            <el-radio value="collect">{{ t('console.settings.freight.payment.collect') }}</el-radio>
            <el-radio value="prepaid">{{ t('console.settings.freight.payment.prepaid') }}</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="t('console.settings.freight.weightFrom')">
          <el-input-number v-model="freightForm.weight_from" :min="0" :precision="2" :step="0.5" />
        </el-form-item>
        <el-form-item :label="t('console.settings.freight.weightTo')">
          <el-input-number v-model="freightForm.weight_to" :min="0" :precision="2" :step="0.5" />
        </el-form-item>
        <el-form-item :label="t('console.settings.freight.amount')">
          <el-input-number v-model="freightForm.amount" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item :label="t('console.settings.freight.currency')">
          <el-select v-model="freightForm.currency" style="width: 120px">
            <el-option value="KRW" label="KRW" />
            <el-option value="CNY" label="CNY" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="freightDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving === 'freight'" @click="saveFreight">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  consoleAiSettingApi,
  consoleAiSettingUpdateApi,
  consoleCompanyProfileApi,
  consoleCompanyProfileUpdateApi,
  consoleFreightRateCreateApi,
  consoleFreightRateDeleteApi,
  consoleFreightRateListApi,
  consoleFreightRateUpdateApi,
  consoleReminderSettingApi,
  consoleReminderSettingUpdateApi,
  holidaySyncApi,
} from '@/api'

const { t } = useI18n()

const activeTab = ref('reminder')
const saving = ref('')

const reminder = reactive({
  enabled: true,
  run_at: '09:00',
  delivery_offsets: [],
  milestone_offsets: [],
  overdue_days: 3,
  attention_ahead_days: 7,
  attention_overdue_days: 30,
})
const deliveryOffsetsText = ref('')
const milestoneOffsetsText = ref('')
const reminderLoading = ref(false)

const company = reactive({ name: '', address: '', contact: '', phone: '' })
const companyLoading = ref(false)

const freightRates = ref([])
const freightLoading = ref(false)
const freightDialog = ref(false)
const freightForm = reactive({ id: null, payment_type: 'collect', weight_from: 0, weight_to: 0, amount: 0, currency: 'KRW' })

const holidayYear = ref(new Date().getFullYear())

const ai = reactive({
  provider: 'kimi',
  model: '',
  weekly_report_enabled: false,
  weekly_report_weekday: 0,
  key_source: 'none',
  key_invalid: false,
  api_key_masked: '',
})
const apiKeyInput = ref('')
const aiLoading = ref(false)

function onProviderChange(provider) {
  if (provider === 'kimi' && (!ai.model || String(ai.model).includes('gemini'))) {
    ai.model = 'kimi-k3'
  }
  if (provider === 'gemini' && (!ai.model || String(ai.model).includes('moonshot') || String(ai.model).includes('kimi'))) {
    ai.model = 'gemini-3.6-flash'
  }
}

const keyStatusType = computed(() => {
  if (ai.key_invalid) return 'danger'
  if (ai.key_source === 'console') return 'success'
  if (ai.key_source === 'env') return 'info'
  return 'warning'
})

const keyStatusLabel = computed(() => {
  if (ai.key_invalid && ai.key_source !== 'console') return t('console.settings.ai.keyInvalid')
  return t(`console.settings.ai.keySource.${ai.key_source}`)
})

function showError(error) {
  ElMessage.error(error?.message || t('common.error'))
}

function parseOffsets(text) {
  return String(text || '')
    .split(/[,，\s]+/)
    .filter(Boolean)
    .map((value) => Number(value))
}

function applyReminder(data) {
  Object.assign(reminder, data)
  deliveryOffsetsText.value = data.delivery_offsets.join(', ')
  milestoneOffsetsText.value = data.milestone_offsets.join(', ')
}

async function loadReminder() {
  reminderLoading.value = true
  try {
    applyReminder((await consoleReminderSettingApi()).data)
  } catch (error) {
    showError(error)
  } finally {
    reminderLoading.value = false
  }
}

async function saveReminder() {
  const deliveryOffsets = parseOffsets(deliveryOffsetsText.value)
  const milestoneOffsets = parseOffsets(milestoneOffsetsText.value)
  if ([...deliveryOffsets, ...milestoneOffsets].some((value) => !Number.isInteger(value))) {
    ElMessage.warning(t('console.settings.reminder.offsetsInvalid'))
    return
  }
  saving.value = 'reminder'
  try {
    const res = await consoleReminderSettingUpdateApi({
      ...reminder,
      delivery_offsets: deliveryOffsets,
      milestone_offsets: milestoneOffsets,
    })
    applyReminder(res.data)
    ElMessage.success(t('console.settings.saved'))
  } catch (error) {
    showError(error)
  } finally {
    saving.value = ''
  }
}

async function loadCompany() {
  companyLoading.value = true
  try {
    Object.assign(company, (await consoleCompanyProfileApi()).data)
  } catch (error) {
    showError(error)
  } finally {
    companyLoading.value = false
  }
}

async function saveCompany() {
  if (!company.name.trim()) {
    ElMessage.warning(t('console.settings.company.nameRequired'))
    return
  }
  saving.value = 'company'
  try {
    const { name, address, contact, phone } = company
    Object.assign(company, (await consoleCompanyProfileUpdateApi({ name, address, contact, phone })).data)
    ElMessage.success(t('console.settings.saved'))
  } catch (error) {
    showError(error)
  } finally {
    saving.value = ''
  }
}

async function loadFreight() {
  freightLoading.value = true
  try {
    freightRates.value = (await consoleFreightRateListApi()).data
  } catch (error) {
    showError(error)
  } finally {
    freightLoading.value = false
  }
}

function openFreight(row) {
  Object.assign(freightForm, {
    id: row?.id ?? null,
    payment_type: row?.payment_type ?? 'collect',
    weight_from: Number(row?.weight_from ?? 0),
    weight_to: Number(row?.weight_to ?? 0),
    amount: Number(row?.amount ?? 0),
    currency: row?.currency ?? 'KRW',
  })
  freightDialog.value = true
}

async function saveFreight() {
  saving.value = 'freight'
  const { id, ...payload } = freightForm
  try {
    if (id) await consoleFreightRateUpdateApi(id, payload)
    else await consoleFreightRateCreateApi({ ...payload, transport_mode: 'air' })
    freightDialog.value = false
    ElMessage.success(t('console.settings.saved'))
    await loadFreight()
  } catch (error) {
    const fieldErrors = error?.errors ? Object.values(error.errors).flat().join('；') : ''
    ElMessage.error(fieldErrors || error?.message || t('common.error'))
  } finally {
    saving.value = ''
  }
}

async function removeFreight(row) {
  try {
    await ElMessageBox.confirm(t('console.settings.freight.deleteConfirm'), t('common.delete'), {
      type: 'warning',
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  try {
    await consoleFreightRateDeleteApi(row.id)
    await loadFreight()
  } catch (error) {
    showError(error)
  }
}

async function syncHolidays() {
  saving.value = 'holiday'
  try {
    await holidaySyncApi(holidayYear.value)
    ElMessage.success(t('console.settings.holiday.done'))
  } catch (error) {
    showError(error)
  } finally {
    saving.value = ''
  }
}

async function loadAi() {
  aiLoading.value = true
  try {
    Object.assign(ai, (await consoleAiSettingApi()).data)
  } catch (error) {
    showError(error)
  } finally {
    aiLoading.value = false
  }
}

async function submitAi(extra = {}) {
  saving.value = 'ai'
  try {
    const res = await consoleAiSettingUpdateApi({
      provider: ai.provider,
      model: ai.model,
      weekly_report_enabled: ai.weekly_report_enabled,
      weekly_report_weekday: ai.weekly_report_weekday,
      api_key: apiKeyInput.value.trim(),
      ...extra,
    })
    Object.assign(ai, res.data)
    apiKeyInput.value = ''
    ElMessage.success(t('console.settings.saved'))
  } catch (error) {
    showError(error)
  } finally {
    saving.value = ''
  }
}

function saveAi() {
  submitAi()
}

async function clearApiKey() {
  try {
    await ElMessageBox.confirm(t('console.settings.ai.clearKeyConfirm'), t('console.settings.ai.clearKey'), {
      type: 'warning',
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  apiKeyInput.value = ''
  submitAi({ clear_api_key: true })
}

onMounted(() => {
  loadReminder()
  loadCompany()
  loadFreight()
  loadAi()
})
</script>

<style scoped>
.settings-form {
  max-width: 720px;
}
.hint {
  margin: 0 0 16px;
  font-size: 13px;
}
.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.field-tip {
  margin-left: 10px;
  font-size: 12px;
  color: var(--erp-muted);
}
.inline-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.key-block {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}
.key-status {
  display: flex;
  align-items: center;
  gap: 8px;
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 13px;
}
</style>
