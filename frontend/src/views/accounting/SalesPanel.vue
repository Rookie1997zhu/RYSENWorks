<template>
  <div class="sales" v-loading="loading">
    <div class="panel">
      <h3>{{ t('accounting.sales.title') }}</h3>
      <el-form label-position="top" @submit.prevent>
        <el-form-item :label="t('accounting.sales.amount')">
          <el-input v-model="form.sales_amount" inputmode="decimal" />
        </el-form-item>
        <el-form-item :label="t('accounting.sales.cost')">
          <el-input v-model="form.sales_cost" inputmode="decimal" />
        </el-form-item>
        <el-form-item :label="t('accounting.sales.note')">
          <el-input v-model="form.note" type="textarea" :rows="3" maxlength="2000" />
        </el-form-item>
      </el-form>
      <p class="muted small">{{ t('accounting.sales.hint') }}</p>
      <el-button type="primary" :loading="saving" :disabled="!ready" @click="save">{{ t('common.save') }}</el-button>
      <h4>{{ t('accounting.sales.attachments') }}</h4>
      <AttachmentBox owner-type="sales" :owner-id="recordId" />
    </div>

    <div class="panel ref">
      <h3>{{ t('accounting.sales.reference') }}</h3>
      <dl>
        <dt>{{ t('accounting.sales.orderAmount') }}</dt>
        <dd>{{ formatMoney(reference?.order_amount) }}</dd>
        <dt>{{ t('accounting.sales.received') }}</dt>
        <dd>{{ formatMoney(reference?.received) }}</dd>
        <dt>{{ t('accounting.sales.shipped') }}</dt>
        <dd>{{ reference ? reference.shipped_qty.toLocaleString() : '—' }}</dd>
        <dt>{{ t('accounting.sales.margin') }}</dt>
        <dd>{{ margin }}</dd>
      </dl>
      <p class="muted small">{{ t('accounting.auto') }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { salesApi, salesSaveApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import { errorText, formatMoney } from './money'

const props = defineProps({ year: { type: Number, required: true }, month: { type: Number, required: true } })
const emit = defineEmits(['changed'])
const { t } = useI18n()

const form = reactive({ sales_amount: '', sales_cost: '', note: '' })
const recordId = ref(null)
const reference = ref(null)
const loading = ref(false)
const saving = ref(false)
const ready = ref(false)
let saved = JSON.stringify(form)

const margin = computed(() => {
  const v = reference.value?.gross_margin
  return v == null ? '—' : `${(Number(v) * 100).toFixed(1)}%`
})

async function load() {
  loading.value = true
  try {
    const data = (await salesApi(props.year, props.month)).data
    recordId.value = data.record?.id ?? null
    reference.value = data.reference
    Object.assign(form, {
      sales_amount: data.record?.sales_amount ?? '',
      sales_cost: data.record?.sales_cost ?? '',
      note: data.record?.note ?? '',
    })
    saved = JSON.stringify(form)
    ready.value = true
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
load()

async function save() {
  saving.value = true
  try {
    await salesSaveApi(props.year, props.month, {
      sales_amount: form.sales_amount || '0',
      sales_cost: form.sales_cost || '0',
      note: form.note,
    })
    await load()
    emit('changed')
    ElMessage.success(t('accounting.saved'))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    saving.value = false
  }
}

async function guard() {
  if (JSON.stringify(form) === saved) return true
  try {
    await ElMessageBox.confirm(t('accounting.sales.leaveConfirm'), { type: 'warning' })
    return true
  } catch {
    return false
  }
}
onBeforeRouteLeave(guard)
onBeforeRouteUpdate(guard)
</script>

<style scoped>
.sales { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: 14px; align-items: start; }
@media (max-width: 860px) { .sales { grid-template-columns: minmax(0, 1fr); } }
h3 { margin: 0 0 12px; font-size: 16px; }
h4 { margin: 18px 0 8px; }
.small { font-size: 12px; }
dl { margin: 0; }
dt { font-size: 12px; color: var(--erp-muted); }
dd { margin: 4px 0 14px; font-size: 22px; font-weight: 800; color: #2a5f9f; font-variant-numeric: tabular-nums; }
</style>
