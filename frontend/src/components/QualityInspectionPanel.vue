<template>
  <section class="quality-inspection panel-inner">
    <div class="section-head">
      <h3>{{ t('order.qualityInspection.title') }}</h3>
      <div class="head-actions">
        <el-button v-if="canWrite" size="small" type="primary" @click="openCreate">
          {{ t('order.qualityInspection.add') }}
        </el-button>
      </div>
    </div>

    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>
    <EmptyState v-else-if="!rows.length" :text="t('order.qualityInspection.empty')" />
    <el-table v-else :data="rows" size="small" class="report-table">
      <el-table-column prop="work_date" :label="t('order.qualityInspection.workDate')" width="130" />
      <el-table-column :label="t('order.qualityInspection.kind')" width="110">
        <template #default="{ row }">{{ kindLabel(row.kind) }}</template>
      </el-table-column>
      <el-table-column :label="t('order.qualityInspection.partName')" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">{{ row.kind === 'incoming' ? row.part_name : '—' }}</template>
      </el-table-column>
      <el-table-column :label="t('order.qualityInspection.totalQty')" width="110">
        <template #default="{ row }">{{ row.inspected_qty ?? '—' }}</template>
      </el-table-column>
      <el-table-column :label="t('order.qualityInspection.defectQty')" width="110">
        <template #default="{ row }">{{ row.defect_qty }}</template>
      </el-table-column>
      <el-table-column :label="t('order.qualityInspection.defectRate')" width="110">
        <template #default="{ row }">{{ formatRate(row.defect_rate) }}</template>
      </el-table-column>
      <el-table-column prop="remark" :label="t('order.qualityInspection.remark')" min-width="160" show-overflow-tooltip />
      <el-table-column v-if="canWrite" :label="t('common.actions')" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">{{ t('common.edit') }}</el-button>
          <el-button link type="danger" size="small" @click="removeRow(row)">{{ t('common.delete') }}</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? t('order.qualityInspection.edit') : t('order.qualityInspection.add')"
      width="480px"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-form-item :label="t('order.qualityInspection.workDate')" prop="work_date">
          <el-date-picker
            v-model="form.work_date"
            type="date"
            value-format="YYYY-MM-DD"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item :label="t('order.qualityInspection.kind')" prop="kind">
          <el-select v-model="form.kind" style="width: 100%" @change="onKindChange">
            <el-option value="incoming" :label="t('order.qualityInspection.kindIncoming')" />
            <el-option value="finished" :label="t('order.qualityInspection.kindFinished')" />
          </el-select>
        </el-form-item>
        <el-form-item
          v-if="form.kind === 'incoming'"
          :label="t('order.qualityInspection.partName')"
          prop="part_name"
        >
          <el-input v-model="form.part_name" maxlength="200" />
        </el-form-item>
        <el-form-item :label="qtyLabel" prop="inspected_qty">
          <el-input-number v-model="form.inspected_qty" :min="0" controls-position="right" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('order.qualityInspection.defectQty')" prop="defect_qty">
          <el-input-number v-model="form.defect_qty" :min="0" controls-position="right" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('order.qualityInspection.defectRate')">
          <span>{{ formatRate(previewRate) }}</span>
        </el-form-item>
        <el-form-item :label="t('order.qualityInspection.remark')" prop="remark">
          <el-input v-model="form.remark" type="textarea" :rows="2" maxlength="2000" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="save">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  orderQualityInspectionCreateApi,
  orderQualityInspectionDeleteApi,
  orderQualityInspectionListApi,
  orderQualityInspectionUpdateApi,
} from '@/api'
import EmptyState from '@/components/EmptyState.vue'
import { useAuthStore } from '@/stores/auth'

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})
const emit = defineEmits(['changed'])

const { t } = useI18n()
const auth = useAuthStore()
const canWrite = computed(() => auth.isAdmin || auth.isProduction)

const rows = ref([])
const loading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const formRef = ref(null)
const form = reactive({
  work_date: '',
  kind: 'incoming',
  part_name: '',
  inspected_qty: 0,
  defect_qty: 0,
  remark: '',
})

const qtyLabel = computed(() => t('order.qualityInspection.totalQty'))

const previewRate = computed(() => {
  const inspected = Number(form.inspected_qty) || 0
  const defect = Number(form.defect_qty) || 0
  if (inspected <= 0) return null
  return defect / inspected
})

const rules = {
  work_date: [{ required: true, message: () => t('order.qualityInspection.workDateRequired'), trigger: 'change' }],
  kind: [{ required: true, message: () => t('order.qualityInspection.kindRequired'), trigger: 'change' }],
  part_name: [
    {
      validator: (_rule, value, callback) => {
        if (form.kind === 'incoming' && !String(value || '').trim()) {
          callback(new Error(t('order.qualityInspection.partNameRequired')))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
  inspected_qty: [
    {
      validator: (_rule, value, callback) => {
        if (value === null || value === undefined || value === '') {
          callback(new Error(t('order.qualityInspection.qtyRequired')))
          return
        }
        callback()
      },
      trigger: 'change',
    },
  ],
  defect_qty: [
    { required: true, message: () => t('order.qualityInspection.qtyRequired'), trigger: 'change' },
    {
      validator: (_rule, value, callback) => {
        const inspected = Number(form.inspected_qty) || 0
        const defect = Number(value) || 0
        if (defect > inspected) {
          callback(new Error(t('order.qualityInspection.defectTooLarge')))
          return
        }
        if (inspected === 0 && defect > 0) {
          callback(new Error(t('order.qualityInspection.defectNeedInspected')))
          return
        }
        callback()
      },
      trigger: 'change',
    },
  ],
}

function kindLabel(kind) {
  if (kind === 'incoming') return t('order.qualityInspection.kindIncoming')
  if (kind === 'finished') return t('order.qualityInspection.kindFinished')
  return kind || '—'
}

function formatRate(rate) {
  if (rate === null || rate === undefined || rate === '') return '—'
  const number = Number(rate)
  if (!Number.isFinite(number)) return '—'
  return `${(number * 100).toFixed(2)}%`
}

function todayIso() {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function onKindChange() {
  if (form.kind !== 'incoming') form.part_name = ''
}

async function load() {
  loading.value = true
  try {
    const res = await orderQualityInspectionListApi(props.orderId)
    rows.value = res.data || []
  } catch (e) {
    rows.value = []
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingId.value = null
  form.work_date = todayIso()
  form.kind = 'incoming'
  form.part_name = ''
  form.inspected_qty = 0
  form.defect_qty = 0
  form.remark = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.work_date = row.work_date
  form.kind = row.kind
  form.part_name = row.part_name || ''
  form.inspected_qty = row.inspected_qty ?? 0
  form.defect_qty = row.defect_qty
  form.remark = row.remark || ''
  dialogVisible.value = true
}

function buildPayload() {
  const payload = {
    work_date: form.work_date,
    kind: form.kind,
    defect_qty: Number(form.defect_qty) || 0,
    remark: form.remark || '',
  }
  payload.inspected_qty = Number(form.inspected_qty) || 0
  if (form.kind === 'incoming') payload.part_name = String(form.part_name || '').trim()
  return payload
}

async function save() {
  try {
    await formRef.value?.validate()
  } catch {
    return
  }
  saving.value = true
  const payload = buildPayload()
  try {
    if (editingId.value) {
      await orderQualityInspectionUpdateApi(props.orderId, editingId.value, payload)
      ElMessage.success(t('order.qualityInspection.updateSuccess'))
    } else {
      await orderQualityInspectionCreateApi(props.orderId, payload)
      ElMessage.success(t('order.qualityInspection.createSuccess'))
      emit('changed')
    }
    dialogVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    saving.value = false
  }
}

async function removeRow(row) {
  try {
    await ElMessageBox.confirm(t('order.qualityInspection.deleteConfirm'), t('common.confirm'))
  } catch {
    return
  }
  try {
    await orderQualityInspectionDeleteApi(props.orderId, row.id)
    ElMessage.success(t('order.qualityInspection.deleteSuccess'))
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

watch(
  () => props.orderId,
  () => {
    load()
  },
)

onMounted(load)
</script>

<style scoped>
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.section-head h3 {
  margin: 0;
  font-size: 15px;
}
.head-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.report-table {
  width: 100%;
}
.quality-inspection {
  margin-top: 8px;
}
</style>
