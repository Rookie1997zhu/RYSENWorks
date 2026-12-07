<template>
  <div class="page">
    <div class="header-row">
      <div class="header-titles">
        <h2 class="page-title">
          {{ auth.isCustomer ? t('customers.myEndCustomers') : t('customers.title') }}
          <span v-if="!auth.isCustomer && pagination.count" class="title-count">
            {{ t('customers.totalCount', { count: pagination.count }) }}
          </span>
        </h2>
        <p v-if="auth.isCustomer && boundCompanyName" class="muted company-hint">
          {{ t('customers.boundCompany', { name: boundCompanyName }) }}
        </p>
        <p v-else-if="auth.isCustomer && !loading && !boundCustomerId" class="muted company-hint">
          {{ t('customers.notBound') }}
        </p>
      </div>
      <div class="header-tools">
        <SearchCapsule
          v-model="listSearch"
          :placeholder="auth.isCustomer ? t('customers.endCustomerSearchPlaceholder') : t('customers.searchPlaceholder')"
          :button-label="t('common.search')"
          @search="onCustomerSearch"
        />
        <el-button
          v-if="auth.can('customer.create')"
          type="primary"
          @click="openCreate"
        >
          {{ t('customers.create') }}
        </el-button>
        <el-button
          v-else-if="auth.isCustomer && boundCustomerId"
          type="primary"
          @click="openEndCustomerCreate"
        >
          {{ t('customers.addEndCustomer') }}
        </el-button>
      </div>
    </div>

    <div class="panel customers-panel">
      <div class="table-scroll">
        <!-- 客户角色：最终客户表 -->
        <el-table
          v-if="auth.isCustomer"
          :data="filteredEndCustomers"
          v-loading="loading || saving"
          row-key="_key"
        >
          <el-table-column :label="t('customers.endCustomerName')" min-width="160">
            <template #default="{ row }">{{ endCustomerLabel(row) }}</template>
          </el-table-column>
          <el-table-column :label="t('customers.endCustomerAddressEn')" min-width="160">
            <template #default="{ row }">{{ row.address_en || row.address || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('customers.endCustomerAddressKo')" min-width="160">
            <template #default="{ row }">{{ row.address_ko || '—' }}</template>
          </el-table-column>
          <el-table-column prop="contact" :label="t('customers.endCustomerContact')" width="120">
            <template #default="{ row }">{{ row.contact || '—' }}</template>
          </el-table-column>
          <el-table-column prop="postal_code" :label="t('customers.endCustomerPostalCode')" width="120">
            <template #default="{ row }">{{ row.postal_code || '—' }}</template>
          </el-table-column>
          <el-table-column prop="phone" :label="t('customers.endCustomerPhone')" width="140">
            <template #default="{ row }">{{ row.phone || '—' }}</template>
          </el-table-column>
          <el-table-column
            v-if="boundCustomerId"
            :label="t('common.actions')"
            min-width="160"
            fixed="right"
          >
            <template #default="{ row }">
              <el-button type="primary" link @click="openEndCustomerEdit(row)">{{ t('common.edit') }}</el-button>
              <el-button type="danger" link @click="removePortalEndCustomer(row._key)">
                {{ t('customers.removeEndCustomer') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <!-- 管理员：客户表 + 展开最终客户 -->
        <el-table
          v-else
          :data="customers"
          v-loading="loading"
          row-key="id"
        >
          <el-table-column type="expand">
            <template #default="{ row }">
              <div class="expand-panel">
                <p class="expand-title">{{ t('customers.endCustomers') }}</p>
                <el-table
                  v-if="row.end_customers?.length"
                  :data="row.end_customers"
                  size="small"
                  class="expand-table"
                >
                  <el-table-column :label="t('customers.endCustomerName')" min-width="160">
                    <template #default="{ row: ec }">{{ endCustomerLabel(ec) }}</template>
                  </el-table-column>
                  <el-table-column :label="t('customers.endCustomerAddressEn')" min-width="140">
                    <template #default="{ row: ec }">{{ ec.address_en || ec.address || '—' }}</template>
                  </el-table-column>
                  <el-table-column :label="t('customers.endCustomerAddressKo')" min-width="140">
                    <template #default="{ row: ec }">{{ ec.address_ko || '—' }}</template>
                  </el-table-column>
                  <el-table-column prop="contact" :label="t('customers.endCustomerContact')" width="110">
                    <template #default="{ row: ec }">{{ ec.contact || '—' }}</template>
                  </el-table-column>
                  <el-table-column prop="postal_code" :label="t('customers.endCustomerPostalCode')" width="110">
                    <template #default="{ row: ec }">{{ ec.postal_code || '—' }}</template>
                  </el-table-column>
                  <el-table-column prop="phone" :label="t('customers.endCustomerPhone')" width="130">
                    <template #default="{ row: ec }">{{ ec.phone || '—' }}</template>
                  </el-table-column>
                </el-table>
                <EmptyState
                  v-else
                  class="expand-empty"
                  size="inline"
                  :text="t('customers.endCustomerEmpty')"
                />
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('customers.name')" min-width="200">
            <template #default="{ row }"><span class="cell-name">{{ row.display_name || row.name }}</span></template>
          </el-table-column>
          <el-table-column :label="t('customers.endCustomerCount')" width="110">
            <template #default="{ row }">
              <span class="count-pill" :class="{ 'is-zero': !row.end_customers?.length }">{{ row.end_customers?.length || 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('customers.addressEn')" min-width="160">
            <template #default="{ row }">{{ row.address_en || row.address || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('customers.addressKo')" min-width="160">
            <template #default="{ row }">{{ row.address_ko || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('customers.postalCode')" width="120" class-name="cell-num">
            <template #default="{ row }">{{ row.postal_code || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('customers.phone')" width="160" class-name="cell-num">
            <template #default="{ row }">{{ row.phone || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('customers.contact')" width="120">
            <template #default="{ row }">{{ row.contact || '—' }}</template>
          </el-table-column>
          <el-table-column v-if="auth.can('customer.edit') || auth.can('customer.delete')" :label="t('common.actions')" min-width="160" fixed="right">
            <template #default="{ row }">
              <el-button v-if="auth.can('customer.edit')" type="primary" link @click.stop="openEdit(row)">{{ t('customers.edit') }}</el-button>
              <el-button v-if="auth.can('customer.delete')" type="danger" link @click.stop="removeCustomer(row)">{{ t('customers.delete') }}</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <div v-if="!auth.isCustomer && pagination.total_pages > 1" class="pager">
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
      v-if="auth.can('customer.create') || auth.can('customer.edit')"
      v-model="dialogVisible"
      :title="editingId ? t('customers.edit') : t('customers.create')"
      class="responsive-dialog"
      width="640px"
      @closed="customerFormRef?.clearValidate()"
    >
      <el-form
        ref="customerFormRef"
        class="responsive-form"
        label-width="120px"
        :model="form"
        :rules="customerFormRules"
        scroll-to-error
        @submit.prevent="submitForm"
      >
        <el-form-item :label="t('customers.nameKo')" prop="name_ko">
          <el-input v-model="form.name_ko" :placeholder="t('customers.nameKoHint')" />
        </el-form-item>
        <el-form-item :label="t('customers.nameEn')" prop="name_en">
          <el-input v-model="form.name_en" :placeholder="t('customers.nameEnHint')" />
        </el-form-item>
        <el-form-item :label="t('customers.endCustomers')">
          <div class="end-customer-row">
            <el-select
              v-model="selectedEndCustomerKey"
              clearable
              filterable
              style="flex: 1"
              :placeholder="t('customers.endCustomerSelectHint')"
              @change="onSelectEndCustomer"
            >
              <el-option
                v-for="item in endCustomers"
                :key="item._key"
                :label="endCustomerLabel(item)"
                :value="item._key"
              />
            </el-select>
            <el-button type="primary" plain @click="openEndCustomerCreate">
              {{ t('customers.addEndCustomer') }}
            </el-button>
          </div>
          <ul v-if="endCustomers.length" class="end-customer-list">
            <li v-for="item in endCustomers" :key="item._key">
              <button type="button" class="end-customer-name" @click="openEndCustomerEdit(item)">
                {{ endCustomerLabel(item) }}
              </button>
              <span class="muted end-customer-meta">{{ item.contact || item.phone || item.address_en || item.address || '—' }}</span>
              <el-button
                size="small"
                type="danger"
                link
                @click="removeEndCustomer(item._key)"
              >
                {{ t('customers.removeEndCustomer') }}
              </el-button>
            </li>
          </ul>
        </el-form-item>
        <el-form-item :label="t('customers.addressEn')">
          <el-input v-model="form.address_en" />
        </el-form-item>
        <el-form-item :label="t('customers.addressKo')">
          <el-input v-model="form.address_ko" />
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

    <el-dialog
      v-model="endDialogVisible"
      :title="editingEndKey ? t('customers.editEndCustomer') : t('customers.addEndCustomer')"
      class="responsive-dialog"
      width="560px"
      append-to-body
      @closed="endFormRef?.clearValidate()"
    >
      <el-form
        ref="endFormRef"
        class="responsive-form"
        label-width="120px"
        :model="endForm"
        :rules="endFormRules"
        scroll-to-error
        @submit.prevent="submitEndCustomer"
      >
        <el-form-item :label="t('customers.endCustomerNameEn')" prop="name_en">
          <el-input v-model="endForm.name_en" :placeholder="t('customers.nameEnHint')" />
        </el-form-item>
        <el-form-item :label="t('customers.endCustomerNameKo')" prop="name_ko">
          <el-input v-model="endForm.name_ko" :placeholder="t('customers.nameKoHint')" />
        </el-form-item>
        <el-form-item :label="t('customers.endCustomerAddressEn')">
          <el-input v-model="endForm.address_en" />
        </el-form-item>
        <el-form-item :label="t('customers.endCustomerAddressKo')">
          <el-input v-model="endForm.address_ko" />
        </el-form-item>
        <el-form-item :label="t('customers.endCustomerContact')">
          <el-input v-model="endForm.contact" />
        </el-form-item>
        <el-form-item :label="t('customers.endCustomerPhone')">
          <el-input v-model="endForm.phone" />
        </el-form-item>
        <el-form-item :label="t('customers.endCustomerPostalCode')">
          <el-input v-model="endForm.postal_code" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="endDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="submitEndCustomer">{{ t('common.confirm') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  customerCreateApi,
  customerDeleteApi,
  customerListApi,
  customerUpdateApi,
} from '@/api'
import SearchCapsule from '@/components/SearchCapsule.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useAuthStore } from '@/stores/auth'
import { useListQuerySync } from '@/composables/useListQuerySync'

const { t } = useI18n()
const auth = useAuthStore()
const { state: query } = useListQuerySync({
  keys: {
    q: { type: 'string', default: '' },
    page: { type: 'number', default: 1 },
    page_size: { type: 'number', default: 20 },
  },
})
const customers = ref([])
const listSearch = ref(query.q || '')
const endCustomerSearchQuery = ref('')
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editingId = ref(null)
const customerFormRef = ref(null)
const endFormRef = ref(null)
const pagination = reactive({
  count: 0,
  total_pages: 1,
})
const form = reactive({
  name_ko: '',
  name_en: '',
  address_en: '',
  address_ko: '',
  postal_code: '',
  phone: '',
  contact: '',
})
const endCustomers = ref([])
const selectedEndCustomerKey = ref(null)
let tempKeySeq = 0

const endDialogVisible = ref(false)
const editingEndKey = ref(null)
const endForm = reactive({
  name_en: '',
  name_ko: '',
  address_en: '',
  address_ko: '',
  contact: '',
  postal_code: '',
  phone: '',
})

function bilingualNameRule(getKo, getEn, message) {
  return {
    trigger: 'blur',
    validator: (_rule, _value, callback) => {
      if (!String(getKo() || '').trim() && !String(getEn() || '').trim()) {
        callback(new Error(message))
      } else {
        callback()
      }
    },
  }
}

const customerFormRules = computed(() => {
  const rule = bilingualNameRule(
    () => form.name_ko,
    () => form.name_en,
    t('customers.nameBilingualRequired'),
  )
  return { name_ko: [rule], name_en: [rule] }
})

const endFormRules = computed(() => {
  const rule = bilingualNameRule(
    () => endForm.name_ko,
    () => endForm.name_en,
    t('customers.endCustomerNameRequired'),
  )
  return { name_ko: [rule], name_en: [rule] }
})

const boundCustomerId = computed(() => customers.value[0]?.id || null)
const boundCompanyName = computed(() => {
  const c = customers.value[0]
  return c?.display_name || c?.name || ''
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
  return e.message || t('common.error')
}

function nextTempKey() {
  tempKeySeq += 1
  return `tmp-${tempKeySeq}`
}

function endCustomerLabel(item) {
  if (!item) return ''
  if (item.display_name) return item.display_name
  const en = (item.name_en || '').trim()
  const ko = (item.name_ko || '').trim()
  if (en && ko) return `${en} / ${ko}`
  return en || ko || item.name || ''
}

function mapEndCustomers(list) {
  return (list || []).map((item) => ({
    _key: item.id != null ? `id-${item.id}` : nextTempKey(),
    id: item.id ?? null,
    name: item.name || '',
    name_en: item.name_en || '',
    name_ko: item.name_ko || '',
    display_name: item.display_name || '',
    address: item.address || '',
    address_en: item.address_en || '',
    address_ko: item.address_ko || '',
    contact: item.contact || '',
    postal_code: item.postal_code || '',
    phone: item.phone || '',
  }))
}

function toEndCustomerPayload(list) {
  return list.map((ec) => {
    const item = {
      name_en: (ec.name_en || '').trim(),
      name_ko: (ec.name_ko || '').trim(),
      address_en: (ec.address_en || '').trim(),
      address_ko: (ec.address_ko || '').trim(),
      contact: (ec.contact || '').trim(),
      postal_code: (ec.postal_code || '').trim(),
      phone: (ec.phone || '').trim(),
    }
    if (ec.id != null) item.id = ec.id
    return item
  })
}

const filteredEndCustomers = computed(() => {
  const q = endCustomerSearchQuery.value.trim().toLowerCase()
  if (!q) return endCustomers.value
  return endCustomers.value.filter((ec) => {
    const name = endCustomerLabel(ec).toLowerCase()
    const phone = (ec.phone || '').toLowerCase()
    const contact = (ec.contact || '').toLowerCase()
    const addressEn = (ec.address_en || ec.address || '').toLowerCase()
    const addressKo = (ec.address_ko || '').toLowerCase()
    const postal = (ec.postal_code || '').toLowerCase()
    return (
      name.includes(q)
      || phone.includes(q)
      || contact.includes(q)
      || addressEn.includes(q)
      || addressKo.includes(q)
      || postal.includes(q)
    )
  })
})

function onCustomerSearch(searchQuery) {
  if (auth.isCustomer) {
    endCustomerSearchQuery.value = searchQuery
    return
  }
  query.q = searchQuery
  query.page = 1
}

function onPageChange(page) {
  query.page = page
}

async function load() {
  loading.value = true
  try {
    const params = auth.isCustomer
      ? { page_size: 100 }
      : {
          page: query.page,
          page_size: query.page_size,
        }
    const q = (query.q || '').trim()
    if (!auth.isCustomer && q) params.search = q
    const res = await customerListApi(params)
    const payload = res.data || {}
    customers.value = payload.items || payload
    if (!auth.isCustomer) {
      const meta = payload.pagination || {}
      pagination.count = Number(meta.count || customers.value.length || 0)
      pagination.total_pages = Number(meta.total_pages || 1)
    }
    if (auth.isCustomer) {
      endCustomers.value = mapEndCustomers(customers.value[0]?.end_customers)
    }
  } catch (e) {
    ElMessage.error(formatApiError(e))
  } finally {
    loading.value = false
  }
}

let listQueryReady = false
watch(
  () => [query.q, query.page, query.page_size],
  () => {
    listSearch.value = query.q || ''
    if (!listQueryReady || auth.isCustomer) return
    load()
  },
)

function resetForm() {
  form.name_ko = ''
  form.name_en = ''
  form.address_en = ''
  form.address_ko = ''
  form.postal_code = ''
  form.phone = ''
  form.contact = ''
  endCustomers.value = []
  selectedEndCustomerKey.value = null
}

function openCreate() {
  editingId.value = null
  resetForm()
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.name_ko = row.name_ko || ''
  form.name_en = row.name_en || ''
  form.address_en = row.address_en || row.address || ''
  form.address_ko = row.address_ko || ''
  form.postal_code = row.postal_code || ''
  form.phone = row.phone || ''
  form.contact = row.contact || ''
  endCustomers.value = mapEndCustomers(row.end_customers)
  selectedEndCustomerKey.value = null
  dialogVisible.value = true
}

function resetEndForm() {
  endForm.name_en = ''
  endForm.name_ko = ''
  endForm.address_en = ''
  endForm.address_ko = ''
  endForm.contact = ''
  endForm.postal_code = ''
  endForm.phone = ''
}

function openEndCustomerCreate() {
  editingEndKey.value = null
  resetEndForm()
  endDialogVisible.value = true
}

function openEndCustomerEdit(item) {
  editingEndKey.value = item._key
  endForm.name_en = item.name_en || item.name || ''
  endForm.name_ko = item.name_ko || ''
  endForm.address_en = item.address_en || item.address || ''
  endForm.address_ko = item.address_ko || ''
  endForm.contact = item.contact || ''
  endForm.postal_code = item.postal_code || ''
  endForm.phone = item.phone || ''
  selectedEndCustomerKey.value = item._key
  endDialogVisible.value = true
}

function onSelectEndCustomer(key) {
  if (!key) return
  const item = endCustomers.value.find((ec) => ec._key === key)
  if (item) openEndCustomerEdit(item)
}

async function savePortalEndCustomers(nextList) {
  if (!boundCustomerId.value) {
    ElMessage.warning(t('customers.notBound'))
    return false
  }
  saving.value = true
  try {
    const res = await customerUpdateApi(boundCustomerId.value, {
      end_customers: toEndCustomerPayload(nextList),
    })
    const updated = res.data
    customers.value = [updated]
    endCustomers.value = mapEndCustomers(updated.end_customers)
    ElMessage.success(t('common.ok'))
    return true
  } catch (e) {
    ElMessage.error(formatApiError(e))
    return false
  } finally {
    saving.value = false
  }
}

async function submitEndCustomer() {
  try {
    await endFormRef.value?.validate()
  } catch {
    return
  }
  const nameEn = endForm.name_en.trim()
  const nameKo = endForm.name_ko.trim()
  const primary = (nameEn || nameKo).toLowerCase()
  const duplicate = endCustomers.value.some((ec) => {
    if (ec._key === editingEndKey.value) return false
    const ecPrimary = ((ec.name_en || ec.name_ko || ec.name || '').trim()).toLowerCase()
    return ecPrimary && ecPrimary === primary
  })
  if (duplicate) {
    ElMessage.warning(t('customers.endCustomerDuplicate'))
    return
  }
  const payload = {
    name_en: nameEn,
    name_ko: nameKo,
    name: nameEn || nameKo,
    address_en: endForm.address_en.trim(),
    address_ko: endForm.address_ko.trim(),
    address: endForm.address_en.trim() || endForm.address_ko.trim(),
    contact: endForm.contact.trim(),
    postal_code: endForm.postal_code.trim(),
    phone: endForm.phone.trim(),
  }

  if (auth.isCustomer) {
    const next = [...endCustomers.value]
    if (editingEndKey.value) {
      const idx = next.findIndex((ec) => ec._key === editingEndKey.value)
      if (idx >= 0) {
        next[idx] = { ...next[idx], ...payload }
      }
    } else {
      next.push({
        _key: nextTempKey(),
        id: null,
        ...payload,
      })
    }
    const ok = await savePortalEndCustomers(next)
    if (ok) endDialogVisible.value = false
    return
  }

  if (editingEndKey.value) {
    const idx = endCustomers.value.findIndex((ec) => ec._key === editingEndKey.value)
    if (idx >= 0) {
      endCustomers.value[idx] = {
        ...endCustomers.value[idx],
        ...payload,
      }
    }
  } else {
    endCustomers.value.push({
      _key: nextTempKey(),
      id: null,
      ...payload,
    })
  }
  endDialogVisible.value = false
}

function removeEndCustomer(key) {
  endCustomers.value = endCustomers.value.filter((ec) => ec._key !== key)
  if (selectedEndCustomerKey.value === key) selectedEndCustomerKey.value = null
}

async function removePortalEndCustomer(key) {
  const target = endCustomers.value.find((ec) => ec._key === key)
  if (!target) return
  try {
    await ElMessageBox.confirm(endCustomerLabel(target), t('customers.removeEndCustomer'))
  } catch {
    return
  }
  const next = endCustomers.value.filter((ec) => ec._key !== key)
  await savePortalEndCustomers(next)
}

async function submitForm() {
  try {
    await customerFormRef.value?.validate()
  } catch {
    return
  }
  const nameKo = form.name_ko.trim()
  const nameEn = form.name_en.trim()
  const payload = {
    name_ko: nameKo,
    name_en: nameEn,
    address_en: form.address_en.trim(),
    address_ko: form.address_ko.trim(),
    postal_code: form.postal_code.trim(),
    phone: form.phone.trim(),
    contact: form.contact.trim(),
    end_customers: toEndCustomerPayload(endCustomers.value),
  }
  saving.value = true
  try {
    if (editingId.value) {
      await customerUpdateApi(editingId.value, payload)
    } else {
      await customerCreateApi(payload)
    }
    ElMessage.success(t('common.ok'))
    dialogVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(formatApiError(e))
  } finally {
    saving.value = false
  }
}

async function removeCustomer(row) {
  try {
    await ElMessageBox.confirm(row.display_name || row.name, t('customers.delete'))
    await customerDeleteApi(row.id)
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(formatApiError(e))
  }
}

onMounted(async () => {
  await load()
  listQueryReady = true
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.pager {
  display: flex;
  justify-content: flex-end;
  padding: 12px 16px;
  border-top: 1px solid var(--erp-border);
}

.title-count {
  margin-left: 10px;
  font-size: 12px;
  font-weight: 400;
  color: var(--erp-muted);
}

.customers-panel {
  padding: 0;
  overflow: hidden;
}

.customers-panel :deep(.el-table) {
  --el-table-border-color: #eceef3;
}

.customers-panel :deep(.el-table__inner-wrapper::before) {
  display: none;
}

.customers-panel :deep(.el-table .el-table__cell) {
  padding: 12px 0;
}

.customers-panel :deep(.el-table th.el-table__cell) {
  padding: 10px 0;
}

.customers-panel :deep(.el-table td.el-table__cell) {
  color: #4a5468;
}

.customers-panel :deep(.cell-num) {
  font-variant-numeric: tabular-nums;
}

.cell-name {
  font-weight: 600;
  color: var(--erp-ink);
}

.count-pill {
  display: inline-block;
  min-width: 12px;
  padding: 1px 9px;
  border-radius: 999px;
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  font-size: 12px;
  font-weight: 600;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.count-pill.is-zero {
  background: #eceef3;
  color: #848c9f;
}

.header-titles {
  min-width: 0;
}

.company-hint {
  margin: 4px 0 0;
  font-size: 13px;
}

.header-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-left: auto;
}

.header-tools :deep(.search-capsule) {
  flex-shrink: 0;
}

.expand-panel {
  padding: 12px 20px 16px 60px;
  background: #f6f7fa;
}

.expand-title {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--erp-ink, #1f2933);
}

.expand-table {
  background: #fff;
  border-radius: 8px;
}

.expand-empty {
  margin: 0;
  font-size: 13px;
}

.end-customer-row {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}

.end-customer-list {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
  width: 100%;
}

.end-customer-list li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.end-customer-name {
  border: 0;
  background: transparent;
  color: var(--el-color-primary);
  cursor: pointer;
  padding: 0;
  font: inherit;
}

.end-customer-meta {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
}

.muted {
  color: var(--el-text-color-secondary);
}
</style>
