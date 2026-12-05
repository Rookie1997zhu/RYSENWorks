<template>
  <div>
    <div>{{ display(row?.[field]) }}</div>
    <div v-if="oldText !== undefined" class="old-value">{{ oldText }}</div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { formatArrivalNumber } from '@/utils/formatArrivalAmount'

const NUMBER_FIELDS = new Set(['unit_price', 'total_price', 'order_qty', 'delivered_qty', 'delay_qty'])

const props = defineProps({
  row: { type: Object, required: true },
  field: { type: String, required: true },
})

const oldText = computed(() => {
  const row = props.row
  if (!row?.is_changed || row.change_kind !== 'updated') return undefined
  const previous = row.previous_values || {}
  if (!Object.prototype.hasOwnProperty.call(previous, props.field)) return undefined
  const raw = previous[props.field]
  // 旧值为空时不展示「—」，避免新增/高亮行交货数量下方多一条横杠
  if (raw === null || raw === undefined || raw === '') return undefined
  return display(raw)
})

function display(value) {
  if (value === null || value === undefined || value === '') return '—'
  if (!NUMBER_FIELDS.has(props.field)) return value
  return formatArrivalNumber(props.field, value) || '—'
}
</script>

<style scoped>
.old-value {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  text-decoration: line-through;
}
</style>
