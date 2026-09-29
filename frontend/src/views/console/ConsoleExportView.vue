<template>
  <div class="page console-page">
    <section v-for="card in cards" :key="card.kind" class="panel">
      <h3 class="panel-title">{{ t(card.title) }}</h3>
      <div class="filters">
        <el-date-picker
          v-model="card.range"
          type="daterange"
          value-format="YYYY-MM-DD"
          :start-placeholder="t('console.export.start')"
          :end-placeholder="t('console.export.end')"
          size="small"
        />
        <el-select
          v-if="card.kind === 'audit-logs'"
          v-model="card.filters.target_type"
          clearable
          size="small"
          style="width: 160px"
          :placeholder="t('console.audit.targetType')"
        >
          <el-option v-for="type in TARGET_TYPES" :key="type" :value="type" :label="targetLabel(type)" />
        </el-select>
        <el-select
          v-if="card.kind === 'audit-logs'"
          v-model="card.filters.action"
          clearable
          size="small"
          style="width: 140px"
          :placeholder="t('console.audit.action')"
        >
          <el-option v-for="action in ACTIONS" :key="action" :value="action" :label="actionLabel(action)" />
        </el-select>
        <el-select
          v-if="card.kind === 'login-logs'"
          v-model="card.filters.success"
          clearable
          size="small"
          style="width: 120px"
          :placeholder="t('console.loginLogs.result')"
        >
          <el-option value="true" :label="t('console.loginLogs.success')" />
          <el-option value="false" :label="t('console.loginLogs.failed')" />
        </el-select>
        <el-select
          v-if="card.kind === 'approvals'"
          v-model="card.filters.form_type"
          clearable
          size="small"
          style="width: 160px"
          :placeholder="t('console.export.formType')"
        >
          <el-option v-for="type in FORM_TYPES" :key="type" :value="type" :label="t(`approval.types.${type}`)" />
        </el-select>
        <el-select
          v-if="card.kind === 'approvals'"
          v-model="card.filters.status"
          clearable
          size="small"
          style="width: 140px"
          :placeholder="t('console.export.status')"
        >
          <el-option v-for="status in STATUSES" :key="status" :value="status" :label="t(`approval.statuses.${status}`)" />
        </el-select>
        <el-input
          v-model="card.filters.search"
          clearable
          size="small"
          style="width: 200px"
          :placeholder="t('console.export.search')"
        />
        <el-button size="small" type="primary" :loading="card.loading" @click="download(card)">
          {{ t('console.export.download') }}
        </el-button>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">{{ t('console.export.recent') }}</h3>
        <el-button size="small" :loading="recentLoading" @click="loadRecent">{{ t('common.refresh') }}</el-button>
      </div>
      <div class="table-scroll">
        <el-table :data="recent" v-loading="recentLoading" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.analytics.col.time')" width="170">
            <template #default="{ row }">{{ formatDateTime(row.created_at, locale) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.audit.actor')" prop="actor_name" width="120" />
          <el-table-column :label="t('console.export.kind')" min-width="140">
            <template #default="{ row }">{{ kindLabel(row.changes?.kind?.[1] || row.target_label) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.export.range')" min-width="200">
            <template #default="{ row }">
              {{ row.changes?.start_date?.[1] || '' }} ~ {{ row.changes?.end_date?.[1] || '' }}
            </template>
          </el-table-column>
          <el-table-column :label="t('console.export.rows')" width="100">
            <template #default="{ row }">{{ row.changes?.rows?.[1] ?? '-' }}</template>
          </el-table-column>
        </el-table>
      </div>
    </section>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { consoleAuditLogListApi, consoleExportDownload } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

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
const ACTIONS = ['create', 'update', 'delete', 'reset_password', 'force_logout']
const FORM_TYPES = ['leave', 'sick_leave', 'incident', 'expense', 'proposal']
const STATUSES = ['pending', 'approved', 'rejected', 'withdrawn']

const { t, te, locale } = useI18n()

function emptyCard(kind, title) {
  return reactive({
    kind,
    title,
    range: [],
    loading: false,
    filters: { target_type: '', action: '', success: '', form_type: '', status: '', search: '' },
  })
}

const cards = [
  emptyCard('audit-logs', 'console.export.audit'),
  emptyCard('login-logs', 'console.export.login'),
  emptyCard('approvals', 'console.export.approvals'),
]

const recent = ref([])
const recentLoading = ref(false)

function actionLabel(action) {
  const path = `console.audit.actions.${action}`
  return te(path) ? t(path) : action
}

function targetLabel(type) {
  const path = `console.audit.targets.${type}`
  return te(path) ? t(path) : type
}

function kindLabel(kind) {
  const path = `console.export.kinds.${kind}`
  return te(path) ? t(path) : kind || '-'
}

function messageOf(error) {
  if (locale.value !== 'zh-CN' && error?.code && te(`errors.${error.code}`)) return t(`errors.${error.code}`)
  return error?.message || t('common.loadFailed')
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

async function download(card) {
  if (!card.range || card.range.length !== 2) {
    ElMessage.warning(t('console.export.rangeRequired'))
    return
  }
  card.loading = true
  try {
    const params = {
      start_date: card.range[0],
      end_date: card.range[1],
      lang: locale.value,
    }
    Object.entries(card.filters).forEach(([key, value]) => {
      if (value) params[key] = value
    })
    const blob = await consoleExportDownload(card.kind, params)
    saveBlob(blob, `${card.kind}.xlsx`)
    ElMessage.success(t('console.export.done'))
    loadRecent()
  } catch (error) {
    ElMessage.error(messageOf(error))
  } finally {
    card.loading = false
  }
}

async function loadRecent() {
  recentLoading.value = true
  try {
    const res = await consoleAuditLogListApi({ target_type: 'export', days: 365, page: 1, page_size: 20 })
    recent.value = res.data.items || []
  } catch (error) {
    ElMessage.error(error?.message || t('common.loadFailed'))
  } finally {
    recentLoading.value = false
  }
}

onMounted(loadRecent)
</script>

<style scoped>
.console-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.panel-title {
  margin: 0 0 12px;
  font-size: 15px;
}
.panel-head .panel-title {
  margin: 0;
}
</style>
