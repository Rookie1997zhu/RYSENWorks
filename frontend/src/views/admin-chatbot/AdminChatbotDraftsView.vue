<template>
  <div class="page">
    <div class="title-row">
      <h2 class="page-title">{{ t('adminChatbot.drafts.title') }}</h2>
      <el-button type="primary" @click="openCreate">{{ t('adminChatbot.drafts.create') }}</el-button>
    </div>
    <p class="muted">{{ t('adminChatbot.drafts.hint') }}</p>

    <div class="toolbar">
      <el-select v-model="filters.status" clearable :placeholder="t('adminChatbot.drafts.status')" style="width: 150px" @change="load">
        <el-option v-for="s in statuses" :key="s" :label="t(`adminChatbot.drafts.statuses.${s}`)" :value="s" />
      </el-select>
      <el-select v-model="filters.category" clearable :placeholder="t('adminChatbot.drafts.category')" style="width: 150px" @change="load">
        <el-option v-for="c in categories" :key="c" :label="t(`adminChatbot.rules.categories.${c}`)" :value="c" />
      </el-select>
    </div>

    <el-table v-loading="loading" :data="items" stripe>
      <el-table-column prop="product_name" :label="t('adminChatbot.drafts.productName')" min-width="140" show-overflow-tooltip />
      <el-table-column :label="t('adminChatbot.drafts.category')" width="110">
        <template #default="{ row }">{{ t(`adminChatbot.rules.categories.${row.category}`) }}</template>
      </el-table-column>
      <el-table-column prop="cost_cny" :label="t('adminChatbot.drafts.costCny')" width="110" />
      <el-table-column prop="formula_krw" :label="t('adminChatbot.drafts.formulaKrw')" width="120" />
      <el-table-column prop="ai_suggested_krw" :label="t('adminChatbot.drafts.aiSuggestedKrw')" width="130" />
      <el-table-column :label="t('adminChatbot.drafts.aiStatus')" width="110">
        <template #default="{ row }">
          {{ row.ai_status ? t(`adminChatbot.drafts.aiStatuses.${row.ai_status}`) : '—' }}
        </template>
      </el-table-column>
      <el-table-column :label="t('adminChatbot.drafts.status')" width="120">
        <template #default="{ row }">{{ t(`adminChatbot.drafts.statuses.${row.status}`) }}</template>
      </el-table-column>
      <el-table-column :label="t('adminChatbot.common.actions')" width="280" fixed="right">
        <template #default="{ row }">
          <el-button text type="primary" :disabled="!canEdit(row)" @click="openEdit(row)">{{ t('adminChatbot.rules.edit') }}</el-button>
          <el-button text :disabled="!canEdit(row)" @click="submit(row)">{{ t('adminChatbot.drafts.submit') }}</el-button>
          <el-button text type="success" :disabled="row.status === 'approved'" @click="approve(row)">{{ t('adminChatbot.drafts.approve') }}</el-button>
          <el-button text type="danger" :disabled="row.status === 'approved'" @click="reject(row)">{{ t('adminChatbot.drafts.reject') }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <p v-if="!loading && items.length === 0" class="muted empty">{{ t('adminChatbot.drafts.empty') }}</p>

    <el-dialog v-model="dialogOpen" :title="t('adminChatbot.drafts.create')" width="640px">
      <el-form label-width="120px">
        <el-form-item :label="t('adminChatbot.drafts.productName')">
          <el-input v-model="form.product_name" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.drafts.spec')">
          <el-input v-model="form.spec_summary" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.drafts.qty')">
          <el-input v-model="form.qty" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.drafts.category')">
          <el-select v-model="form.category" style="width: 100%">
            <el-option v-for="c in categories" :key="c" :label="t(`adminChatbot.rules.categories.${c}`)" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('adminChatbot.drafts.costCny')">
          <el-input v-model="form.cost_cny" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.drafts.costDate')">
          <el-date-picker v-model="form.cost_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.drafts.withAi')">
          <el-switch v-model="form.with_ai" />
        </el-form-item>
      </el-form>

      <div class="ai-panel">
        <div class="ai-actions">
          <el-button :loading="suggesting" @click="runSuggest">{{ t('adminChatbot.drafts.generateAi') }}</el-button>
        </div>
        <p class="muted ai-note">{{ t('adminChatbot.drafts.aiDisclaimer') }}</p>
        <div v-if="aiPreview" class="ai-result">
          <h3>{{ t('adminChatbot.drafts.aiPreview') }}</h3>
          <div class="price-row">
            <span>{{ t('adminChatbot.drafts.formulaKrw') }}: {{ aiPreview.formula?.formula_krw || '—' }}</span>
            <span>{{ t('adminChatbot.drafts.aiSuggestedKrw') }}: {{ aiPreview.ai?.ai_suggested_krw || '—' }}</span>
          </div>
          <div class="meta-row">
            <span>{{ t('adminChatbot.drafts.aiStatus') }}:
              {{ aiPreview.ai?.ai_status ? t(`adminChatbot.drafts.aiStatuses.${aiPreview.ai.ai_status}`) : '—' }}
            </span>
            <span>{{ t('adminChatbot.drafts.aiConfidence') }}: {{ aiPreview.ai?.ai_confidence || '—' }}</span>
            <span>{{ t('adminChatbot.drafts.aiCandidates') }}: {{ (aiPreview.candidates_brief || []).length }}</span>
          </div>
          <p v-if="aiPreview.ai?.ai_rationale" class="rationale">{{ aiPreview.ai.ai_rationale }}</p>
          <div v-if="(aiPreview.ai?.ai_payload?.risks || []).length" class="risks">
            <span class="risk-label">{{ t('adminChatbot.drafts.aiRisks') }}:</span>
            <el-tag
              v-for="risk in aiPreview.ai.ai_payload.risks"
              :key="risk"
              size="small"
              type="warning"
              class="risk-tag"
            >{{ risk }}</el-tag>
          </div>
          <el-table
            v-if="(aiPreview.candidates_brief || []).length"
            :data="aiPreview.candidates_brief.slice(0, 8)"
            size="small"
            class="cand-table"
          >
            <el-table-column prop="product_name" :label="t('adminChatbot.drafts.productName')" min-width="120" show-overflow-tooltip />
            <el-table-column prop="unit_price" :label="t('adminChatbot.drafts.aiSuggestedKrw')" width="110" />
            <el-table-column prop="currency" width="70" />
            <el-table-column width="100">
              <template #default="{ row }">
                <el-tag v-if="row.cross_customer" size="small" type="info">{{ t('adminChatbot.drafts.crossCustomer') }}</el-tag>
                <el-tag v-if="row.unreviewed_risk" size="small" type="warning">{{ t('adminChatbot.drafts.unreviewed') }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </div>

      <template #footer>
        <el-button @click="dialogOpen = false">{{ t('adminChatbot.common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="save">{{ t('adminChatbot.rules.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  pricingQuoteDraftApproveApi,
  pricingQuoteDraftCreateApi,
  pricingQuoteDraftListApi,
  pricingQuoteDraftRejectApi,
  pricingQuoteDraftSubmitApi,
  pricingQuoteDraftSuggestApi,
  pricingQuoteDraftUpdateApi,
} from '@/api'

const { t } = useI18n()
const categories = ['general_bom', 'pvc', 'pcb']
const statuses = ['draft', 'pending_approval', 'approved', 'rejected']
const loading = ref(false)
const saving = ref(false)
const suggesting = ref(false)
const items = ref([])
const filters = reactive({ status: '', category: '' })
const dialogOpen = ref(false)
const aiPreview = ref(null)
const form = reactive({
  id: null,
  product_name: '',
  spec_summary: '',
  qty: '',
  category: 'pcb',
  cost_cny: '100',
  cost_date: '',
  with_ai: true,
})

function canEdit(row) {
  return row.status === 'draft' || row.status === 'rejected'
}

async function load() {
  loading.value = true
  try {
    const res = await pricingQuoteDraftListApi({
      page: 1,
      page_size: 50,
      status: filters.status || undefined,
      category: filters.category || undefined,
    })
    items.value = res.data.items || res.data || []
  } finally {
    loading.value = false
  }
}

function openCreate() {
  form.id = null
  form.product_name = ''
  form.spec_summary = ''
  form.qty = ''
  form.category = 'pcb'
  form.cost_cny = '100'
  form.cost_date = ''
  form.with_ai = true
  aiPreview.value = null
  dialogOpen.value = true
}

function openEdit(row) {
  form.id = row.id
  form.product_name = row.product_name || ''
  form.spec_summary = row.spec_summary || ''
  form.qty = row.qty == null ? '' : String(row.qty)
  form.category = row.category
  form.cost_cny = String(row.cost_cny)
  form.cost_date = row.cost_date || ''
  form.with_ai = false
  aiPreview.value = null
  dialogOpen.value = true
}

function payload() {
  return {
    product_name: form.product_name,
    spec_summary: form.spec_summary,
    qty: form.qty || null,
    category: form.category,
    cost_cny: form.cost_cny,
    cost_date: form.cost_date || null,
    with_ai: form.with_ai,
  }
}

async function runSuggest() {
  suggesting.value = true
  try {
    const res = await pricingQuoteDraftSuggestApi(payload())
    aiPreview.value = res.data
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  } finally {
    suggesting.value = false
  }
}

async function save() {
  saving.value = true
  try {
    if (form.id) {
      await pricingQuoteDraftUpdateApi(form.id, payload())
    } else {
      await pricingQuoteDraftCreateApi(payload())
    }
    ElMessage.success(t('adminChatbot.drafts.saved'))
    dialogOpen.value = false
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  } finally {
    saving.value = false
  }
}

async function submit(row) {
  try {
    await pricingQuoteDraftSubmitApi(row.id)
    ElMessage.success(t('adminChatbot.drafts.submitted'))
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  }
}

async function approve(row) {
  try {
    await pricingQuoteDraftApproveApi(row.id)
    ElMessage.success(t('adminChatbot.drafts.approved'))
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  }
}

async function reject(row) {
  try {
    await pricingQuoteDraftRejectApi(row.id, { review_notes: 'rejected' })
    ElMessage.success(t('adminChatbot.drafts.rejected'))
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
.toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.empty {
  margin-top: 16px;
}
.ai-panel {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}
.ai-actions {
  margin-bottom: 4px;
}
.ai-note {
  margin: 4px 0 12px;
  font-size: 12px;
}
.ai-result h3 {
  margin: 0 0 8px;
  font-size: 14px;
}
.price-row,
.meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 8px;
  font-size: 13px;
}
.rationale {
  margin: 0 0 8px;
  font-size: 13px;
  line-height: 1.45;
}
.risks {
  margin-bottom: 8px;
}
.risk-label {
  margin-right: 6px;
  font-size: 13px;
}
.risk-tag {
  margin-right: 4px;
}
.cand-table {
  margin-top: 8px;
}
</style>
