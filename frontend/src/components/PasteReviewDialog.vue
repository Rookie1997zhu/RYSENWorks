<template>
  <el-dialog
    :model-value="visible"
    :title="t('paste.reviewTitle')"
    width="720px"
    append-to-body
    destroy-on-close
    @close="onCancel"
  >
    <div v-if="preview" class="paste-review">
      <p class="paste-summary">
        {{
          t('paste.summary', {
            rows: preview.rowCount,
            cols: preview.colCount,
          })
        }}
      </p>
      <ul class="paste-meta muted">
        <li v-if="preview.truncated">{{ t('paste.truncated', { max: preview.maxRows }) }}</li>
        <li v-if="preview.ignoredCols">{{ t('paste.ignoredCols', { count: preview.ignoredCols }) }}</li>
        <li v-if="skippedNames">{{ t('paste.skippedCols', { names: skippedNames }) }}</li>
        <li v-if="preview.skippedGroups">{{ t('paste.skippedGroups', { count: preview.skippedGroups }) }}</li>
      </ul>
      <p class="paste-fields">
        <span class="label">{{ t('paste.targetFields') }}</span>
        <span v-for="(f, i) in preview.targetFields" :key="f.key">
          {{ f.label }}<span v-if="i < preview.targetFields.length - 1">{{ t('paste.listSep') }}</span>
        </span>
      </p>
      <div class="paste-table-wrap">
        <table class="paste-table">
          <thead>
            <tr>
              <th>#</th>
              <th v-for="f in preview.targetFields" :key="f.key">{{ f.label }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, ri) in preview.cells.slice(0, 12)" :key="ri">
              <td>{{ ri + 1 }}</td>
              <td
                v-for="cell in row.cells"
                :key="cell.field"
                :class="{ invalid: cell.invalid }"
              >
                {{ cell.invalid ? cell.raw : cell.value }}
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="preview.cells.length > 12" class="muted more-hint">
          {{ t('paste.previewMore', { count: preview.cells.length - 12 }) }}
        </p>
      </div>
      <p v-if="invalidCount" class="invalid-hint">
        {{ t('paste.invalidHint', { count: invalidCount }) }}
      </p>
    </div>
    <template #footer>
      <el-button @click="onCancel">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" @click="onConfirm">{{ t('paste.apply') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  visible: { type: Boolean, default: false },
  preview: { type: Object, default: null },
})

const emit = defineEmits(['update:visible', 'confirm', 'cancel'])
const { t } = useI18n()

const skippedNames = computed(() => {
  const cols = props.preview?.skippedCols
  if (!Array.isArray(cols) || !cols.length) return ''
  return cols.map((col) => col.label || col.key).join(', ')
})

const invalidCount = computed(() => {
  if (!props.preview?.cells) return 0
  let n = 0
  for (const row of props.preview.cells) {
    for (const cell of row.cells) {
      if (cell.invalid) n += 1
    }
  }
  return n
})

function onCancel() {
  emit('update:visible', false)
  emit('cancel')
}

function onConfirm() {
  emit('confirm', props.preview)
  emit('update:visible', false)
}
</script>

<style scoped>
.paste-review {
  font-size: 13px;
}
.paste-summary {
  margin: 0 0 8px;
  font-weight: 600;
}
.paste-meta {
  margin: 0 0 8px;
  padding-left: 18px;
}
.paste-fields {
  margin: 0 0 12px;
}
.paste-fields .label {
  color: var(--erp-muted, #6b7280);
}
.paste-table-wrap {
  max-height: 320px;
  overflow: auto;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: var(--erp-radius-md, 8px);
}
.paste-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.paste-table th,
.paste-table td {
  padding: 6px 8px;
  border-bottom: 1px solid var(--erp-border, #e5e7eb);
  text-align: left;
  white-space: nowrap;
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
}
.paste-table th {
  background: var(--erp-bg, #f3f5f7);
  position: sticky;
  top: 0;
}
.paste-table td.invalid {
  color: var(--erp-level-overdue, #dc2626);
  background: var(--erp-level-overdue-bg, #fff5f5);
  text-decoration: line-through;
}
.more-hint,
.invalid-hint {
  margin: 8px 0 0;
}
.invalid-hint {
  color: var(--erp-level-overdue, #dc2626);
}
</style>
