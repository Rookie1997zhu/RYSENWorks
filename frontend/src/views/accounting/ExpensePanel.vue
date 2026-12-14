<template>
  <div class="panel" v-loading="loading">
    <h3>{{ t('accounting.expense.monthTotal', { name: t(`accounting.expense.tabs.${category}`), month, amount: formatMoney(total) }) }}</h3>

    <p v-if="!loading && !items.length" class="muted">{{ t('accounting.expense.empty') }}</p>
    <div v-for="item in items" :key="item.id" class="exp">
      <div class="line">
        <el-date-picker v-model="item.spent_on" type="date" value-format="YYYY-MM-DD" :clearable="false" class="f-date" />
        <el-input v-model="item.description" maxlength="200" class="f-desc" :placeholder="t('accounting.expense.description')" />
        <el-input v-model="item.amount" inputmode="decimal" class="f-amt" :placeholder="t('accounting.expense.amount')" />
        <el-button size="small" @click="save(item)">{{ t('common.save') }}</el-button>
        <el-button size="small" type="danger" @click="remove(item)">{{ t('common.delete') }}</el-button>
      </div>
      <AttachmentBox owner-type="expense" :owner-id="item.id" />
    </div>

    <div class="line add">
      <el-date-picker v-model="draft.spent_on" type="date" value-format="YYYY-MM-DD" class="f-date" :placeholder="t('accounting.expense.date')" />
      <el-input v-model="draft.description" maxlength="200" class="f-desc" :placeholder="t('accounting.expense.description')" />
      <el-input v-model="draft.amount" inputmode="decimal" class="f-amt" :placeholder="t('accounting.expense.amount')" />
      <el-button type="primary" size="small" :disabled="!draft.spent_on || !draft.description.trim() || !draft.amount" @click="add" :loading="busy">
        {{ t('accounting.expense.add') }}
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { expenseCreateApi, expenseDeleteApi, expenseUpdateApi, expensesApi } from '@/api/accounting'
import AttachmentBox from './AttachmentBox.vue'
import { defaultDate } from './dates'
import { errorText, formatMoney } from './money'

const props = defineProps({
  category: { type: String, required: true },
  year: { type: Number, required: true },
  month: { type: Number, required: true },
})
const emit = defineEmits(['changed'])
const { t } = useI18n()

const items = ref([])
const loading = ref(false)
const draft = reactive({ spent_on: defaultDate(props.year, props.month), description: '', amount: '' })
const total = computed(() => items.value.reduce((sum, i) => sum + Math.round(Number(i.savedAmount) * 100), 0) / 100)

async function load() {
  loading.value = true
  try {
    const data = (await expensesApi({ year: props.year, month: props.month, category: props.category })).data
    items.value = data.items.map((i) => ({ ...i, savedAmount: i.amount }))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
load()

const busy = ref(false)
async function run(action) {
  if (busy.value) return
  busy.value = true
  try {
    await action()
    await load()
    emit('changed')
    ElMessage.success(t('accounting.saved'))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    busy.value = false
  }
}

const add = () =>
  run(async () => {
    await expenseCreateApi({ ...draft, category: props.category })
    Object.assign(draft, { description: '', amount: '' })
  })
const save = (item) =>
  run(() => expenseUpdateApi(item.id, { spent_on: item.spent_on, description: item.description, amount: item.amount }))
async function remove(item) {
  try {
    await ElMessageBox.confirm(t('accounting.deleteConfirm'), t('common.delete'), { type: 'warning' })
  } catch {
    return
  }
  await run(() => expenseDeleteApi(item.id))
}
</script>

<style scoped>
h3 { margin: 0 0 14px; font-size: 16px; }
.exp { padding-bottom: 10px; margin-bottom: 10px; border-bottom: 1px solid var(--erp-border); }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
.line.add { padding: 10px; margin: 12px 0 0; border: 1px dashed var(--erp-border); border-radius: 8px; }
.line :deep(.f-date) { width: 150px; }
.f-desc { flex: 1 1 220px; width: auto; }
.f-amt { width: 160px; }
</style>
