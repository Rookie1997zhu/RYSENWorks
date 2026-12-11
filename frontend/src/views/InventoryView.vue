<template>
  <div class="page">
    <h2 class="page-title">{{ t('inventory.title') }}<small class="page-sub">{{ t('pageSub.inventory') }}</small></h2>

    <div class="panel">
      <el-tabs v-model="query.tab">
        <el-tab-pane :label="t('inventory.materials')" name="materials">
          <div class="toolbar">
            <el-button v-if="auth.canOperateInventory" type="primary" @click="openCreate">
              {{ t('inventory.addMaterial') }}
            </el-button>
            <SearchCapsule
              v-model="listSearch"
              :placeholder="t('common.search')"
              :button-label="t('common.search')"
              @search="onStockSearch"
            />
          </div>

          <div class="table-scroll">
            <el-table
              :data="stocks"
              v-loading="loading"
              highlight-current-row
              @current-change="onSelectRow"
              @sort-change="onStockSortChange"
            >
              <el-table-column :label="t('inventory.image')" width="80">
                <template #default="{ row }">
                  <el-image
                    v-if="row.image_url"
                    :src="row.image_url"
                    :preview-src-list="[row.image_url]"
                    preview-teleported
                    :z-index="4000"
                    fit="cover"
                    lazy
                    class="stock-thumb"
                    @click.stop
                  />
                  <span v-else class="muted">—</span>
                </template>
              </el-table-column>
              <el-table-column
                prop="code"
                sortable="custom"
                :label="t('inventory.code')"
                min-width="100"
              >
                <template #default="{ row }">{{ row.product_detail?.code }}</template>
              </el-table-column>
              <el-table-column
                prop="name"
                sortable="custom"
                :label="t('inventory.name')"
                min-width="140"
              >
                <template #default="{ row }">{{ row.product_detail?.name }}</template>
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
              />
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
                width="140"
                fixed="right"
              >
                <template #default="{ row }">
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

          <template v-if="auth.canOperateInventory">
            <div v-if="selectedProductId" class="adjust-block">
              <h3 class="section-title">{{ t('inventory.adjust') }}</h3>
              <p class="muted">
                {{ selectedLabel }}
              </p>
              <el-form
                ref="adjustFormRef"
                class="responsive-form"
                label-width="100px"
                style="max-width: 520px"
                :model="form"
                :rules="adjustFormRules"
                scroll-to-error
                @submit.prevent="adjust"
              >
                <el-form-item :label="t('inventory.direction')">
                  <el-radio-group v-model="form.movement_type">
                    <el-radio-button value="in">{{ t('inventory.in') }}</el-radio-button>
                    <el-radio-button value="out">{{ t('inventory.out') }}</el-radio-button>
                  </el-radio-group>
                </el-form-item>
                <el-form-item :label="t('order.quantity')">
                  <el-input-number v-model="form.quantity" :min="1" style="width: 100%" />
                </el-form-item>
                <el-form-item :label="t('inventory.reason')" prop="reason">
                  <el-input v-model="form.reason" type="textarea" />
                </el-form-item>
                <el-form-item>
                  <el-button type="primary" :loading="saving" @click="adjust">{{ t('inventory.submit') }}</el-button>
                </el-form-item>
              </el-form>
            </div>
            <p v-else class="muted select-hint">{{ t('inventory.selectHint') }}</p>
          </template>
          <p v-else class="muted select-hint">{{ t('inventory.readonlyHint') }}</p>
        </el-tab-pane>

        <el-tab-pane :label="t('inventory.movements')" name="movements">
          <div class="toolbar">
            <SearchCapsule
              v-model="movementSearch"
              :placeholder="t('inventory.movementSearchPlaceholder')"
              :button-label="t('common.search')"
              @search="onMovementSearch"
            />
          </div>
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
        </el-tab-pane>
      </el-tabs>
    </div>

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
const selectedProductId = ref(null)
const selectedLabel = ref('')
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

function onSelectRow(row) {
  if (!row) {
    selectedProductId.value = null
    selectedLabel.value = ''
    form.product_id = null
    return
  }
  selectedProductId.value = row.product
  selectedLabel.value = `${row.product_detail?.name || ''} ${row.product_detail?.code || ''}`.trim()
  form.product_id = row.product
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
    if (selectedProductId.value) {
      const row = stocks.value.find((s) => s.id === deletingId.value)
      if (row && row.product === selectedProductId.value) {
        selectedProductId.value = null
        selectedLabel.value = ''
        form.product_id = null
      }
    }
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
    await loadMovements()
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
  revokePreview(createImagePreview.value)
  if (editImagePreview.value?.startsWith('blob:')) {
    revokePreview(editImagePreview.value)
  }
})

async function adjust() {
  if (!form.product_id) {
    ElMessage.warning(t('inventory.selectHint'))
    return
  }
  try {
    await adjustFormRef.value?.validate()
  } catch {
    return
  }
  saving.value = true
  try {
    await inventoryAdjustApi(form)
    form.reason = ''
    form.quantity = 1
    adjustFormRef.value?.clearValidate()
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
    if (selectedProductId.value) {
      const row = stocks.value.find((s) => s.product === selectedProductId.value)
      if (row) {
        selectedLabel.value = `${row.product_detail?.name || ''} ${row.product_detail?.code || ''}`.trim()
      }
    }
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
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.toolbar .search-capsule {
  margin-left: auto;
}
.adjust-block {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--el-border-color-lighter);
}
.section-title {
  margin: 0 0 8px;
  font-size: 16px;
  font-weight: 600;
}
.select-hint {
  margin-top: 16px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.stock-thumb {
  width: 40px;
  height: 40px;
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
  .toolbar .search-capsule {
    margin-left: 0;
    width: 100%;
  }
}
</style>
