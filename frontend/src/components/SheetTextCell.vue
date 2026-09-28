<template>
  <div
    class="sheet-cell"
    :data-sheet-row="rowIndex"
    :data-sheet-col="column.key"
    tabindex="-1"
  >
    <el-input
      v-if="editable"
      :model-value="textValue"
      size="small"
      :disabled="locked"
      :type="column.multiline ? 'textarea' : 'text'"
      :rows="column.multiline ? 2 : undefined"
      :class="inputClass"
      @update:model-value="onInput"
    />
    <span v-else class="sheet-computed">{{ shown }}</span>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  row: { type: Object, required: true },
  rowIndex: { type: Number, required: true },
  column: { type: Object, required: true },
  locked: { type: Boolean, default: false },
  group: { type: Boolean, default: false },
  inputClass: { type: [String, Object, Array], default: '' },
})

const emit = defineEmits(['change'])

const editable = computed(() => {
  if (props.column.type !== 'text' && props.column.type !== 'number') return false
  if (props.group && !props.column.groupEditable) return false
  return true
})

const textValue = computed(() => {
  const value = props.row[props.column.key]
  return value == null ? '' : String(value)
})

const shown = computed(() => {
  if (typeof props.column.display === 'function') {
    const value = props.column.display(props.row, props.rowIndex)
    return value == null ? '' : String(value)
  }
  const value = props.row[props.column.key]
  return value == null || value === '' ? '' : String(value)
})

function onInput(value) {
  props.row[props.column.key] = value
  emit('change')
}
</script>
