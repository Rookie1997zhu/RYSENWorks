<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ t('users.title') }}<small class="page-sub">{{ t('pageSub.users') }}</small></h2>
      <div class="header-tools">
        <SearchCapsule
          v-model="listSearch"
          :placeholder="t('common.search')"
          :button-label="t('common.search')"
          @search="onUserSearch"
        />
        <el-button type="primary" @click="openCreate">{{ t('users.create') }}</el-button>
      </div>
    </div>

    <div v-if="auth.isAdmin" class="panel permission-panel">
      <div class="permission-head">
        <h3>{{ t('users.featureMatrixTitle') }}</h3>
        <p class="muted">{{ t('users.featureMatrixHint') }}</p>
      </div>
      <el-radio-group v-model="featureRole" size="small" class="feature-role-tabs" @change="onFeatureRoleChange">
        <el-radio-button v-for="role in featureRoles" :key="role" :value="role">
          {{ t(`roles.${role}`) }}
        </el-radio-button>
      </el-radio-group>
      <div class="table-scroll">
        <el-table :data="featureRows" v-loading="featureLoading" border size="small">
          <el-table-column :label="t('users.featureModule')" min-width="140" fixed>
            <template #default="{ row }">{{ t(`users.featureModules.${row.module}`) }}</template>
          </el-table-column>
          <el-table-column
            v-for="action in featureActions"
            :key="action"
            :label="t(`users.featureActions.${action}`)"
            align="center"
            min-width="88"
          >
            <template #default="{ row }">
              <el-checkbox
                v-if="row.codes[action]"
                :model-value="featureCellValue(row.codes[action])"
                :disabled="featureCellLocked(row.codes[action])"
                @change="(val) => setFeatureCell(row.codes[action], val)"
              />
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <p v-if="featureDirty" class="muted feature-dirty">{{ t('users.featureMatrixDirty') }}</p>
      <div class="permission-actions">
        <el-button type="primary" :loading="featureSaving" @click="saveFeatureMatrix">
          {{ t('users.saveFeatureMatrix') }}
        </el-button>
      </div>
    </div>

    <div v-if="auth.isAdmin" class="panel permission-panel">
      <div class="permission-head">
        <h3>{{ t('users.fileViewMatrixTitle') }}</h3>
        <p class="muted">{{ t('users.fileViewMatrixHint') }}</p>
      </div>
      <div class="table-scroll">
        <el-table :data="matrixRows" v-loading="matrixLoading" border size="small">
          <el-table-column :label="t('users.role')" width="120" fixed>
            <template #default="{ row }">{{ t(`roles.${row.role}`) }}</template>
          </el-table-column>
          <el-table-column
            v-for="stage in fileStages"
            :key="stage"
            :label="t(`order.stages.${stage}`)"
            align="center"
            min-width="88"
          >
            <template #default="{ row }">
              <el-checkbox
                :model-value="cellValue(row.role, stage)"
                :disabled="isCellLocked(row.role, stage)"
                @change="(val) => setCellValue(row.role, stage, val)"
              />
            </template>
          </el-table-column>
        </el-table>
      </div>
      <div class="permission-actions">
        <el-button type="primary" :loading="matrixSaving" @click="saveMatrix">
          {{ t('users.saveFileViewMatrix') }}
        </el-button>
      </div>
    </div>

    <div class="panel">
      <div class="table-scroll">
        <el-table :data="users" v-loading="loading">
          <el-table-column prop="username" :label="t('users.username')" min-width="120" />
          <el-table-column :label="t('users.name')" min-width="140">
            <template #default="{ row }">
              <span>{{ row.first_name || '—' }}</span>
              <el-button size="small" link type="primary" @click="openNameEdit(row)">
                {{ t('common.edit') }}
              </el-button>
            </template>
          </el-table-column>
          <el-table-column :label="t('users.role')" width="120">
            <template #default="{ row }">{{ t(`roles.${row.role}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('users.hireDate')" width="150">
            <template #default="{ row }">
              <span>{{ row.hire_date || '—' }}</span>
              <el-button size="small" link type="primary" @click="openHireDate(row)">
                {{ t('common.edit') }}
              </el-button>
            </template>
          </el-table-column>
          <el-table-column :label="t('users.customer')" min-width="120">
            <template #default="{ row }">{{ row.customer_name || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('users.status')" width="100">
            <template #default="{ row }">
              {{ row.is_active ? t('common.active') : t('common.inactive') }}
            </template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" min-width="300" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="toggleActive(row)">
                {{ row.is_active ? t('common.inactive') : t('common.active') }}
              </el-button>
              <el-button size="small" @click="openReset(row)">{{ t('users.resetPassword') }}</el-button>
              <el-button
                v-if="row.id !== auth.user?.id"
                size="small"
                type="warning"
                plain
                @click="forceLogout(row)"
              >
                {{ t('users.forceLogout') }}
              </el-button>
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
      <div v-if="pagination.total_pages > 1" class="pager">
        <el-pagination
          background
          layout="prev, pager, next"
          :current-page="query.page"
          :page-size="query.page_size"
          :total="pagination.count"
          @current-change="onPageChange"
        />
      </div>
    </div>

    <el-dialog
      v-model="createVisible"
      :title="t('users.create')"
      class="responsive-dialog"
      width="440px"
      @closed="createFormRef?.clearValidate()"
    >
      <el-form
        ref="createFormRef"
        class="responsive-form"
        label-width="90px"
        :model="form"
        :rules="createFormRules"
        scroll-to-error
        @submit.prevent="createUser"
      >
        <el-form-item :label="t('users.username')" prop="username">
          <el-input v-model="form.username" />
        </el-form-item>
        <el-form-item :label="t('users.password')" prop="password">
          <el-input v-model="form.password" type="password" show-password />
        </el-form-item>
        <el-form-item :label="t('users.name')">
          <el-input v-model="form.first_name" />
        </el-form-item>
        <el-form-item :label="t('users.hireDate')">
          <el-date-picker v-model="form.hire_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('users.role')" prop="role">
          <el-select v-model="form.role" style="width: 100%" @change="onCreateRoleChange">
            <el-option v-for="r in roles" :key="r" :label="t(`roles.${r}`)" :value="r" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.role === 'customer'" :label="t('users.customer')" prop="customer">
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

    <el-dialog
      v-model="resetVisible"
      :title="t('users.resetPassword')"
      class="responsive-dialog"
      width="400px"
      @closed="resetFormRef?.clearValidate()"
    >
      <el-form
        ref="resetFormRef"
        class="responsive-form"
        label-width="90px"
        :model="resetForm"
        :rules="resetFormRules"
        scroll-to-error
        @submit.prevent="confirmReset"
      >
        <el-form-item :label="t('users.newPassword')" prop="password">
          <el-input v-model="resetForm.password" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="confirmReset">{{ t('common.confirm') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="hireVisible" :title="t('users.hireDate')" class="responsive-dialog" width="400px">
      <el-date-picker v-model="hireForm.hire_date" type="date" value-format="YYYY-MM-DD" clearable style="width: 100%" />
      <template #footer>
        <el-button @click="hireVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="hireSaving" @click="saveHireDate">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="nameVisible" :title="t('users.name')" class="responsive-dialog" width="400px">
      <el-input v-model="nameForm.first_name" :placeholder="t('users.name')" maxlength="150" clearable />
      <template #footer>
        <el-button @click="nameVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="nameSaving" @click="saveName">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  customerListApi,
  consoleRolePermissionListApi,
  consoleRolePermissionUpdateApi,
  stageFilePermissionListApi,
  stageFilePermissionUpdateApi,
  userCreateApi,
  userForceLogoutApi,
  userListApi,
  userResetPasswordApi,
  userUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import SearchCapsule from '@/components/SearchCapsule.vue'
import { useListQuerySync } from '@/composables/useListQuerySync'

const { t } = useI18n()
const auth = useAuthStore()
const { state: query } = useListQuerySync({
  keys: {
    q: { type: 'string', default: '' },
    page: { type: 'number', default: 1 },
    page_size: { type: 'number', default: 50 },
  },
})
const roles = ['admin', 'purchase', 'warehouse', 'production', 'customer']
const fileStages = ['order', 'purchase', 'warehouse', 'production', 'shipping']
const matrixRoles = ['purchase', 'warehouse', 'production', 'customer']
const featureRoles = ['purchase', 'warehouse', 'production']
const featureActions = ['view', 'create', 'edit', 'delete', 'import']
const featureModuleOrder = [
  'order',
  'order_meta',
  'attachment',
  'pi',
  'bom',
  'shipment',
  'customer',
  'inventory',
  'holiday',
  'arrival',
]
const users = ref([])
const customers = ref([])
const listSearch = ref(query.q || '')
const loading = ref(false)
const saving = ref(false)
const createVisible = ref(false)
const resetVisible = ref(false)
const resetTarget = ref(null)
const createFormRef = ref(null)
const resetFormRef = ref(null)
const matrixLoading = ref(false)
const matrixSaving = ref(false)
const matrixItems = ref([])
const matrixDraft = ref({})
const featureLoading = ref(false)
const featureSaving = ref(false)
const featureRole = ref('purchase')
const featurePayload = ref(null)
const featureDraft = ref({})
const featureDirty = ref(false)
const pagination = reactive({
  count: 0,
  total_pages: 1,
})
const form = reactive({
  username: '',
  password: '',
  first_name: '',
  role: 'purchase',
  customer: null,
  hire_date: '',
  is_active: true,
})
const hireVisible = ref(false)
const hireSaving = ref(false)
const hireTargetId = ref(null)
const hireForm = reactive({ hire_date: '' })
const nameVisible = ref(false)
const nameSaving = ref(false)
const nameTargetId = ref(null)
const nameForm = reactive({ first_name: '' })
const resetForm = reactive({
  password: '',
})

const createFormRules = computed(() => {
  const rules = {
    username: [
      {
        required: true,
        trigger: 'blur',
        validator: (_rule, value, callback) => {
          if (!String(value || '').trim()) callback(new Error(t('order.fillRequired')))
          else callback()
        },
      },
    ],
    password: [
      {
        required: true,
        trigger: 'blur',
        validator: (_rule, value, callback) => {
          if (!value) callback(new Error(t('order.fillRequired')))
          else callback()
        },
      },
    ],
    role: [{ required: true, message: t('order.fillRequired'), trigger: 'change' }],
  }
  if (form.role === 'customer') {
    rules.customer = [{ required: true, message: t('users.customerRequired'), trigger: 'change' }]
  }
  return rules
})

const resetFormRules = computed(() => ({
  password: [
    {
      required: true,
      trigger: 'blur',
      validator: (_rule, value, callback) => {
        if (!value) callback(new Error(t('order.fillRequired')))
        else callback()
      },
    },
  ],
}))

function onCreateRoleChange() {
  if (form.role !== 'customer') {
    form.customer = null
  }
  createFormRef.value?.clearValidate('customer')
}

const REQUIRED_STAGES = {
  purchase: ['purchase'],
  warehouse: ['warehouse', 'shipping'],
  production: ['production'],
}

const matrixRows = computed(() => matrixRoles.map((role) => ({ role })))

const featureRows = computed(() => {
  const roleBlock = (featurePayload.value?.roles || []).find((row) => row.role === featureRole.value)
  const cells = roleBlock?.cells || []
  return featureModuleOrder
    .map((module) => {
      const moduleCells = cells.filter((cell) => cell.module === module)
      if (!moduleCells.length) return null
      const codes = {}
      for (const cell of moduleCells) {
        const column = cell.action === 'review' || cell.action === 'manage' ? 'edit' : cell.action
        codes[column] = cell.code
      }
      return { module, codes }
    })
    .filter(Boolean)
})

function featureKey(code) {
  return `${featureRole.value}:${code}`
}

function featureCellMeta(code) {
  const roleBlock = (featurePayload.value?.roles || []).find((row) => row.role === featureRole.value)
  return (roleBlock?.cells || []).find((cell) => cell.code === code)
}

function featureCellValue(code) {
  if (!code) return false
  const key = featureKey(code)
  if (featureDraft.value[key] !== undefined) return featureDraft.value[key]
  return Boolean(featureCellMeta(code)?.allowed)
}

function featureCellLocked(code) {
  return Boolean(featureCellMeta(code)?.locked)
}

function setFeatureCell(code, val) {
  if (!code || featureCellLocked(code)) return
  const next = Boolean(val)
  featureDraft.value = { ...featureDraft.value, [featureKey(code)]: next }
  const depends = featurePayload.value?.dependencies || {}
  if (next && depends[code]) {
    setFeatureCell(depends[code], true)
  }
  if (!next) {
    for (const [child, parent] of Object.entries(depends)) {
      if (parent === code && featureCellValue(child)) {
        setFeatureCell(child, false)
      }
    }
  }
  featureDirty.value = true
}

function onFeatureRoleChange() {
  // keep drafts across role tabs so multi-role edits can be saved together
}

async function loadFeatureMatrix() {
  if (!auth.isAdmin) return
  featureLoading.value = true
  try {
    const res = await consoleRolePermissionListApi()
    featurePayload.value = res.data
    featureDraft.value = {}
    featureDirty.value = false
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    featureLoading.value = false
  }
}

async function saveFeatureMatrix() {
  featureSaving.value = true
  try {
    const items = []
    for (const roleBlock of featurePayload.value?.roles || []) {
      for (const cell of roleBlock.cells) {
        const key = `${roleBlock.role}:${cell.code}`
        const allowed = featureDraft.value[key] !== undefined ? featureDraft.value[key] : cell.allowed
        items.push({ role: roleBlock.role, code: cell.code, allowed })
      }
    }
    const res = await consoleRolePermissionUpdateApi(items)
    featurePayload.value = res.data
    featureDraft.value = {}
    featureDirty.value = false
    ElMessage.success(t('users.featureMatrixSaved'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    featureSaving.value = false
  }
}

function matrixKey(role, stage) {
  return `${role}:${stage}`
}

function cellValue(role, stage) {
  const key = matrixKey(role, stage)
  if (matrixDraft.value[key] !== undefined) return matrixDraft.value[key]
  const item = matrixItems.value.find((row) => row.role === role && row.stage === stage)
  return item?.can_view ?? false
}

function isCellLocked(role, stage) {
  return (REQUIRED_STAGES[role] || []).includes(stage)
}

function setCellValue(role, stage, val) {
  matrixDraft.value[matrixKey(role, stage)] = val
}

async function loadMatrix() {
  if (!auth.isAdmin) return
  matrixLoading.value = true
  try {
    const res = await stageFilePermissionListApi()
    matrixItems.value = res.data?.items || []
    matrixDraft.value = {}
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    matrixLoading.value = false
  }
}

async function saveMatrix() {
  matrixSaving.value = true
  try {
    const items = []
    for (const role of matrixRoles) {
      for (const stage of fileStages) {
        items.push({
          role,
          stage,
          can_view: cellValue(role, stage),
        })
      }
    }
    const res = await stageFilePermissionUpdateApi(items)
    matrixItems.value = res.data?.items || []
    matrixDraft.value = {}
    ElMessage.success(t('users.fileViewMatrixSaved'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    matrixSaving.value = false
  }
}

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
    const params = {
      page: query.page,
      page_size: query.page_size,
    }
    const q = (query.q || '').trim()
    if (q) params.search = q
    const res = await userListApi(params)
    const payload = res.data || {}
    users.value = payload.items || payload
    const meta = payload.pagination || {}
    pagination.count = Number(meta.count || users.value.length || 0)
    pagination.total_pages = Number(meta.total_pages || 1)
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    loading.value = false
  }
}

function onUserSearch(searchQuery) {
  query.q = searchQuery
  query.page = 1
}

function onPageChange(page) {
  query.page = page
}

let listQueryReady = false
watch(
  () => [query.q, query.page, query.page_size],
  () => {
    listSearch.value = query.q || ''
    if (!listQueryReady) return
    load()
  },
)

function openCreate() {
  form.username = ''
  form.password = ''
  form.first_name = ''
  form.role = 'purchase'
  form.customer = null
  form.hire_date = ''
  createVisible.value = true
}

async function createUser() {
  try {
    await createFormRef.value?.validate()
  } catch {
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
      hire_date: form.hire_date || null,
    }
    if (form.role === 'customer') {
      payload.customer = form.customer
    }
    await userCreateApi(payload)
    ElMessage.success(t('common.ok'))
    createVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    saving.value = false
  }
}

function openHireDate(row) {
  hireTargetId.value = row.id
  hireForm.hire_date = row.hire_date || ''
  hireVisible.value = true
}

async function saveHireDate() {
  hireSaving.value = true
  try {
    await userUpdateApi(hireTargetId.value, { hire_date: hireForm.hire_date || null })
    hireVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    hireSaving.value = false
  }
}

function openNameEdit(row) {
  nameTargetId.value = row.id
  nameForm.first_name = row.first_name || ''
  nameVisible.value = true
}

async function saveName() {
  nameSaving.value = true
  try {
    await userUpdateApi(nameTargetId.value, { first_name: (nameForm.first_name || '').trim() })
    nameVisible.value = false
    await load()
    ElMessage.success(t('common.ok'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    nameSaving.value = false
  }
}

async function toggleActive(row) {
  try {
    await userUpdateApi(row.id, { is_active: !row.is_active })
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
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
    ElMessage.error(e?.message || t('common.error'))
    await load()
  }
}

function openReset(row) {
  resetTarget.value = row
  resetForm.password = ''
  resetVisible.value = true
}

async function confirmReset() {
  try {
    await resetFormRef.value?.validate()
  } catch {
    return
  }
  try {
    await userResetPasswordApi(resetTarget.value.id, resetForm.password)
    ElMessage.success(t('common.ok'))
    resetVisible.value = false
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

async function forceLogout(row) {
  try {
    await ElMessageBox.confirm(
      t('users.forceLogoutConfirm', { name: row.first_name || row.username }),
      t('users.forceLogout'),
      { type: 'warning', confirmButtonText: t('common.confirm'), cancelButtonText: t('common.cancel') },
    )
  } catch {
    return
  }
  try {
    await userForceLogoutApi(row.id)
    ElMessage.success(t('users.forceLogoutDone'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

onMounted(async () => {
  await Promise.all([load(), loadCustomers(), loadMatrix(), loadFeatureMatrix()])
  listQueryReady = true
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.header-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-left: auto;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.permission-panel {
  margin-bottom: 16px;
}

.feature-role-tabs {
  margin-bottom: 12px;
}

.feature-dirty {
  margin: 8px 0 0;
  font-size: 13px;
}

.permission-head h3 {
  margin: 0 0 6px;
  font-size: 16px;
}

.permission-head p {
  margin: 0 0 12px;
  font-size: 13px;
}

.permission-actions {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
}
</style>
