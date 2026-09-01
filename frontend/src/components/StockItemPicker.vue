<template>
  <el-dialog
    :model-value="modelValue"
    :title="t('bom.pickerTitle')"
    width="820px"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
  >
    <SearchCapsule
      v-model="keyword"
      :placeholder="t('bom.stockSearchPlaceholder')"
      :button-label="t('common.search')"
      @search="onSearch"
    />
    <el-table
      v-loading="loading"
      :data="rows"
      height="420"
      class="picker-table"
      @selection-change="onSelectionChange"
    >
      <el-table-column type="selection" width="48" />
      <el-table-column :label="t('inventory.image')" width="72">
        <template #default="{ row }">
          <el-image
            v-if="row.image_url"
            :src="row.image_url"
            fit="cover"
            class="thumb"
            :preview-src-list="[row.image_url]"
            preview-teleported
          />
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('inventory.code')" min-width="100">
        <template #default="{ row }">{{ row.product_detail?.code || '' }}</template>
      </el-table-column>
      <el-table-column :label="t('inventory.name')" min-width="140">
        <template #default="{ row }">{{ row.product_detail?.name || '' }}</template>
      </el-table-column>
      <el-table-column prop="model_no" :label="t('inventory.model')" min-width="100" />
      <el-table-column prop="supplier_name" :label="t('inventory.supplier')" min-width="120" />
      <el-table-column prop="quantity" :label="t('inventory.balance')" width="80" />
    </el-table>
    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        layout="total, prev, pager, next"
        :total="total"
        @current-change="load"
        @size-change="onPageSizeChange"
      />
    </div>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :disabled="!selected.length" @click="confirm">
        {{ t('bom.pickerConfirm') }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import SearchCapsule from '@/components/SearchCapsule.vue'
import { inventoryListApi } from '@/api'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'confirm'])

const { t } = useI18n()
const loading = ref(false)
const rows = ref([])
const selected = ref([])
const keyword = ref('')
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)

async function load() {
  loading.value = true
  try {
    const res = await inventoryListApi({
      page: page.value,
      page_size: pageSize.value,
      search: keyword.value.trim() || undefined,
    })
    const data = res.data || {}
    rows.value = data.items || []
    total.value = data.pagination?.count || 0
  } catch (e) {
    ElMessage.error(e?.message || t('bom.pickerEmpty'))
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function onSearch() {
  page.value = 1
  load()
}

function onPageSizeChange() {
  page.value = 1
  load()
}

function onSelectionChange(list) {
  selected.value = list
}

function confirm() {
  emit('confirm', selected.value.slice())
  emit('update:modelValue', false)
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      selected.value = []
      page.value = 1
      load()
    }
  },
)
</script>

<style scoped>
.picker-table {
  margin-top: 12px;
}
.thumb {
  width: 40px;
  height: 40px;
  border-radius: 4px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.muted {
  color: var(--el-text-color-secondary);
}
</style>
