<template>
  <el-dialog :model-value="visible" :title="t('accounting.flow.unassignedTitle')" width="min(640px, 96vw)" destroy-on-close @close="emit('close')">
    <div v-loading="loading" class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>{{ t('accounting.cashEntry.date') }}</th>
            <th>{{ t('accounting.cashEntry.title') }}</th>
            <th class="num">{{ t('accounting.cashEntry.amount') }}</th>
            <th>{{ t('accounting.cashEntry.account') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in items" :key="`${item.type}-${item.id}`">
            <td>{{ item.date }}</td>
            <td>{{ t(`accounting.flow.unassignedItem.${item.type}`) }} · {{ flowLabel(t, item) }}</td>
            <td class="num">{{ formatMoney2(item.amount) }}</td>
            <td>
              <el-select size="small" class="f-account" :model-value="''" :placeholder="t('accounting.flow.pickAccount')" @change="(v) => assign(item, v)">
                <el-option v-for="a in ['public', 'private']" :key="a" :value="a" :label="t(`accounting.flow.accounts.${a}`)" />
              </el-select>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </el-dialog>
</template>

<script setup>
// 没选账户的付款和收款：逐条选账户后重算余额。
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { cashflowUnassignedApi, paymentUpdateApi, payoutUpdateApi } from '@/api/accounting'
import { errorText, flowLabel, formatMoney2 } from './money'

const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(['close', 'changed'])
const { t } = useI18n()
const items = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    items.value = (await cashflowUnassignedApi()).data.items
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
watch(() => props.visible, (open) => open && load(), { immediate: true })

async function assign(item, account) {
  if (!account) return
  try {
    await (item.type === 'payout' ? payoutUpdateApi : paymentUpdateApi)(item.id, { account })
    emit('changed')
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
  await load()
  if (!items.value.length) emit('close')
}
</script>

<style scoped>
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px; border-bottom: 1px solid var(--erp-border); text-align: left; white-space: nowrap; }
thead th { color: var(--erp-muted); font-size: 12px; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.f-account { width: 130px; }
</style>
