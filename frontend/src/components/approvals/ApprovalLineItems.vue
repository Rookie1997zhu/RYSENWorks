<template>
  <div class="line-items">
    <el-table :data="items" border size="small">
      <el-table-column :label="t('approval.lineName')" min-width="140">
        <template #default="{ row }">
          <el-input v-model="row.name" />
        </template>
      </el-table-column>
      <el-table-column :label="t('approval.quantity')" width="110">
        <template #default="{ row }">
          <el-input-number v-model="row.quantity" :min="0.01" :precision="2" :step="1" controls-position="right" />
        </template>
      </el-table-column>
      <el-table-column :label="t('approval.unitPrice')" width="130">
        <template #default="{ row }">
          <el-input-number v-model="row.unit_price" :min="0" :precision="2" :step="1" controls-position="right" />
        </template>
      </el-table-column>
      <el-table-column :label="t('approval.lineAmount')" width="110">
        <template #default="{ row }">{{ lineAmount(row) }}</template>
      </el-table-column>
      <el-table-column :label="t('approval.remark')" min-width="120">
        <template #default="{ row }">
          <el-input v-model="row.remark" />
        </template>
      </el-table-column>
      <el-table-column width="70">
        <template #default="{ $index }">
          <el-button link type="danger" @click="removeRow($index)">{{ t('common.delete') }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <div class="line-foot">
      <el-button @click="addRow">{{ t('approval.addLine') }}</el-button>
      <strong>{{ t('approval.total') }}：{{ total }}</strong>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const items = defineModel({ type: Array, required: true })
const { t } = useI18n()

function lineAmount(row) {
  const amount = Number(row.quantity || 0) * Number(row.unit_price || 0)
  return Number.isFinite(amount) ? amount.toFixed(2) : '0.00'
}

const total = computed(() =>
  items.value.reduce((sum, row) => sum + Number(row.quantity || 0) * Number(row.unit_price || 0), 0).toFixed(2),
)

function addRow() {
  items.value.push({ name: '', quantity: 1, unit_price: 0, remark: '' })
}

function removeRow(index) {
  items.value.splice(index, 1)
}
</script>

<style scoped>
/* 窄屏下让表格在自身内部横向滚动 */
.line-items {
  width: 100%;
  min-width: 0;
}
.line-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 8px;
}
</style>
