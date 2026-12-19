<template>
  <div class="doc-items-table-wrap">
    <el-table
      :data="rows"
      border
      size="small"
      :height="tableHeight"
      :row-key="rowKey"
      :row-class-name="rowClassName"
      class="doc-items-table"
    >
      <el-table-column type="index" width="38" align="center" />

      <el-table-column
        v-for="col in columns"
        :key="col.key"
        :prop="col.key"
        :label="col.label"
        :min-width="colMinWidth(col)"
        :width="col.type === 'image' ? 92 : undefined"
        :align="colAlign(col)"
      >
        <template #default="{ row, $index }">
          <template v-if="col.type === 'image'">
            <div class="cell-image">
              <el-image
                v-if="imageUrl(row, col)"
                :src="imageUrl(row, col)"
                fit="contain"
                class="cell-image-thumb"
                :preview-src-list="[imageUrl(row, col)]"
                preview-teleported
              />
              <span v-else class="cell-image-empty">—</span>
              <div v-if="canEditImage(col, row)" class="cell-image-actions">
                <el-upload
                  :show-file-list="false"
                  accept="image/*"
                  :http-request="(option) => onUploadImage(row, option.file, col)"
                >
                  <el-button link type="primary" size="small" :loading="uploadingKey === uploadId(row, col)">
                    {{ t('common.upload') }}
                  </el-button>
                </el-upload>
                <el-button
                  v-if="imageUrl(row, col)"
                  link
                  type="danger"
                  size="small"
                  @click="onClearImage(row, col)"
                >
                  {{ t('common.delete') }}
                </el-button>
              </div>
            </div>
          </template>

          <template v-else-if="col.type === 'computed' || isLocked(col, row)">
            <span class="cell-readonly" :class="{ 'is-group-label': isGroup(row) }">
              {{ displayText(col, row, $index) }}
            </span>
          </template>

          <template v-else-if="col.type === 'number'">
            <el-input
              :model-value="row[col.key] ?? ''"
              size="small"
              class="cell-input cell-input-number"
              @update:model-value="(val) => onNumberInput(row, col, val)"
              @blur="() => onNumberBlur(row, col)"
            />
          </template>

          <template v-else>
            <el-input
              :model-value="row[col.key] ?? ''"
              size="small"
              class="cell-input"
              @update:model-value="(val) => onTextInput(row, col, val)"
            />
          </template>
        </template>
      </el-table-column>

      <el-table-column
        v-if="canWrite"
        :label="t('common.actions')"
        width="76"
        align="center"
      >
        <template #default="{ $index }">
          <div class="row-actions">
            <el-button link type="primary" size="small" @click="insertRowAfter($index)">
              +
            </el-button>
            <el-button link type="danger" size="small" @click="removeRow($index)">
              {{ t('common.delete') }}
            </el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  cleanNumber,
  columnLocked,
  columnWidth,
  displayText,
  ensureToken,
  imageActionAllowed,
  imageBytesOk,
  imageFieldKey,
  isGroupItem,
} from '@/composables/useUniverItems'

const props = defineProps({
  columns: { type: Array, default: () => [] },
  items: { type: Array, default: () => [] },
  height: { type: [Number, String], default: 360 },
  canWrite: { type: Boolean, default: false },
  blankItem: { type: Function, required: true },
  recalcRow: { type: Function, required: true },
  isGroupRow: { type: Function, default: null },
  uploadImage: { type: Function, default: null },
  clearImage: { type: Function, default: null },
})

const emit = defineEmits(['items-change'])
const { t } = useI18n()

const rows = ref([])
const uploadingKey = ref('')
let internalSync = false

const tableHeight = computed(() => {
  if (typeof props.height === 'number') return Math.max(200, props.height)
  return props.height || 360
})

function normalizeRow(item) {
  const row = { ...props.blankItem(), ...item, _sheetToken: ensureToken(item) }
  props.recalcRow(row)
  return row
}

function loadRows(list) {
  rows.value = (list || []).map((item) => normalizeRow(item))
}

function emitItems() {
  internalSync = true
  emit('items-change', rows.value.map((row) => ({ ...row })))
  Promise.resolve().then(() => {
    internalSync = false
  })
}

watch(
  () => props.items,
  (next) => {
    if (internalSync) return
    loadRows(next)
  },
  { immediate: true }
)

function rowKey(row) {
  return row._sheetToken || ensureToken(row)
}

function isGroup(row) {
  return isGroupItem(row, props.isGroupRow)
}

function rowClassName({ row }) {
  return isGroup(row) ? 'doc-items-group-row' : ''
}

function colMinWidth(col) {
  const base = columnWidth(col)
  if (col.type === 'image') return 92
  if (col.type === 'number' || col.type === 'computed') return Math.max(64, Math.round(base * 0.68))
  return Math.max(76, Math.round(base * 0.72))
}

function colAlign(col) {
  if (col.align) return col.align
  if (col.type === 'number' || col.type === 'computed') return 'right'
  if (col.type === 'image') return 'center'
  return 'left'
}

function isLocked(col, row) {
  return columnLocked(col, row, props.canWrite, props.isGroupRow)
}

function canEditImage(col, row) {
  return imageActionAllowed(col, row, props.canWrite, props.isGroupRow)
}

function imageUrl(row, col) {
  const key = imageFieldKey(col)
  return row?.[`${key}_url`] || ''
}

function uploadId(row, col) {
  return `${rowKey(row)}:${col.key}`
}

function onTextInput(row, col, val) {
  row[col.key] = val
  props.recalcRow(row)
  emitItems()
}

function onNumberInput(row, col, val) {
  row[col.key] = val
  const parsed = cleanNumber(val)
  if (parsed.ok) {
    row[col.key] = val
    props.recalcRow(row)
    emitItems()
  }
}

function onNumberBlur(row, col) {
  const parsed = cleanNumber(row[col.key])
  if (parsed.ok) {
    row[col.key] = parsed.value
  }
  props.recalcRow(row)
  emitItems()
}

async function onUploadImage(row, file, col) {
  if (typeof props.uploadImage !== 'function' || !file) return
  if (!imageBytesOk(file)) {
    ElMessage.warning(t('sheet.imageTooLarge'))
    return
  }
  const key = uploadId(row, col)
  uploadingKey.value = key
  try {
    await props.uploadImage(row, file, col)
    emitItems()
  } finally {
    if (uploadingKey.value === key) uploadingKey.value = ''
  }
}

function onClearImage(row, col) {
  if (typeof props.clearImage !== 'function') return
  props.clearImage(row, col)
  emitItems()
}

function insertRowAfter(index) {
  const blank = normalizeRow(props.blankItem())
  rows.value.splice(index + 1, 0, blank)
  emitItems()
}

function removeRow(index) {
  rows.value.splice(index, 1)
  emitItems()
}

function reload(nextItems) {
  loadRows(nextItems ?? props.items)
}

function appendRows(newRows = []) {
  const normalized = (newRows || []).map((item) => normalizeRow(item))
  if (!normalized.length) return
  rows.value.push(...normalized)
  emitItems()
}

function flush() {
  emitItems()
}

defineExpose({ reload, appendRows, flush })
</script>

<style scoped>
.doc-items-table-wrap {
  width: 100%;
  height: 100%;
}
.doc-items-table {
  width: 100%;
}
.doc-items-table :deep(.el-table__cell) {
  padding: 4px 0;
}
.doc-items-table :deep(.cell) {
  padding: 0 6px;
}
.doc-items-table :deep(.doc-items-group-row > td.el-table__cell) {
  background: var(--el-fill-color-light);
  font-weight: 600;
}
.cell-input :deep(.el-input__wrapper) {
  box-shadow: none;
  background: transparent;
  padding: 1px 6px;
}
.cell-input :deep(.el-input__wrapper:hover),
.cell-input :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--el-color-primary) inset;
  background: #fff;
}
.cell-input-number :deep(.el-input__inner) {
  text-align: right;
}
.cell-readonly {
  display: inline-block;
  width: 100%;
  padding: 0 4px;
  color: var(--el-text-color-regular);
  word-break: break-word;
}
.cell-readonly.is-group-label {
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.cell-image {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}
.cell-image-thumb {
  width: 48px;
  height: 48px;
  border-radius: 4px;
  border: 1px solid var(--el-border-color-lighter);
  background: #fff;
}
.cell-image-empty {
  color: var(--el-text-color-placeholder);
  font-size: 12px;
}
.cell-image-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}
.row-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
}
</style>
