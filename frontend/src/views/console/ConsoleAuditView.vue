<template>
  <div class="page console-page">
    <section class="panel">
      <div class="filters">
        <el-select v-model="filters.days" size="small" style="width: 120px" @change="reload">
          <el-option v-for="option in RANGE_OPTIONS" :key="option" :value="option" :label="t('console.analytics.rangeDays', { n: option })" />
        </el-select>
        <el-select
          v-model="filters.target_type"
          size="small"
          clearable
          style="width: 150px"
          :placeholder="t('console.audit.targetType')"
          @change="reload"
        >
          <el-option v-for="type in TARGET_TYPES" :key="type" :value="type" :label="t(`console.audit.targets.${type}`)" />
        </el-select>
        <el-select
          v-model="filters.action"
          size="small"
          clearable
          style="width: 130px"
          :placeholder="t('console.audit.action')"
          @change="reload"
        >
          <el-option v-for="action in ACTIONS" :key="action" :value="action" :label="t(`console.audit.actions.${action}`)" />
        </el-select>
        <el-input
          v-model="filters.search"
          size="small"
          clearable
          style="width: 240px"
          :placeholder="t('console.audit.searchPlaceholder')"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-button size="small" :loading="loading" @click="load">{{ t('common.refresh') }}</el-button>
      </div>
      <div class="table-scroll">
        <el-table :data="items" v-loading="loading" size="small" row-key="id" :empty-text="t('console.common.noData')">
          <el-table-column type="expand" width="36">
            <template #default="{ row }">
              <div class="changes">
                <div v-if="!changeRows(row).length" class="muted">{{ t('console.audit.noChanges') }}</div>
                <div v-for="change in changeRows(row)" :key="change.field" class="change-row">
                  <span class="change-field">{{ change.field }}</span>
                  <span class="change-before">{{ change.before }}</span>
                  <span class="change-arrow">→</span>
                  <span class="change-after">{{ change.after }}</span>
                </div>
                <div v-if="row.request_id" class="muted request-id">request_id: {{ row.request_id }}</div>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.time')" width="170">
            <template #default="{ row }">{{ formatDateTime(row.created_at, locale) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.audit.actor')" prop="actor_name" width="120" />
          <el-table-column :label="t('console.audit.action')" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="ACTION_TAG[row.action] || 'info'">{{ actionLabel(row.action) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.audit.targetType')" width="130">
            <template #default="{ row }">{{ targetLabel(row.target_type) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.audit.target')" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">{{ row.target_label || row.target_id || '-' }}</template>
          </el-table-column>
          <el-table-column :label="t('console.audit.order')" width="140">
            <template #default="{ row }">{{ row.order_no || '-' }}</template>
          </el-table-column>
          <el-table-column :label="t('console.audit.changeCount')" width="90">
            <template #default="{ row }">{{ Object.keys(row.changes || {}).length }}</template>
          </el-table-column>
          <el-table-column label="IP" prop="ip" width="130" />
        </el-table>
      </div>
      <el-pagination
        class="pager"
        layout="total, prev, pager, next"
        :total="total"
        :page-size="PAGE_SIZE"
        :current-page="page"
        @current-change="onPageChange"
      />
    </section>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { consoleAuditLogListApi } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

const RANGE_OPTIONS = [7, 30, 90, 365]
const ACTIONS = ['create', 'update', 'delete', 'reset_password', 'force_logout']
const TARGET_TYPES = [
  'order',
  'ordermilestone',
  'proformainvoice',
  'bom',
  'user',
  'stage_file_permission',
  'companyprofile',
  'freightrate',
  'system_setting',
  'approval',
  'release_job',
  'role_permission',
  'export',
]
const ACTION_TAG = { create: 'success', update: 'primary', delete: 'danger', reset_password: 'warning', force_logout: 'warning' }
const PAGE_SIZE = 20

const { t, te, locale } = useI18n()

const filters = reactive({ days: 30, target_type: '', action: '', search: '' })
const items = ref([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)

function actionLabel(action) {
  const path = `console.audit.actions.${action}`
  return te(path) ? t(path) : action
}

function targetLabel(type) {
  const path = `console.audit.targets.${type}`
  return te(path) ? t(path) : type
}

function displayValue(value) {
  if (value === null || value === undefined || value === '') return t('console.audit.empty')
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function changeRows(row) {
  return Object.entries(row.changes || {}).map(([field, pair]) => {
    const [before, after] = Array.isArray(pair) ? pair : [undefined, pair]
    return { field, before: displayValue(before), after: displayValue(after) }
  })
}

async function load() {
  loading.value = true
  try {
    const res = await consoleAuditLogListApi({
      page: page.value,
      page_size: PAGE_SIZE,
      days: filters.days,
      target_type: filters.target_type || undefined,
      action: filters.action || undefined,
      search: filters.search.trim() || undefined,
    })
    items.value = res.data.items
    total.value = res.data.pagination.count
  } catch (error) {
    ElMessage.error(error?.message || t('common.loadFailed'))
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function onPageChange(value) {
  page.value = value
  load()
}

onMounted(load)
</script>

<style scoped>
.filters {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.pager {
  margin-top: 12px;
  justify-content: flex-end;
}
.changes {
  padding: 8px 16px 8px 48px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}
.change-row {
  display: grid;
  grid-template-columns: minmax(140px, 220px) 1fr auto 1fr;
  gap: 10px;
  align-items: start;
}
.change-field {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  color: var(--erp-muted);
}
.change-before {
  color: var(--el-color-danger);
  text-decoration: line-through;
  word-break: break-all;
}
.change-after {
  color: var(--el-color-success);
  word-break: break-all;
}
.change-arrow {
  color: var(--erp-muted);
}
.request-id {
  font-size: 12px;
}
</style>
