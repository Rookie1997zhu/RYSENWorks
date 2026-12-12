<template>
  <div class="page">
    <div class="header-row">
      <div class="header-titles">
        <h1 class="head-title">
          {{ auth.isCustomer ? t('customers.myEndCustomers') : t('customers.title') }}
        </h1>
        <p v-if="!auth.isCustomer" class="muted company-hint">
          {{ t('pageSub.customers') }}
          <span v-if="pagination.count">{{ t('customers.totalCount', { count: pagination.count }) }}</span>
        </p>
        <p v-else-if="boundCompanyName" class="muted company-hint">
          {{ t('customers.boundCompany', { name: boundCompanyName }) }}
        </p>
        <p v-else-if="!loading && !boundCustomerId" class="muted company-hint">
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

    <div v-if="auth.isCustomer" class="panel customers-panel">
      <div class="table-scroll">
        <!-- 客户角色：最终客户表 -->
        <el-table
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
      </div>
    </div>

    <!-- 内部账号：客户卡片 -->
    <div v-else v-loading="loading" class="customer-list">
      <div v-if="customers.length" class="customer-grid">
        <section v-for="row in customers" :key="row.id" class="panel customer-card">
          <div class="card-top">
            <span class="card-mark">{{ customerInitial(row) }}</span>
            <div class="card-names">
              <div class="card-name">{{ row.display_name || row.name }}</div>
              <div class="muted card-sub">{{ row.address_en || row.address || '—' }}</div>
              <div v-if="row.address_ko" class="muted card-sub">{{ row.address_ko }}</div>
              <div v-if="row.postal_code" class="muted card-sub">
                {{ t('customers.postalCode') }} {{ row.postal_code }}
              </div>
            </div>
          </div>
          <div class="card-stats">
            <div>
              <div class="muted card-sub">{{ t('customers.activeOrders') }}</div>
              <div class="card-num">{{ t('customers.orderUnit', { count: row.active_order_count || 0 }) }}</div>
            </div>
            <button type="button" class="stat-button" @click="openEndCustomerList(row)">
              <span class="muted card-sub">{{ t('customers.endCustomers') }}</span>
              <span class="card-num is-link">
                {{ t('customers.companyUnit', { count: row.end_customers?.length || 0 }) }}
              </span>
            </button>
          </div>
          <div class="muted card-sub">
            {{ t('customers.contact') }} {{ row.contact || '—' }} · {{ row.phone || '—' }}
          </div>
          <div class="card-actions">
            <router-link class="card-link" :to="{ path: '/orders', query: { q: row.name } }">
              {{ t('customers.viewOrders') }}
            </router-link>
            <el-button v-if="auth.can('customer.edit')" type="primary" link @click="openEdit(row)">
              {{ t('customers.edit') }}
            </el-button>
            <el-button v-if="auth.can('customer.delete')" type="danger" link @click="removeCustomer(row)">
              {{ t('customers.delete') }}
            </el-button>
          </div>
        </section>
      </div>
      <div v-else-if="!loading" class="panel"><EmptyState /></div>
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
      v-model="listDialogVisible"
      :title="listCustomerName"
      class="responsive-dialog"
      width="900px"
    >
      <div class="table-scroll">
        <el-table v-if="listRows.length" :data="listRows" size="small">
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
        <EmptyState v-else size="inline" :text="t('customers.endCustomerEmpty')" />
      </div>
    </el-dialog>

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

const listDialogVisible = ref(false)
const listCustomerName = ref('')
const listRows = ref([])

function openEndCustomerList(row) {
  listCustomerName.value = `${row.display_name || row.name} · ${t('customers.endCustomers')}`
  listRows.value = row.end_customers || []
  listDialogVisible.value = true
}

function customerInitial(row) {
  return (row.name_en || row.name || row.display_name || '?').trim().charAt(0).toUpperCase()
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
  padding: 16px 0 0;
}
.head-title {
  margin: 0 0 7px;
  font-size: 27px;
  font-weight: 800;
  letter-spacing: -0.5px;
}
.customer-list {
  min-height: 160px;
}
.customer-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr));
  gap: 14px;
}
.customer-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
  margin: 0;
}
.card-top {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
.card-mark {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  font-weight: 800;
}
.card-names {
  min-width: 0;
  overflow-wrap: anywhere;
}
.card-name {
  margin-bottom: 3px;
  font-size: 15px;
  font-weight: 700;
  color: var(--erp-ink);
}
.card-sub {
  font-size: 12px;
  line-height: 1.6;
}
.card-stats {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-top: auto;
  padding: 12px 0;
  border-top: 1px solid var(--erp-border);
  border-bottom: 1px solid var(--erp-border);
}
.stat-button {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  padding: 0;
  border: 0;
  background: transparent;
  font: inherit;
  cursor: pointer;
}
.card-num {
  font-size: 18px;
  font-weight: 800;
  color: var(--erp-ink);
}
.card-num.is-link {
  color: var(--erp-accent);
}
.card-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
}
.card-actions .el-button + .el-button {
  margin-left: 0;
}
.card-link {
  font-size: 14px;
  color: var(--erp-accent);
  text-decoration: none;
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
