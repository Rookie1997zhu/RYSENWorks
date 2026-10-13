<template>
  <section class="production-report panel-inner">
    <div class="section-head">
      <h3>{{ t('order.productionReport.title') }}</h3>
      <div class="head-actions">
        <el-button
          v-if="canWrite"
          size="small"
          plain
          :loading="downloading"
          @click="downloadTemplate"
        >
          {{ t('order.productionReport.downloadTemplate') }}
        </el-button>
        <el-button v-if="canWrite" size="small" type="primary" @click="openCreate">
          {{ t('order.productionReport.add') }}
        </el-button>
      </div>
    </div>

    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>
    <EmptyState v-else-if="!rows.length" :text="t('order.productionReport.empty')" />
    <el-table v-else :data="rows" size="small" class="report-table">
      <el-table-column prop="work_date" :label="t('order.productionReport.workDate')" width="130" />
      <el-table-column :label="t('order.productionReport.completedQty')" width="110">
        <template #default="{ row }">{{ row.completed_qty }}</template>
      </el-table-column>
      <el-table-column :label="t('order.productionReport.defectQty')" width="110">
        <template #default="{ row }">{{ row.defect_qty }}</template>
      </el-table-column>
      <el-table-column :label="t('order.productionReport.defectRate')" width="110">
        <template #default="{ row }">{{ formatRate(row.defect_rate) }}</template>
      </el-table-column>
      <el-table-column prop="remark" :label="t('order.productionReport.remark')" min-width="160" show-overflow-tooltip />
      <el-table-column v-if="canWrite" :label="t('common.actions')" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">{{ t('common.edit') }}</el-button>
          <el-button link type="danger" size="small" @click="removeRow(row)">{{ t('common.delete') }}</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? t('order.productionReport.edit') : t('order.productionReport.add')"
      width="480px"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-form-item :label="t('order.productionReport.workDate')" prop="work_date">
          <el-date-picker
            v-model="form.work_date"
            type="date"
            value-format="YYYY-MM-DD"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item :label="t('order.productionReport.completedQty')" prop="completed_qty">
          <el-input-number v-model="form.completed_qty" :min="0" controls-position="right" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('order.productionReport.defectQty')" prop="defect_qty">
          <el-input-number v-model="form.defect_qty" :min="0" controls-position="right" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('order.productionReport.defectRate')">
          <span>{{ formatRate(previewRate) }}</span>
        </el-form-item>
        <el-form-item :label="t('order.productionReport.remark')" prop="remark">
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
  orderProductionReportCreateApi,
  orderProductionReportDeleteApi,
  orderProductionReportListApi,
  orderProductionReportUpdateApi,
  productionDefectReportTemplateApi,
} from '@/api'
import EmptyState from '@/components/EmptyState.vue'
import { useAuthStore } from '@/stores/auth'

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})

const { t } = useI18n()
const auth = useAuthStore()
const canWrite = computed(() => auth.isAdmin || auth.isProduction)

const rows = ref([])
const loading = ref(false)
const downloading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const formRef = ref(null)
const form = reactive({
  work_date: '',
  completed_qty: 0,
  defect_qty: 0,
  remark: '',
})

const previewRate = computed(() => {
  const completed = Number(form.completed_qty) || 0
  const defect = Number(form.defect_qty) || 0
  if (completed <= 0) return null
  return defect / completed
})

const rules = {
  work_date: [{ required: true, message: () => t('order.productionReport.workDateRequired'), trigger: 'change' }],
  completed_qty: [{ required: true, message: () => t('order.productionReport.qtyRequired'), trigger: 'change' }],
  defect_qty: [
    { required: true, message: () => t('order.productionReport.qtyRequired'), trigger: 'change' },
    {
      validator: (_rule, value, callback) => {
        const completed = Number(form.completed_qty) || 0
        const defect = Number(value) || 0
        if (defect > completed) {
          callback(new Error(t('order.productionReport.defectTooLarge')))
          return
        }
        if (completed === 0 && defect > 0) {
          callback(new Error(t('order.productionReport.defectNeedCompleted')))
          return
        }
        callback()
      },
      trigger: 'change',
    },
  ],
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

async function load() {
  loading.value = true
  try {
    const res = await orderProductionReportListApi(props.orderId)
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
  form.completed_qty = 0
  form.defect_qty = 0
  form.remark = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.work_date = row.work_date
  form.completed_qty = row.completed_qty
  form.defect_qty = row.defect_qty
  form.remark = row.remark || ''
  dialogVisible.value = true
}

async function save() {
  try {
    await formRef.value?.validate()
  } catch {
    return
  }
  saving.value = true
  const payload = {
    work_date: form.work_date,
    completed_qty: Number(form.completed_qty) || 0,
    defect_qty: Number(form.defect_qty) || 0,
    remark: form.remark || '',
  }
  try {
    if (editingId.value) {
      await orderProductionReportUpdateApi(props.orderId, editingId.value, payload)
      ElMessage.success(t('order.productionReport.updateSuccess'))
    } else {
      await orderProductionReportCreateApi(props.orderId, payload)
      ElMessage.success(t('order.productionReport.createSuccess'))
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
    await ElMessageBox.confirm(t('order.productionReport.deleteConfirm'), t('common.confirm'))
  } catch {
    return
  }
  try {
    await orderProductionReportDeleteApi(props.orderId, row.id)
    ElMessage.success(t('order.productionReport.deleteSuccess'))
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

async function downloadTemplate() {
  downloading.value = true
  try {
    const blob = await productionDefectReportTemplateApi()
    saveBlob(blob, 'RYSEN_不良改善报告.docx')
  } catch (e) {
    ElMessage.error(e?.message || t('common.downloadFailed'))
  } finally {
    downloading.value = false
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
</style>
