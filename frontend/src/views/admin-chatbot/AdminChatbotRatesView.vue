<template>
  <div class="page">
    <div class="title-row">
      <h2 class="page-title">{{ t('adminChatbot.rates.title') }}</h2>
      <el-button type="primary" @click="dialogOpen = true">{{ t('adminChatbot.rates.create') }}</el-button>
    </div>
    <p class="muted">{{ t('adminChatbot.rates.hint') }}</p>

    <el-table v-loading="loading" :data="items" stripe>
      <el-table-column prop="rate" :label="t('adminChatbot.rates.rate')" width="120" />
      <el-table-column prop="business_date" :label="t('adminChatbot.rates.businessDate')" width="130" />
      <el-table-column prop="captured_at" :label="t('adminChatbot.rates.capturedAt')" min-width="180" />
      <el-table-column :label="t('adminChatbot.rates.active')" width="100">
        <template #default="{ row }">
          {{ row.is_active ? t('adminChatbot.rates.active') : t('adminChatbot.rates.inactive') }}
        </template>
      </el-table-column>
      <el-table-column prop="notes" :label="t('adminChatbot.rates.notes')" min-width="160" show-overflow-tooltip />
      <el-table-column :label="t('adminChatbot.common.actions')" width="120" fixed="right">
        <template #default="{ row }">
          <el-button text type="danger" :disabled="!row.is_active" @click="deactivate(row)">
            {{ t('adminChatbot.rates.deactivate') }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>
    <p v-if="!loading && items.length === 0" class="muted empty">{{ t('adminChatbot.rates.empty') }}</p>

    <el-dialog v-model="dialogOpen" :title="t('adminChatbot.rates.create')" width="420px">
      <el-form label-width="110px">
        <el-form-item :label="t('adminChatbot.rates.rate')">
          <el-input v-model="form.rate" placeholder="205" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.rates.businessDate')">
          <el-date-picker v-model="form.business_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.rates.notes')">
          <el-input v-model="form.notes" type="textarea" rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">{{ t('adminChatbot.common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="save">{{ t('adminChatbot.rates.create') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  pricingExchangeRateCreateApi,
  pricingExchangeRateDeactivateApi,
  pricingExchangeRateListApi,
} from '@/api'

const { t } = useI18n()
const loading = ref(false)
const saving = ref(false)
const items = ref([])
const dialogOpen = ref(false)
const form = reactive({ rate: '205', business_date: '', notes: '' })

async function load() {
  loading.value = true
  try {
    const res = await pricingExchangeRateListApi({ page: 1, page_size: 50 })
    items.value = res.data.items || res.data || []
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    await pricingExchangeRateCreateApi({
      rate: form.rate,
      business_date: form.business_date || null,
      notes: form.notes,
      activate: true,
    })
    ElMessage.success(t('adminChatbot.rates.saved'))
    dialogOpen.value = false
    form.rate = '205'
    form.business_date = ''
    form.notes = ''
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  } finally {
    saving.value = false
  }
}

async function deactivate(row) {
  try {
    await pricingExchangeRateDeactivateApi(row.id)
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  }
}

onMounted(load)
</script>

<style scoped>
.page {
  padding: 16px 20px 32px;
}
.title-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}
.muted {
  color: var(--erp-muted);
  margin: 8px 0 16px;
  max-width: 800px;
  line-height: 1.5;
}
.empty {
  margin-top: 16px;
}
</style>
