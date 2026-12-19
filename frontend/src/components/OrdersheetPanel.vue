<template>
  <DocumentEditorShell
    v-model="dialogVisible"
    :title="t('ordersheet.dialogTitle')"
    :default-open="['info']"
    kind="ordersheet"
    :before-leave="guard.beforeLeave"
  >
    <template #status>
      <el-tag :type="form.status === 'confirmed' ? 'success' : 'info'">{{ statusLabel(form.status) }}</el-tag>
    </template>
    <template #actions>
      <el-button v-if="canWrite" :loading="saving" @click="save('draft')">{{ t('ordersheet.saveDraft') }}</el-button>
      <el-button v-if="canWrite" :loading="saving" @click="save('confirmed')">
        {{ t('ordersheet.saveConfirm') }}
      </el-button>
      <el-button type="primary" :loading="orderDocuments?.exportingKind === 'ordersheet'" @click="exportExcel">
        {{ t('orderDocs.export') }}
      </el-button>
    </template>
    <template #info>
      <el-collapse-item name="info" :title="t('common.basicInfo')">
        <el-form label-position="top" class="os-form" @submit.prevent>
          <div class="doc-editor-fields">
            <el-form-item :label="t('ordersheet.customerDisplay')">
              <el-input v-model="form.customer_display" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('ordersheet.endCustomerDisplay')">
              <el-input v-model="form.end_customer_display" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('ordersheet.orderDate')">
              <el-date-picker
                v-model="form.order_date"
                type="date"
                value-format="YYYY-MM-DD"
                :disabled="!canWrite"
                style="width: 100%"
              />
            </el-form-item>
            <el-form-item :label="t('ordersheet.exportDate')">
              <el-date-picker
                v-model="form.export_date"
                type="date"
                value-format="YYYY-MM-DD"
                :disabled="!canWrite"
                style="width: 100%"
              />
            </el-form-item>
            <el-form-item :label="t('ordersheet.exportMethod')">
              <el-input v-model="form.export_method" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('ordersheet.note')">
              <el-input v-model="form.note" :disabled="!canWrite" />
            </el-form-item>
            <el-form-item :label="t('ordersheet.designIssue')" class="span-2">
              <el-input
                v-model="form.design_issue"
                type="textarea"
                :rows="2"
                :disabled="!canWrite"
              />
            </el-form-item>
          </div>
        </el-form>
      </el-collapse-item>
    </template>
    <template #toolbar>
      <h4>{{ t('ordersheet.items') }}</h4>
      <div v-if="canWrite" class="toolbar-actions">
        <el-button size="small" @click="addItemRow">{{ t('ordersheet.addItem') }}</el-button>
      </div>
      <p v-if="canWrite" class="sheet-hint">{{ t('sheet.hint') }}</p>
    </template>
    <template #table="{ tableHeight }">
      <DocumentItemsTable
        v-if="dialogVisible"
        ref="sheetRef"
        :height="tableHeight"
        :columns="sheetColumns"
        :items="form.items"
        :can-write="canWrite"
        :blank-item="blankItem"
        :recalc-row="recalcRow"
        :upload-image="uploadRowImage"
        :clear-image="clearRowImage"
        @items-change="onSheetItems"
      />
    </template>
  </DocumentEditorShell>
  <DocumentSmartImportDialog
    v-model="smartImportVisible"
    :order-id="orderId"
    target-kind="ordersheet"
    @confirmed="onSmartConfirmed"
    @open-pair="onOpenPair"
  />
</template>

<script setup>
import { computed, defineAsyncComponent, inject, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import DocumentEditorShell from '@/components/DocumentEditorShell.vue'
import DocumentItemsTable from '@/components/DocumentItemsTable.vue'
import {
  ordersheetCreateApi,
  ordersheetDeleteApi,
  ordersheetListApi,
  ordersheetUpdateApi,
  ordersheetUploadImageApi,
  orderDetailApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'

const DocumentSmartImportDialog = defineAsyncComponent(() => import('@/components/DocumentSmartImportDialog.vue'))

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})
const emit = defineEmits(['changed', 'open-pair'])

const { t } = useI18n()
const auth = useAuthStore()
const sharedOrderDetail = inject('orderDetail', null)
const orderDocuments = inject('orderDocuments', null)

const canWrite = computed(() => auth.can('ordersheet.edit'))
const canDelete = computed(() => auth.can('ordersheet.delete'))

const saving = ref(false)
const smartImportVisible = ref(false)
const sheets = ref([])
const sheet = ref(null)
const activeId = ref(null)
const dialogVisible = ref(false)
const sheetFullscreen = ref(false)
const sheetRef = ref(null)
let preserveSheetHistory = false

const form = reactive(blankForm())
const guard = useUnsavedGuard({
  t,
  canWrite,
  payload: () => buildPayload(),
  save: () => save(form.status),
  discard: () => applySheet(sheet.value),
})

function blankForm() {
  return {
    customer_display: '',
    end_customer_display: '',
    order_date: '',
    export_date: '',
    export_method: '',
    note: '',
    design_issue: '',
    status: 'draft',
    items: [],
  }
}

function blankItem(extra = {}) {
  return {
    id: null,
    description: '',
    model_no: '',
    quantity: '',
    spare_quantity: '',
    note_link: '',
    hs_code: '',
    picture_text: '',
    image_id: null,
    image_url: '',
    ...extra,
  }
}

function recalcRow() {}

function statusLabel(status) {
  return status === 'confirmed' ? t('ordersheet.confirmed') : t('ordersheet.draft')
}

const sheetColumns = computed(() => [
  {
    key: 'line_no',
    label: t('ordersheet.itemNo'),
    type: 'computed',
    width: 56,
    fixed: true,
    display: (_row, index) => index + 1,
  },
  { key: 'description', label: t('ordersheet.description'), type: 'text', width: 200, fixed: true },
  { key: 'image', label: t('ordersheet.picture'), type: 'image', width: 180 },
  { key: 'model_no', label: t('ordersheet.modelNo'), type: 'text', width: 140 },
  { key: 'quantity', label: t('ordersheet.quantity'), type: 'number', width: 100 },
  { key: 'spare_quantity', label: t('ordersheet.spareQuantity'), type: 'number', width: 100 },
  { key: 'note_link', label: t('ordersheet.noteLink'), type: 'text', minWidth: 140 },
  { key: 'hs_code', label: t('ordersheet.hsCode'), type: 'text', width: 130 },
])

function applySheet(data) {
  sheet.value = data
  activeId.value = data?.id || null
  Object.assign(form, blankForm(), {
    customer_display: data?.customer_display || '',
    end_customer_display: data?.end_customer_display || '',
    order_date: data?.order_date || '',
    export_date: data?.export_date || '',
    export_method: data?.export_method || '',
    note: data?.note || '',
    design_issue: data?.design_issue || '',
    status: data?.status || 'draft',
    items: (data?.items || []).map((it) =>
      blankItem({
        id: it.id,
        description: it.description || '',
        model_no: it.model_no || '',
        quantity: it.quantity == null ? '' : String(it.quantity),
        spare_quantity: it.spare_quantity == null ? '' : String(it.spare_quantity),
        note_link: it.note_link || '',
        hs_code: it.hs_code || '',
        picture_text: it.picture_text || '',
        image_id: it.image_id ?? null,
        image_url: it.image_url || '',
      }),
    ),
  })
  guard.mark()
}

function onSheetItems(items) {
  form.items = items
}

async function loadList() {
  try {
    const res = await ordersheetListApi(props.orderId)
    sheets.value = res.data || []
    const current =
      sheets.value.find((s) => s.id === activeId.value) || sheets.value[0] || null
    if (!preserveSheetHistory) applySheet(current)
    else if (current) {
      sheet.value = current
      activeId.value = current.id
    }
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.loadFailed'))
  }
}

async function deleteCurrentSheet() {
  const id = sheet.value?.id
  if (!id || !canDelete.value) return
  try {
    await ElMessageBox.confirm(t('ordersheet.deleteSheetConfirm'), t('ordersheet.deleteSheet'))
  } catch {
    return
  }
  try {
    await ordersheetDeleteApi(id)
    dialogVisible.value = false
    ElMessage.success(t('ordersheet.deleted'))
    activeId.value = null
    sheet.value = null
    applySheet(null)
    await loadList()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.saveFailed'))
  }
}

async function createBlank(source = 'none') {
  saving.value = true
  try {
    let customerDisplay = ''
    let endCustomerDisplay = ''
    let orderDate = ''
    let exportDate = ''
    try {
      const shared = sharedOrderDetail?.value
      const detail =
        shared && shared.id === props.orderId
          ? shared
          : (await orderDetailApi(props.orderId)).data
      const customerName =
        (detail?.customer_detail?.name_en || '').trim() ||
        (detail?.customer_detail?.name || '').trim()
      const endName =
        (detail?.end_customer_detail?.name_en || '').trim() ||
        (detail?.end_customer_detail?.name_ko || '').trim() ||
        (detail?.end_customer_detail?.name || '').trim()
      // Ordersheet 表头：客户与最终客户分列，不再拼成「客户(最终客户)」
      customerDisplay = customerName
      endCustomerDisplay = endName
      // DATE 取订单创建日期（非开始日期）
      orderDate = detail?.created_at ? String(detail.created_at).slice(0, 10) : ''
      exportDate = detail?.delivery_date || ''
    } catch {
      /* defaults left empty; backend fills */
    }
    const payload = {
      customer_display: customerDisplay,
      end_customer_display: endCustomerDisplay,
      order_date: orderDate || null,
      export_date: exportDate || null,
      status: 'draft',
      items: [],
      prefill_source: source,
    }
    const res = await ordersheetCreateApi(props.orderId, payload)
    ElMessage.success(t('ordersheet.created'))
    applySheet(res.data)
    await loadList()
    emit('changed')
    return true
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.saveFailed'))
    return false
  } finally {
    saving.value = false
  }
}

function buildPayload(status) {
  return {
    customer_display: form.customer_display || '',
    end_customer_display: form.end_customer_display || '',
    order_date: form.order_date || null,
    export_date: form.export_date || null,
    export_method: form.export_method || '',
    note: form.note || '',
    design_issue: form.design_issue || '',
    status: status || form.status || 'draft',
    items: form.items.map((row, idx) => ({
      id: row.id || undefined,
      line_no: idx + 1,
      description: row.description || '',
      model_no: row.model_no || '',
      quantity: row.quantity === '' || row.quantity == null ? '0' : String(row.quantity),
      spare_quantity:
        row.spare_quantity === '' || row.spare_quantity == null
          ? '0'
          : String(row.spare_quantity),
      note_link: row.note_link || '',
      hs_code: row.hs_code || '',
      picture_text: row.picture_text || '',
      image_id: row.image_id ?? null,
    })),
  }
}

async function save(status) {
  if (!sheet.value?.id) {
    await createBlank()
    if (!sheet.value?.id) return false
  }
  saving.value = true
  try {
    const res = await ordersheetUpdateApi(sheet.value.id, buildPayload(status))
    ElMessage.success(t('ordersheet.saved'))
    applySheet(res.data)
    await loadList()
    emit('changed')
    return true
  } catch (e) {
    ElMessage.error(e?.message || t('ordersheet.saveFailed'))
    return false
  } finally {
    saving.value = false
  }
}

function addItemRow() {
  if (sheetRef.value) sheetRef.value.appendRows([blankItem()])
  else form.items.push(blankItem())
}

async function ensureSheetId() {
  if (sheet.value?.id) return sheet.value.id
  const kept = form.items.slice()
  preserveSheetHistory = true
  try {
    await createBlank()
    if (sheet.value?.id) form.items.splice(0, form.items.length, ...kept)
    await sheetRef.value?.reload(form.items)
  } finally {
    preserveSheetHistory = false
  }
  return sheet.value?.id
}

async function uploadRowImage(row, file) {
  const id = await ensureSheetId()
  if (!id) throw new Error(t('ordersheet.saveFailed'))
  const res = await ordersheetUploadImageApi(id, file)
  row.image_id = res.data.id
  row.image_url = res.data.url
}

function clearRowImage(row) {
  row.image_id = null
  row.image_url = ''
}

// 先保存再导出，避免 Excel 里是旧内容
async function exportExcel() {
  if (!form.items.length) {
    ElMessage.warning(t('ordersheet.needItems'))
    return
  }
  if (!(await guard.saveChanges())) return
  await orderDocuments?.exportFile('ordersheet', sheet.value.id)
}

async function openEditById(id) {
  await loadList()
  const target =
    sheets.value.find((item) => item.id === id) || sheets.value[0] || null
  if (!target) return
  applySheet(target)
  dialogVisible.value = true
}

async function onSmartConfirmed(result) {
  await loadList()
  const created = sheets.value.find((item) => item.id === result.result_ordersheet)
  if (created) {
    applySheet(created)
    orderDocuments?.select('ordersheet', created.id)
  }
  dialogVisible.value = true
  emit('changed')
}

function onOpenPair(result) {
  emit('open-pair', result)
}

async function createFrom(source) {
  if (!(await createBlank(source))) return false
  dialogVisible.value = true
  return true
}

function openImport() {
  smartImportVisible.value = true
}

async function removeById(id) {
  await loadList()
  const target = sheets.value.find((item) => item.id === id)
  if (!target) return
  applySheet(target)
  await deleteCurrentSheet()
}

defineExpose({
  openEditById,
  createFrom,
  openImport,
  removeById,
})

watch(dialogVisible, (open) => {
  if (!open) sheetFullscreen.value = false
})
</script>

<style scoped>
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 16px;
}
.form-grid .span-2 {
  grid-column: span 2;
}
.toolbar-actions {
  display: flex;
  gap: 8px;
}
.sheet-hint {
  margin: 4px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.dialog-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
}
.footer-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
@media (max-width: 768px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
  .form-grid .span-2 {
    grid-column: auto;
  }
  .dialog-footer {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
