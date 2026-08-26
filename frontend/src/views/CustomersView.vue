<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ t('customers.title') }}</h2>
      <el-button type="primary" @click="openCreate">{{ t('customers.create') }}</el-button>
    </div>
    <div class="panel">
      <div class="table-scroll">
        <el-table :data="customers" v-loading="loading">
          <el-table-column prop="name" :label="t('customers.name')" min-width="160" />
          <el-table-column prop="address" :label="t('customers.address')" min-width="180" />
          <el-table-column prop="postal_code" :label="t('customers.postalCode')" width="120" />
          <el-table-column prop="phone" :label="t('customers.phone')" width="140" />
          <el-table-column prop="contact" :label="t('customers.contact')" width="120" />
          <el-table-column :label="t('common.actions')" min-width="160" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="openEdit(row)">{{ t('customers.edit') }}</el-button>
              <el-button size="small" type="danger" @click="removeCustomer(row)">{{ t('customers.delete') }}</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? t('customers.edit') : t('customers.create')"
      class="responsive-dialog"
      width="520px"
    >
      <el-form class="responsive-form" label-width="100px">
        <el-form-item :label="t('customers.name')" required>
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item :label="t('customers.address')">
          <el-input v-model="form.address" />
        </el-form-item>
        <el-form-item :label="t('customers.postalCode')">
          <el-input v-model="form.postal_code" />
        </el-form-item>
        <el-form-item :label="t('customers.phone')">
          <el-input v-model="form.phone" />
        </el-form-item>
        <el-form-item :label="t('customers.contact')">
          <el-input v-model="form.contact" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">{{ t('common.confirm') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  customerCreateApi,
  customerDeleteApi,
  customerListApi,
  customerUpdateApi,
} from '@/api'

const { t } = useI18n()
const customers = ref([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editingId = ref(null)
const form = reactive({
  name: '',
  address: '',
  postal_code: '',
  phone: '',
  contact: '',
})

function formatApiError(e) {
  if (!e) return 'error'
  const errors = e.errors
  if (errors && typeof errors === 'object' && !Array.isArray(errors)) {
    const parts = Object.entries(errors).flatMap(([key, val]) => {
      if (key === 'detail') return []
      const msgs = Array.isArray(val) ? val : [val]
      return msgs.map((m) => String(m))
    })
    if (parts.length) return parts.join('；')
  }
  return e.message || 'error'
}

async function load() {
  loading.value = true
  try {
    const res = await customerListApi({ page_size: 100 })
    customers.value = res.data.items || res.data
  } catch (e) {
    ElMessage.error(formatApiError(e))
  } finally {
    loading.value = false
  }
}

function resetForm() {
  form.name = ''
  form.address = ''
  form.postal_code = ''
  form.phone = ''
  form.contact = ''
}

function openCreate() {
  editingId.value = null
  resetForm()
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.name = row.name || ''
  form.address = row.address || ''
  form.postal_code = row.postal_code || ''
  form.phone = row.phone || ''
  form.contact = row.contact || ''
  dialogVisible.value = true
}

async function submitForm() {
  if (!form.name.trim()) {
    ElMessage.warning(t('customers.nameRequired'))
    return
  }
  const payload = {
    name: form.name.trim(),
    address: form.address.trim(),
    postal_code: form.postal_code.trim(),
    phone: form.phone.trim(),
    contact: form.contact.trim(),
  }
  // #region agent log
  fetch('http://127.0.0.1:7461/ingest/a13b8ccf-aae6-47c1-b672-4893a9423b3d',{method:'POST',headers:{'Content-Type':'application/json','X-Debug-Session-Id':'f45366'},body:JSON.stringify({sessionId:'f45366',runId:'pre-fix',hypothesisId:'C',location:'CustomersView.vue:submitForm',message:'customer submit start',data:{editingId:editingId.value,nameLen:(payload.name||'').length,hasAddress:Boolean(payload.address),host:location.host,href:location.href},timestamp:Date.now()})}).catch(()=>{})
  // #endregion
  saving.value = true
  try {
    if (editingId.value) {
      await customerUpdateApi(editingId.value, payload)
    } else {
      await customerCreateApi(payload)
    }
    // #region agent log
    fetch('http://127.0.0.1:7461/ingest/a13b8ccf-aae6-47c1-b672-4893a9423b3d',{method:'POST',headers:{'Content-Type':'application/json','X-Debug-Session-Id':'f45366'},body:JSON.stringify({sessionId:'f45366',runId:'pre-fix',hypothesisId:'A',location:'CustomersView.vue:submitForm',message:'customer submit success',data:{editingId:editingId.value},timestamp:Date.now()})}).catch(()=>{})
    // #endregion
    ElMessage.success('OK')
    dialogVisible.value = false
    await load()
  } catch (e) {
    // #region agent log
    fetch('http://127.0.0.1:7461/ingest/a13b8ccf-aae6-47c1-b672-4893a9423b3d',{method:'POST',headers:{'Content-Type':'application/json','X-Debug-Session-Id':'f45366'},body:JSON.stringify({sessionId:'f45366',runId:'pre-fix',hypothesisId:'A',location:'CustomersView.vue:submitForm',message:'customer submit failed',data:{code:e?.code,message:e?.message,errors:e?.errors,rawType:typeof e},timestamp:Date.now()})}).catch(()=>{})
    // #endregion
    ElMessage.error(formatApiError(e))
  } finally {
    saving.value = false
  }
}

async function removeCustomer(row) {
  try {
    await ElMessageBox.confirm(row.name, t('customers.delete'))
    await customerDeleteApi(row.id)
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(formatApiError(e))
  }
}

onMounted(load)
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
</style>
