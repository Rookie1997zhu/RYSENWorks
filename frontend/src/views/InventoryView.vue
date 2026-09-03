<template>
  <div class="page">
    <h2 class="page-title">{{ t('inventory.title') }}</h2>

    <div class="panel">
      <el-tabs v-model="activeTab">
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
              :current-page="pagination.page"
              :page-size="pagination.page_size"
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
              <el-form class="responsive-form" label-width="100px" style="max-width: 520px">
                <el-form-item :label="t('inventory.direction')">
                  <el-radio-group v-model="form.movement_type">
                    <el-radio-button value="in">{{ t('inventory.in') }}</el-radio-button>
                    <el-radio-button value="out">{{ t('inventory.out') }}</el-radio-button>
                  </el-radio-group>
                </el-form-item>
                <el-form-item :label="t('order.quantity')">
                  <el-input-number v-model="form.quantity" :min="1" style="width: 100%" />
                </el-form-item>
                <el-form-item :label="t('inventory.reason')">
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
              :current-page="movementPagination.page"
              :page-size="movementPagination.page_size"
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
    >
      <el-form class="responsive-form" label-width="110px">
        <el-form-item :label="t('inventory.image')" required>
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
        <el-form-item :label="t('inventory.code')" required>
          <el-input v-model="createForm.code" />
        </el-form-item>
        <el-form-item :label="t('inventory.name')" required>
          <el-input v-model="createForm.name" />
        </el-form-item>
        <el-form-item :label="t('inventory.model')" required>
          <el-input v-model="createForm.model_no" />
        </el-form-item>
        <el-form-item :label="t('order.quantity')" required>
          <el-input-number v-model="createForm.quantity" :min="0" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('inventory.shelf')" required>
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
    >
      <el-form class="responsive-form" label-width="110px">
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
        <el-form-item :label="t('inventory.code')" required>
          <el-input v-model="editForm.code" />
        </el-form-item>
        <el-form-item :label="t('inventory.name')" required>
          <el-input v-model="editForm.name" />
        </el-form-item>
        <el-form-item :label="t('inventory.model')" required>
          <el-input v-model="editForm.model_no" />
        </el-form-item>
        <el-form-item :label="t('inventory.shelf')" required>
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
    >
      <p v-if="deleteLabel" class="muted delete-hint">{{ deleteLabel }}</p>
      <el-form class="responsive-form" label-width="110px" @submit.prevent>
        <el-form-item :label="t('inventory.deleteReason')" required>
          <el-input v-model="deleteReason" type="textarea" :rows="3" />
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

const { t, locale } = useI18n()
const auth = useAuthStore()
const activeTab = ref('materials')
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
const listSearch = ref('')
const listSearchQuery = ref('')
const sortProp = ref('')
const sortOrder = ref('')
const movementSearch = ref('')
const movementSearchQuery = ref('')
const pagination = reactive({
  page: 1,
  page_size: 20,
  count: 0,
  total_pages: 1,
})
const movementPagination = reactive({
  page: 1,
  page_size: 20,
  count: 0,
  total_pages: 1,
})
const editingId = ref(null)
const deletingId = ref(null)
const deletingMovementId = ref(null)
const deleteLabel = ref('')
const deleteReason = ref('')
const createImageFile = ref(null)
const createImagePreview = ref('')
const editImageFile = ref(null)
const editImagePreview = ref('')

const form = reactive({
  product_id: null,
  movement_type: 'in',
  quantity: 1,
  reason: '',
})

const createForm = reactive({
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

function formatTime(v) {
  return new Date(v).toLocaleString(locale.value === 'ko-KR' ? 'ko-KR' : 'zh-CN')
}

function revokePreview(url) {
  if (url && url.startsWith('blob:')) URL.revokeObjectURL(url)
}

function onCreateImageChange(file) {
  const raw = file?.raw
  if (!raw) return
  revokePreview(createImagePreview.value)
  createImageFile.value = raw
  createImagePreview.value = URL.createObjectURL(raw)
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
  deleteReason.value = ''
  deleteVisible.value = true
}

async function deleteMaterial() {
  if (!deletingId.value) return
  if (!deleteReason.value.trim()) {
    ElMessage.warning(t('inventory.deleteReasonRequired'))
    return
  }
  deleting.value = true
  try {
    await inventoryDeleteApi(deletingId.value, deleteReason.value.trim())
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
    ElMessage.error(e?.message || 'error')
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
    ElMessage.error(e?.message || 'error')
  } finally {
    deletingMovementId.value = null
  }
}

async function loadStocks() {
  loading.value = true
  try {
    const params = {
      page: pagination.page,
      page_size: pagination.page_size,
    }
    const q = listSearchQuery.value.trim()
    if (q) params.search = q
    if (sortProp.value && sortOrder.value) {
      const prefix = sortOrder.value === 'descending' ? '-' : ''
      params.ordering = `${prefix}${sortProp.value}`
    }
    const s = await inventoryListApi(params)
    stocks.value = s.data.items || s.data
    if (s.data.pagination) {
      pagination.page = s.data.pagination.page
      pagination.page_size = s.data.pagination.page_size
      pagination.count = s.data.pagination.count
      pagination.total_pages = s.data.pagination.total_pages
    }
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    loading.value = false
  }
}

async function loadMovements() {
  movementLoading.value = true
  try {
    const params = {
      page: movementPagination.page,
      page_size: movementPagination.page_size,
    }
    const q = movementSearchQuery.value.trim()
    if (q) params.search = q
    const m = await inventoryMovementsApi(params)
    movements.value = m.data.items || m.data
    if (m.data.pagination) {
      movementPagination.page = m.data.pagination.page
      movementPagination.page_size = m.data.pagination.page_size
      movementPagination.count = m.data.pagination.count
      movementPagination.total_pages = m.data.pagination.total_pages
    }
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    movementLoading.value = false
  }
}

async function load() {
  await Promise.all([loadStocks(), loadMovements()])
}

function onStockSearch(query) {
  listSearchQuery.value = query
  pagination.page = 1
  loadStocks()
}

function onStockSortChange({ prop, order }) {
  sortProp.value = prop || ''
  sortOrder.value = order || ''
  pagination.page = 1
  loadStocks()
}

function onMovementSearch(query) {
  movementSearchQuery.value = query
  movementPagination.page = 1
  loadMovements()
}

function onMovementPageChange(page) {
  movementPagination.page = page
  loadMovements()
}

function onPageChange(page) {
  pagination.page = page
  loadStocks()
}

watch(createVisible, (visible) => {
  if (!visible) {
    revokePreview(createImagePreview.value)
    createImagePreview.value = ''
    createImageFile.value = null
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
  if (!form.reason.trim()) {
    ElMessage.warning(t('inventory.reasonRequired'))
    return
  }
  saving.value = true
  try {
    await inventoryAdjustApi(form)
    form.reason = ''
    form.quantity = 1
    await load()
  } catch (e) {
    ElMessage.error(e?.message || 'error')
  } finally {
    saving.value = false
  }
}

async function createMaterial() {
  if (
    !createImageFile.value ||
    !createForm.code.trim() ||
    !createForm.name.trim() ||
    !createForm.model_no.trim() ||
    createForm.quantity == null ||
    !createForm.shelf_location.trim()
  ) {
    ElMessage.warning(t('inventory.fillRequired'))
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
      image: createImageFile.value,
    })
    ElMessage.success(t('inventory.createSuccess'))
    createVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.errors?.code?.[0] || e?.message || 'error')
  } finally {
    creating.value = false
  }
}

async function updateMaterial() {
  if (
    !editForm.code.trim() ||
    !editForm.name.trim() ||
    !editForm.model_no.trim() ||
    !editForm.shelf_location.trim()
  ) {
    ElMessage.warning(t('inventory.fillRequiredEdit'))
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
    const msg = e?.errors?.code?.[0] || e?.message || 'error'
    ElMessage.error(msg)
  } finally {
    updating.value = false
  }
}

onMounted(load)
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
