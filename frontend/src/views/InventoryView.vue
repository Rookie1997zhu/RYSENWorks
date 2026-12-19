<template>
  <div class="page">
    <div class="title-row">
      <div class="title-text">
        <h1>{{ t('inventory.title') }}</h1>
        <p class="muted">{{ t('pageSub.inventory') }}</p>
      </div>
      <el-button v-if="auth.canOperateInventory" type="primary" :icon="Plus" @click="openCreate">
        {{ t('inventory.addMaterial') }}
      </el-button>
    </div>

    <div class="stat-grid">
      <div v-for="card in statCards" :key="card.key" class="stat-card">
        <span class="muted">{{ card.label }}</span>
        <b>{{ card.value }}</b>
        <small class="muted">{{ card.hint }}</small>
      </div>
    </div>

    <div class="panel">
      <div class="tab-bar">
        <el-radio-group v-model="query.tab" class="pill-tabs">
          <el-radio-button value="materials">{{ t('inventory.materials') }}</el-radio-button>
          <el-radio-button value="movements">{{ t('inventory.movements') }}</el-radio-button>
        </el-radio-group>
        <SearchCapsule
          v-if="query.tab === 'materials'"
          v-model="listSearch"
          :placeholder="t('inventory.stockSearchPlaceholder')"
          :button-label="t('common.search')"
          @search="onStockSearch"
        />
        <SearchCapsule
          v-else
          v-model="movementSearch"
          :placeholder="t('inventory.movementSearchPlaceholder')"
          :button-label="t('common.search')"
          @search="onMovementSearch"
        />
      </div>

        <div v-show="query.tab === 'materials'">
          <div class="table-scroll">
            <el-table
              ref="stockTableRef"
              :data="stocks"
              v-loading="loading"
              @sort-change="onStockSortChange"
            >
              <el-table-column min-width="240">
                <template #header>
                  <button type="button" class="sort-head" @click.stop="toggleSort('name')">
                    {{ t('inventory.name') }} {{ sortMark('name') }}
                  </button>
                  <span class="sort-sep">/</span>
                  <button type="button" class="sort-head" @click.stop="toggleSort('code')">
                    {{ t('inventory.code') }} {{ sortMark('code') }}
                  </button>
                </template>
                <template #default="{ row }">
                  <div class="item-cell">
                    <el-image
                      v-if="row.image_url"
                      :src="row.image_url"
                      :preview-src-list="[row.image_url]"
                      preview-teleported
                      :z-index="4000"
                      fit="cover"
                      lazy
                      class="stock-thumb"
                    />
                    <span v-else class="stock-thumb thumb-empty">—</span>
                    <div>
                      <strong>{{ row.product_detail?.name }}</strong>
                      <small class="muted">{{ row.product_detail?.code }}</small>
                    </div>
                  </div>
                </template>
              </el-table-column>
              <el-table-column
                prop="model_no"
                sortable="custom"
                :label="t('inventory.model')"
                min-width="120"
              />
              <el-table-column
                prop="quantity"
                sortable="custom"
                :label="t('inventory.balance')"
                width="100"
              >
                <template #default="{ row }"><b>{{ row.quantity }}</b></template>
              </el-table-column>
              <el-table-column
                prop="shelf_location"
                sortable="custom"
                :label="t('inventory.shelf')"
                min-width="120"
              />
              <el-table-column
                prop="supplier_name"
                sortable="custom"
                :label="t('inventory.supplier')"
                min-width="120"
              />
              <el-table-column
                v-if="auth.canOperateInventory"
                :label="t('common.actions')"
                width="220"
                :fixed="isNarrow ? false : 'right'"
              >
                <template #default="{ row }">
                  <el-button size="small" link type="primary" @click="openAdjust(row, 'in')">
                    {{ t('inventory.stockIn') }}
                  </el-button>
                  <el-button size="small" link type="primary" @click="openAdjust(row, 'out')">
                    {{ t('inventory.stockOut') }}
                  </el-button>
                  <el-button size="small" link type="primary" @click.stop="openEdit(row)">
                    {{ t('common.edit') }}
                  </el-button>
                  <el-button size="small" link type="danger" @click.stop="openDelete(row)">
                    {{ t('common.delete') }}
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>

          <div v-if="pagination.total_pages > 1" class="pager">
            <el-pagination
              background
              layout="prev, pager, next"
              :current-page="query.mpage"
              :page-size="query.mpage_size"
              :total="pagination.count"
              @current-change="onPageChange"
            />
          </div>

          <p v-if="!auth.canOperateInventory" class="muted select-hint">{{ t('inventory.readonlyHint') }}</p>
        </div>

        <div v-show="query.tab === 'movements'">
          <div class="table-scroll">
            <el-table :data="movements" v-loading="movementLoading">
              <el-table-column :label="t('inventory.time')" min-width="160">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
              <el-table-column :label="t('order.product')" min-width="140">
                <template #default="{ row }">{{ row.product_detail?.name }}</template>
              </el-table-column>
              <el-table-column prop="movement_type_label" :label="t('inventory.direction')" width="90" />
              <el-table-column prop="quantity" :label="t('order.quantity')" width="90" />
              <el-table-column prop="reason" :label="t('inventory.reason')" min-width="160" />
              <el-table-column prop="balance_after" :label="t('inventory.balance')" width="90" />
              <el-table-column prop="operated_by_name" :label="t('users.username')" width="100" />
              <el-table-column
                v-if="auth.canOperateInventory"
                :label="t('common.actions')"
                width="100"
                fixed="right"
              >
                <template #default="{ row }">
                  <el-button
                    size="small"
                    link
                    type="danger"
                    :loading="deletingMovementId === row.id"
                    @click="deleteMovement(row)"
                  >
                    {{ t('common.delete') }}
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
          <div v-if="movementPagination.total_pages > 1" class="pager">
            <el-pagination
              background
              layout="prev, pager, next"
              :current-page="query.vpage"
              :page-size="query.vpage_size"
              :total="movementPagination.count"
              @current-change="onMovementPageChange"
            />
          </div>
        </div>
    </div>

    <el-dialog
      v-model="adjustVisible"
      :title="t(form.movement_type === 'in' ? 'inventory.stockIn' : 'inventory.stockOut')"
      class="responsive-dialog"
      width="440px"
      destroy-on-close
      @closed="adjustFormRef?.clearValidate()"
    >
      <p class="muted adjust-target">{{ adjustLabel }}</p>
      <el-form
        ref="adjustFormRef"
        class="responsive-form"
        label-width="110px"
        :model="form"
        :rules="adjustFormRules"
        scroll-to-error
        @submit.prevent="adjust"
      >
        <el-form-item :label="t('order.quantity')">
          <el-input-number v-model="form.quantity" :min="1" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('inventory.reason')" prop="reason">
          <el-input v-model="form.reason" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="adjustVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="adjust">{{ t('inventory.submit') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="createVisible"
      :title="t('inventory.addMaterial')"
      class="responsive-dialog"
      width="520px"
      destroy-on-close
      @closed="createFormRef?.clearValidate()"
    >
      <el-form
        ref="createFormRef"
        class="responsive-form"
        label-width="110px"
        :model="createForm"
        :rules="createFormRules"
        scroll-to-error
        @submit.prevent="createMaterial"
      >
        <el-form-item :label="t('inventory.image')" prop="image" required>
          <el-upload
            :auto-upload="false"
            :show-file-list="false"
            accept="image/*"
            :on-change="onCreateImageChange"
          >
            <el-button>{{ t('inventory.uploadImage') }}</el-button>
          </el-upload>
          <div v-if="createImagePreview" class="image-preview-wrap">
            <img :src="createImagePreview" alt="" class="image-preview" />
          </div>
        </el-form-item>
        <el-form-item :label="t('inventory.code')" prop="code" required>
          <el-input v-model="createForm.code" />
        </el-form-item>
        <el-form-item :label="t('inventory.name')" prop="name" required>
          <el-input v-model="createForm.name" />
        </el-form-item>
        <el-form-item :label="t('inventory.model')" prop="model_no" required>
          <el-input v-model="createForm.model_no" />
        </el-form-item>
        <el-form-item :label="t('order.quantity')" prop="quantity" required>
          <el-input-number v-model="createForm.quantity" :min="0" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('inventory.shelf')" prop="shelf_location" required>
          <el-input v-model="createForm.shelf_location" />
        </el-form-item>
        <el-form-item :label="t('inventory.supplier')">
          <el-input v-model="createForm.supplier_name" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="creating" @click="createMaterial">{{ t('common.create') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="editVisible"
      :title="t('inventory.editMaterial')"
      class="responsive-dialog"
      width="520px"
      destroy-on-close
      @closed="editFormRef?.clearValidate()"
    >
      <el-form
        ref="editFormRef"
        class="responsive-form"
        label-width="110px"
        :model="editForm"
        :rules="editFormRules"
        scroll-to-error
        @submit.prevent="updateMaterial"
      >
        <el-form-item :label="t('inventory.image')">
          <el-upload
            :auto-upload="false"
            :show-file-list="false"
            accept="image/*"
            :on-change="onEditImageChange"
          >
            <el-button>{{ t('inventory.uploadImage') }}</el-button>
          </el-upload>
          <div v-if="editImagePreview" class="image-preview-wrap">
            <img :src="editImagePreview" alt="" class="image-preview" />
          </div>
        </el-form-item>
        <el-form-item :label="t('inventory.code')" prop="code" required>
          <el-input v-model="editForm.code" />
        </el-form-item>
        <el-form-item :label="t('inventory.name')" prop="name" required>
          <el-input v-model="editForm.name" />
        </el-form-item>
        <el-form-item :label="t('inventory.model')" prop="model_no" required>
          <el-input v-model="editForm.model_no" />
        </el-form-item>
        <el-form-item :label="t('inventory.shelf')" prop="shelf_location" required>
          <el-input v-model="editForm.shelf_location" />
        </el-form-item>
        <el-form-item :label="t('inventory.supplier')">
          <el-input v-model="editForm.supplier_name" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="updating" @click="updateMaterial">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="deleteVisible"
      :title="t('inventory.deleteMaterial')"
      class="responsive-dialog"
      width="480px"
      destroy-on-close
      @closed="deleteFormRef?.clearValidate()"
    >
      <p v-if="deleteLabel" class="muted delete-hint">{{ deleteLabel }}</p>
      <el-form
        ref="deleteFormRef"
        class="responsive-form"
        label-width="110px"
        :model="deleteForm"
        :rules="deleteFormRules"
        scroll-to-error
        @submit.prevent="deleteMaterial"
      >
        <el-form-item :label="t('inventory.deleteReason')" prop="reason" required>
          <el-input v-model="deleteForm.reason" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="deleteVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="danger" :loading="deleting" @click="deleteMaterial">
          {{ t('common.delete') }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import {
  inventoryAdjustApi,
  inventoryCreateApi,
  inventoryDeleteApi,
  inventoryListApi,
  inventoryMovementDeleteApi,
  inventoryMovementsApi,
  inventoryUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import SearchCapsule from '@/components/SearchCapsule.vue'
import {
  toOrderingParam,
  useListQuerySync,
} from '@/composables/useListQuerySync'
import { formatDateTime } from '@/utils/formatDateTime'

const STOCK_SORT_FIELDS = new Set([
  'code',
  'name',
  'model_no',
  'quantity',
  'shelf_location',
  'supplier_name',
])

const { t, locale } = useI18n()
const auth = useAuthStore()
const { state: query } = useListQuerySync({
  keys: {
    tab: { type: 'enum', values: ['materials', 'movements'], default: 'materials' },
    mq: { type: 'string', default: '' },
    mpage: { type: 'number', default: 1 },
    mpage_size: { type: 'number', default: 20 },
    msort: { type: 'string', default: '' },
    vq: { type: 'string', default: '' },
    vpage: { type: 'number', default: 1 },
    vpage_size: { type: 'number', default: 20 },
  },
})
const stocks = ref([])
const movements = ref([])
const loading = ref(false)
const movementLoading = ref(false)
const saving = ref(false)
const creating = ref(false)
const updating = ref(false)
const deleting = ref(false)
const createVisible = ref(false)
const editVisible = ref(false)
const deleteVisible = ref(false)
const adjustVisible = ref(false)
const adjustLabel = ref('')
const summary = ref(null)
const stockTableRef = ref(null)
// 窄屏时固定的操作列会盖住物料名称，改为随表格横向滚动
const narrowQuery = window.matchMedia('(max-width: 768px)')
const isNarrow = ref(narrowQuery.matches)
const onNarrowChange = (event) => {
  isNarrow.value = event.matches
}
narrowQuery.addEventListener('change', onNarrowChange)
const listSearch = ref(query.mq || '')
const movementSearch = ref(query.vq || '')
const pagination = reactive({
  count: 0,
  total_pages: 1,
})
const movementPagination = reactive({
  count: 0,
  total_pages: 1,
})
const editingId = ref(null)
const deletingId = ref(null)
const deletingMovementId = ref(null)
const deleteLabel = ref('')
const createImageFile = ref(null)
const createImagePreview = ref('')
const editImageFile = ref(null)
const editImagePreview = ref('')
const adjustFormRef = ref(null)
const createFormRef = ref(null)
const editFormRef = ref(null)
const deleteFormRef = ref(null)

const form = reactive({
  product_id: null,
  movement_type: 'in',
  quantity: 1,
  reason: '',
})

const createForm = reactive({
  image: null,
  code: '',
  name: '',
  model_no: '',
  quantity: 0,
  shelf_location: '',
  supplier_name: '',
})

const editForm = reactive({
  code: '',
  name: '',
  model_no: '',
  shelf_location: '',
  supplier_name: '',
})

const deleteForm = reactive({
  reason: '',
})

function requiredTrimRule(message) {
  return {
    required: true,
    trigger: 'blur',
    validator: (_rule, value, callback) => {
      if (!String(value ?? '').trim()) callback(new Error(message))
      else callback()
    },
  }
}

const adjustFormRules = computed(() => ({
  reason: [requiredTrimRule(t('inventory.reasonRequired'))],
}))

const createFormRules = computed(() => {
  const msg = t('inventory.fillRequired')
  return {
    image: [
      {
        required: true,
        trigger: 'change',
        validator: (_rule, value, callback) => {
          if (!value) callback(new Error(msg))
          else callback()
        },
      },
    ],
    code: [requiredTrimRule(msg)],
    name: [requiredTrimRule(msg)],
    model_no: [requiredTrimRule(msg)],
    quantity: [
      {
        required: true,
        trigger: 'change',
        validator: (_rule, value, callback) => {
          if (value == null) callback(new Error(msg))
          else callback()
        },
      },
    ],
    shelf_location: [requiredTrimRule(msg)],
  }
})

const editFormRules = computed(() => {
  const msg = t('inventory.fillRequiredEdit')
  return {
    code: [requiredTrimRule(msg)],
    name: [requiredTrimRule(msg)],
    model_no: [requiredTrimRule(msg)],
    shelf_location: [requiredTrimRule(msg)],
  }
})

const deleteFormRules = computed(() => ({
  reason: [requiredTrimRule(t('inventory.deleteReasonRequired'))],
}))

function formatTime(v) {
  return formatDateTime(v, locale.value)
}

function revokePreview(url) {
  if (url && url.startsWith('blob:')) URL.revokeObjectURL(url)
}

function onCreateImageChange(file) {
  const raw = file?.raw
  if (!raw) return
  revokePreview(createImagePreview.value)
  createImageFile.value = raw
  createForm.image = raw
  createImagePreview.value = URL.createObjectURL(raw)
  createFormRef.value?.clearValidate('image')
}

function onEditImageChange(file) {
  const raw = file?.raw
  if (!raw) return
  if (editImagePreview.value && editImagePreview.value.startsWith('blob:')) {
    revokePreview(editImagePreview.value)
  }
  editImageFile.value = raw
  editImagePreview.value = URL.createObjectURL(raw)
}

const statCards = computed(() => {
  const data = summary.value
  const count = (value) => (value == null ? '—' : Number(value).toLocaleString(locale.value))
  return [
    { key: 'items', label: t('inventory.statItems'), value: count(data?.item_count), hint: t('inventory.statItemsHint') },
    { key: 'quantity', label: t('inventory.statQuantity'), value: count(data?.total_quantity), hint: t('inventory.statQuantityHint') },
    {
      key: 'month',
      label: t('inventory.statMonth'),
      value: count(data && data.month_in + data.month_out),
      hint: t('inventory.statMonthHint', { inCount: data?.month_in ?? 0, outCount: data?.month_out ?? 0 }),
    },
  ]
})

function sortMark(key) {
  if (query.msort === key) return '▲'
  if (query.msort === `-${key}`) return '▼'
  return '↕'
}

// 名称和编号合在一列，两种排序分别切换：升序 → 降序 → 不排序
function toggleSort(key) {
  const next = query.msort === key ? `-${key}` : query.msort === `-${key}` ? '' : key
  stockTableRef.value?.clearSort()
  query.msort = next
  query.mpage = 1
}

function openAdjust(row, type) {
  if (!auth.canOperateInventory || !row) return
  form.product_id = row.product
  form.movement_type = type
  form.quantity = 1
  form.reason = ''
  adjustLabel.value = [
    row.product_detail?.name,
    row.product_detail?.code,
    t('inventory.currentQty', { qty: row.quantity }),
  ]
    .filter(Boolean)
    .join(' · ')
  adjustVisible.value = true
}

function openEdit(row) {
  if (!auth.canOperateInventory || !row) return
  editingId.value = row.id
  editForm.code = row.product_detail?.code || ''
  editForm.name = row.product_detail?.name || ''
  editForm.model_no = row.model_no || ''
  editForm.shelf_location = row.shelf_location || ''
  editForm.supplier_name = row.supplier_name || ''
  editImageFile.value = null
  if (editImagePreview.value?.startsWith('blob:')) revokePreview(editImagePreview.value)
  editImagePreview.value = row.image_url || ''
  editVisible.value = true
}

function openCreate() {
  createForm.image = null
  createForm.code = ''
  createForm.name = ''
  createForm.model_no = ''
  createForm.quantity = 0
  createForm.shelf_location = ''
  createForm.supplier_name = ''
  createImageFile.value = null
  revokePreview(createImagePreview.value)
  createImagePreview.value = ''
  createVisible.value = true
}

function openDelete(row) {
  if (!auth.canOperateInventory || !row) return
  deletingId.value = row.id
  deleteLabel.value = `${row.product_detail?.name || ''} ${row.product_detail?.code || ''}`.trim()
  deleteForm.reason = ''
  deleteVisible.value = true
}

async function deleteMaterial() {
  if (!deletingId.value) return
  try {
    await deleteFormRef.value?.validate()
  } catch {
    return
  }
  deleting.value = true
  try {
    await inventoryDeleteApi(deletingId.value, deleteForm.reason.trim())
    ElMessage.success(t('inventory.deleteSuccess'))
    deleteVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    deleting.value = false
  }
}

async function deleteMovement(row) {
  if (!auth.canOperateInventory || !row) return
  try {
    await ElMessageBox.confirm(
      t('inventory.deleteMovementConfirm'),
      t('inventory.deleteMovement'),
      {
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      },
    )
  } catch {
    return
  }
  deletingMovementId.value = row.id
  try {
    await inventoryMovementDeleteApi(row.id)
    ElMessage.success(t('inventory.deleteMovementSuccess'))
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    deletingMovementId.value = null
  }
}

async function loadStocks() {
  loading.value = true
  try {
    const params = {
      page: query.mpage,
      page_size: query.mpage_size,
    }
    const q = (query.mq || '').trim()
    if (q) params.search = q
    if (query.msort) params.ordering = query.msort
    const s = await inventoryListApi(params)
    stocks.value = s.data.items || s.data
    summary.value = s.data.summary || null
    if (s.data.pagination) {
      pagination.count = s.data.pagination.count
      pagination.total_pages = s.data.pagination.total_pages
    }
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    loading.value = false
  }
}

async function loadMovements() {
  movementLoading.value = true
  try {
    const params = {
      page: query.vpage,
      page_size: query.vpage_size,
    }
    const q = (query.vq || '').trim()
    if (q) params.search = q
    const m = await inventoryMovementsApi(params)
    movements.value = m.data.items || m.data
    if (m.data.pagination) {
      movementPagination.count = m.data.pagination.count
      movementPagination.total_pages = m.data.pagination.total_pages
    }
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    movementLoading.value = false
  }
}

async function load() {
  await Promise.all([loadStocks(), loadMovements()])
}

function onStockSearch(searchQuery) {
  query.mq = searchQuery
  query.mpage = 1
}

function onStockSortChange({ prop, order }) {
  query.msort = toOrderingParam(prop, order, STOCK_SORT_FIELDS)
  query.mpage = 1
}

function onMovementSearch(searchQuery) {
  query.vq = searchQuery
  query.vpage = 1
}

function onMovementPageChange(page) {
  query.vpage = page
}

function onPageChange(page) {
  query.mpage = page
}

let listQueryReady = false
watch(
  () => [query.mq, query.mpage, query.mpage_size, query.msort],
  () => {
    listSearch.value = query.mq || ''
    if (!listQueryReady) return
    loadStocks()
  },
)
watch(
  () => [query.vq, query.vpage, query.vpage_size],
  () => {
    movementSearch.value = query.vq || ''
    if (!listQueryReady) return
    loadMovements()
  },
)

watch(createVisible, (visible) => {
  if (!visible) {
    revokePreview(createImagePreview.value)
    createImagePreview.value = ''
    createImageFile.value = null
    createForm.image = null
  }
})

watch(editVisible, (visible) => {
  if (!visible && editImagePreview.value?.startsWith('blob:')) {
    revokePreview(editImagePreview.value)
    editImagePreview.value = ''
    editImageFile.value = null
  }
})

onBeforeUnmount(() => {
  narrowQuery.removeEventListener('change', onNarrowChange)
  revokePreview(createImagePreview.value)
  if (editImagePreview.value?.startsWith('blob:')) {
    revokePreview(editImagePreview.value)
  }
})

async function adjust() {
  try {
    await adjustFormRef.value?.validate()
  } catch {
    return
  }
  saving.value = true
  try {
    await inventoryAdjustApi(form)
    adjustVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    saving.value = false
  }
}

async function createMaterial() {
  try {
    await createFormRef.value?.validate()
  } catch {
    return
  }
  creating.value = true
  try {
    await inventoryCreateApi({
      code: createForm.code.trim(),
      name: createForm.name.trim(),
      model_no: createForm.model_no.trim(),
      quantity: createForm.quantity,
      shelf_location: createForm.shelf_location.trim(),
      supplier_name: createForm.supplier_name.trim(),
      image: createForm.image || createImageFile.value,
    })
    ElMessage.success(t('inventory.createSuccess'))
    createVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.errors?.code?.[0] || e?.message || t('common.error'))
  } finally {
    creating.value = false
  }
}

async function updateMaterial() {
  try {
    await editFormRef.value?.validate()
  } catch {
    return
  }
  if (!editingId.value) return
  updating.value = true
  try {
    await inventoryUpdateApi(editingId.value, {
      code: editForm.code.trim(),
      name: editForm.name.trim(),
      model_no: editForm.model_no.trim(),
      shelf_location: editForm.shelf_location.trim(),
      supplier_name: editForm.supplier_name.trim(),
      image: editImageFile.value || undefined,
    })
    ElMessage.success(t('inventory.updateSuccess'))
    editVisible.value = false
    await load()
  } catch (e) {
    const msg = e?.errors?.code?.[0] || e?.message || t('common.error')
    ElMessage.error(msg)
  } finally {
    updating.value = false
  }
}

onMounted(async () => {
  await load()
  listQueryReady = true
})
</script>

<style scoped>
.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}
.title-text h1 {
  margin: 0 0 7px;
  font-size: 27px;
  font-weight: 800;
  letter-spacing: -0.5px;
}
.title-text p {
  margin: 0;
  font-size: 13px;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}
.stat-card {
  padding: 15px 18px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  background: var(--erp-panel);
  box-shadow: var(--erp-shadow-panel);
  font-size: 13px;
}
.stat-card b {
  display: block;
  margin: 8px 0 6px;
  font-size: 32px;
  font-weight: 800;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.stat-card small {
  font-size: 12px;
}
.tab-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--erp-border);
}
.pill-tabs {
  flex-wrap: wrap;
  gap: 4px;
}
.pill-tabs :deep(.el-radio-button__inner) {
  border: 0;
  border-radius: 7px;
  box-shadow: none;
  background: transparent;
  color: var(--erp-muted);
  font-weight: 700;
}
.pill-tabs :deep(.el-radio-button.is-active .el-radio-button__inner) {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  box-shadow: none;
}
.sort-head {
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.sort-sep {
  margin: 0 6px;
}
.item-cell {
  display: flex;
  align-items: center;
  gap: 12px;
}
.item-cell small {
  display: block;
  font-size: 12px;
}
.thumb-empty {
  display: grid !important;
  place-items: center;
  border: 1px solid var(--erp-border);
  color: var(--erp-muted);
}
.select-hint {
  margin-top: 16px;
}
.adjust-target {
  margin: 0 0 14px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.stock-thumb {
  width: 44px;
  height: 44px;
  border-radius: 6px;
  overflow: hidden;
  display: block;
  flex-shrink: 0;
}
.stock-thumb :deep(img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.delete-hint {
  margin: 0 0 12px;
}
.image-preview-wrap {
  margin-top: 8px;
}
.image-preview {
  max-width: 160px;
  max-height: 120px;
  border-radius: 8px;
  object-fit: cover;
}

@media (max-width: 768px) {
  .tab-bar .search-capsule {
    width: 100%;
  }
}
</style>
