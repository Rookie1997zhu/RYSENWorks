<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ t('users.title') }}</h2>
      <el-button type="primary" @click="openCreate">{{ t('users.create') }}</el-button>
    </div>
    <div class="panel">
      <div class="table-scroll">
        <el-table :data="users" v-loading="loading">
          <el-table-column prop="username" :label="t('users.username')" min-width="120" />
          <el-table-column prop="first_name" :label="t('users.name')" min-width="100" />
          <el-table-column :label="t('users.role')" width="120">
            <template #default="{ row }">{{ t(`roles.${row.role}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('users.customer')" min-width="120">
            <template #default="{ row }">{{ row.customer_name || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('users.status')" width="100">
            <template #default="{ row }">
              {{ row.is_active ? t('common.active') : t('common.inactive') }}
            </template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" min-width="220" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="toggleActive(row)">
                {{ row.is_active ? t('common.inactive') : t('common.active') }}
              </el-button>
              <el-button size="small" @click="openReset(row)">{{ t('users.resetPassword') }}</el-button>
              <el-select
                v-model="row.role"
                size="small"
                style="width: 110px; margin-left: 8px"
                @change="(val) => changeRole(row, val)"
              >
                <el-option v-for="r in roles" :key="r" :label="t(`roles.${r}`)" :value="r" />
              </el-select>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>

    <el-dialog v-model="createVisible" :title="t('users.create')" class="responsive-dialog" width="440px">
      <el-form class="responsive-form" label-width="90px">
        <el-form-item :label="t('users.username')">
          <el-input v-model="form.username" />
        </el-form-item>
        <el-form-item :label="t('users.password')">
          <el-input v-model="form.password" type="password" show-password />
        </el-form-item>
        <el-form-item :label="t('users.name')">
          <el-input v-model="form.first_name" />
        </el-form-item>
        <el-form-item :label="t('users.role')">
          <el-select v-model="form.role" style="width: 100%">
            <el-option v-for="r in roles" :key="r" :label="t(`roles.${r}`)" :value="r" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.role === 'customer'" :label="t('users.customer')">
          <el-select
            v-model="form.customer"
            filterable
            clearable
            :placeholder="t('users.customerPlaceholder')"
            style="width: 100%"
          >
            <el-option
              v-for="c in customers"
              :key="c.id"
              :label="c.name"
              :value="c.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="createUser">{{ t('common.create') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resetVisible" :title="t('users.resetPassword')" class="responsive-dialog" width="400px">
      <el-form class="responsive-form" label-width="90px">
        <el-form-item :label="t('users.newPassword')">
          <el-input v-model="resetPassword" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="confirmReset">{{ t('common.confirm') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { customerListApi, userCreateApi, userListApi, userResetPasswordApi, userUpdateApi } from '@/api'

const { t } = useI18n()
const roles = ['admin', 'purchase', 'warehouse', 'production', 'customer']
const users = ref([])
const customers = ref([])
const loading = ref(false)
const saving = ref(false)
const createVisible = ref(false)
const resetVisible = ref(false)
const resetTarget = ref(null)
const resetPassword = ref('')
const form = reactive({
  username: '',
  password: '',
  first_name: '',
  role: 'purchase',
  customer: null,
  is_active: true,
})

async function loadCustomers() {
  try {
    const res = await customerListApi({ page_size: 500 })
    customers.value = res.data.items || res.data || []
  } catch {
    customers.value = []
  }
}

async function load() {
  loading.value = true
  try {
    const res = await userListApi({ page_size: 100 })
    users.value = res.data.items || res.data
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  form.username = ''
  form.password = ''
  form.first_name = ''
  form.role = 'purchase'
  form.customer = null
  createVisible.value = true
}

async function createUser() {
  if (form.role === 'customer' && !form.customer) {
    ElMessage.warning(t('users.customerRequired'))
    return
  }
  saving.value = true
  try {
    const payload = {
      username: form.username,
      password: form.password,
      first_name: form.first_name,
      role: form.role,
      is_active: form.is_active,
    }
    if (form.role === 'customer') {
      payload.customer = form.customer
    }
    await userCreateApi(payload)
    ElMessage.success('OK')
    createVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    saving.value = false
  }
}

async function toggleActive(row) {
  try {
    await userUpdateApi(row.id, { is_active: !row.is_active })
    await load()
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  }
}

async function changeRole(row, role) {
  try {
    const payload = { role }
    if (role === 'customer' && row.customer) {
      payload.customer = row.customer
    }
    await userUpdateApi(row.id, payload)
    await load()
  } catch (e) {
    ElMessage.error(e?.message || 'error')
    await load()
  }
}

function openReset(row) {
  resetTarget.value = row
  resetPassword.value = ''
  resetVisible.value = true
}

async function confirmReset() {
  try {
    await userResetPasswordApi(resetTarget.value.id, resetPassword.value)
    ElMessage.success('OK')
    resetVisible.value = false
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  }
}

onMounted(async () => {
  await Promise.all([load(), loadCustomers()])
})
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
