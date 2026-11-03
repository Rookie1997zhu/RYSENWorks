<template>
  <div class="page">
    <div class="title-row">
      <h2 class="page-title">{{ t('adminChatbot.rules.title') }}</h2>
      <el-button type="primary" @click="openCreate">{{ t('adminChatbot.rules.create') }}</el-button>
    </div>
    <p class="muted">{{ t('adminChatbot.rules.hint') }}</p>

    <div class="toolbar">
      <el-select v-model="filters.category" clearable :placeholder="t('adminChatbot.rules.category')" style="width: 160px" @change="load">
        <el-option v-for="c in categories" :key="c" :label="t(`adminChatbot.rules.categories.${c}`)" :value="c" />
      </el-select>
      <el-input v-model="previewCost" :placeholder="t('adminChatbot.rules.previewCost')" style="width: 160px" />
      <el-button :loading="previewing" @click="runPreview">{{ t('adminChatbot.rules.preview') }}</el-button>
      <span v-if="previewKrw != null" class="preview">{{ t('adminChatbot.rules.previewResult') }}: {{ previewKrw }}</span>
    </div>

    <el-table v-loading="loading" :data="items" stripe>
      <el-table-column prop="name" :label="t('adminChatbot.rules.name')" min-width="160" />
      <el-table-column :label="t('adminChatbot.rules.category')" width="120">
        <template #default="{ row }">{{ t(`adminChatbot.rules.categories.${row.category}`) }}</template>
      </el-table-column>
      <el-table-column prop="current_markup_rate" :label="t('adminChatbot.rules.markupRate')" width="100" />
      <el-table-column prop="current_priority" :label="t('adminChatbot.rules.priority')" width="90" />
      <el-table-column prop="current_version_number" :label="t('adminChatbot.rules.version')" width="80" />
      <el-table-column :label="t('adminChatbot.rules.lifecycle')" width="100">
        <template #default="{ row }">{{ t(`adminChatbot.rules.lifecycles.${row.lifecycle}`) }}</template>
      </el-table-column>
      <el-table-column :label="t('adminChatbot.common.actions')" width="180" fixed="right">
        <template #default="{ row }">
          <el-button text type="primary" @click="openEdit(row)">{{ t('adminChatbot.rules.edit') }}</el-button>
          <el-button text type="success" :disabled="row.lifecycle === 'published' && !needsPublish(row)" @click="publish(row)">
            {{ t('adminChatbot.rules.publish') }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>
    <p v-if="!loading && items.length === 0" class="muted empty">{{ t('adminChatbot.rules.empty') }}</p>

    <el-dialog v-model="dialogOpen" :title="form.id ? t('adminChatbot.rules.edit') : t('adminChatbot.rules.create')" width="520px">
      <el-form label-width="110px">
        <el-form-item :label="t('adminChatbot.rules.name')">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.rules.category')">
          <el-select v-model="form.category" style="width: 100%">
            <el-option v-for="c in categories" :key="c" :label="t(`adminChatbot.rules.categories.${c}`)" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('adminChatbot.rules.markupRate')">
          <el-input v-model="form.markup_rate" placeholder="0.38" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.rules.priority')">
          <el-input v-model="form.priority" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.rules.notes')">
          <el-input v-model="form.notes" type="textarea" rows="2" />
        </el-form-item>
        <el-form-item :label="t('adminChatbot.rules.changeReason')">
          <el-input v-model="form.change_reason" />
        </el-form-item>
      </el-form>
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
  pricingQuoteDraftCalculateApi,
  pricingRuleCreateApi,
  pricingRuleListApi,
  pricingRulePublishApi,
  pricingRuleUpdateApi,
} from '@/api'

const { t } = useI18n()
const categories = ['general_bom', 'pvc', 'pcb']
const loading = ref(false)
const saving = ref(false)
const previewing = ref(false)
const items = ref([])
const filters = reactive({ category: '' })
const previewCost = ref('100')
const previewKrw = ref(null)
const dialogOpen = ref(false)
const form = reactive({
  id: null,
  name: '',
  category: 'general_bom',
  markup_rate: '0.38',
  priority: '100',
  notes: '',
  change_reason: '',
})

function needsPublish(row) {
  return row.lifecycle === 'draft'
}

async function load() {
  loading.value = true
  try {
    const res = await pricingRuleListApi({
      page: 1,
      page_size: 100,
      category: filters.category || undefined,
    })
    items.value = res.data.items || res.data || []
  } finally {
    loading.value = false
  }
}

function openCreate() {
  form.id = null
  form.name = ''
  form.category = 'general_bom'
  form.markup_rate = '0.38'
  form.priority = '100'
  form.notes = ''
  form.change_reason = ''
  dialogOpen.value = true
}

function openEdit(row) {
  form.id = row.id
  form.name = row.name
  form.category = row.category
  form.markup_rate = row.current_markup_rate || '0.38'
  form.priority = String(row.current_priority || 100)
  form.notes = ''
  form.change_reason = ''
  dialogOpen.value = true
}

async function save() {
  saving.value = true
  try {
    const payload = {
      name: form.name,
      category: form.category,
      markup_rate: form.markup_rate,
      priority: Number(form.priority) || 100,
      notes: form.notes,
      change_reason: form.change_reason,
    }
    if (form.id) {
      await pricingRuleUpdateApi(form.id, payload)
    } else {
      await pricingRuleCreateApi(payload)
    }
    ElMessage.success(t('adminChatbot.rules.saved'))
    dialogOpen.value = false
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  } finally {
    saving.value = false
  }
}

async function publish(row) {
  try {
    await pricingRulePublishApi(row.id, { change_reason: 'publish from ui' })
    ElMessage.success(t('adminChatbot.rules.published'))
    await load()
  } catch (err) {
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  }
}

async function runPreview() {
  const category = filters.category || items.value[0]?.category
  if (!category) return
  previewing.value = true
  try {
    const res = await pricingQuoteDraftCalculateApi({
      cost_cny: previewCost.value || '100',
      category,
    })
    previewKrw.value = res.data.formula_krw
  } catch (err) {
    previewKrw.value = null
    ElMessage.error(err?.response?.data?.message || err?.message || 'error')
  } finally {
    previewing.value = false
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
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
  align-items: center;
}
.preview {
  font-weight: 600;
}
.empty {
  margin-top: 16px;
}
</style>
