<template>
  <div class="page console-page">
    <div class="toolbar">
      <span class="muted">{{ statusLabel }}</span>
      <el-button size="small" :loading="loading" @click="load">{{ t('common.refresh') }}</el-button>
      <el-button size="small" type="primary" :loading="scanning" @click="rescan">
        {{ t('console.storage.rescan') }}
      </el-button>
    </div>
    <p class="muted">{{ t('console.storage.hint') }}</p>

    <section class="stat-grid" v-loading="loading">
      <div class="stat-card">
        <span class="stat-label">{{ t('console.storage.total') }}</span>
        <span class="stat-value">{{ formatBytes(summary.total_bytes) }}</span>
        <span class="stat-sub">{{ t('console.storage.objectCount', { n: summary.object_count || 0 }) }}</span>
      </div>
      <div class="stat-card">
        <span class="stat-label">{{ t('console.storage.orphans') }}</span>
        <span class="stat-value">{{ summary.orphans?.count || 0 }}</span>
        <span class="stat-sub">{{ formatBytes(summary.orphans?.bytes) }}</span>
      </div>
    </section>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.storage.byPrefix') }}</h3>
      <div class="table-scroll">
        <el-table :data="summary.prefixes || []" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.storage.prefix')" min-width="160">
            <template #default="{ row }">{{ prefixLabel(row.prefix) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.storage.size')" width="140">
            <template #default="{ row }">{{ formatBytes(row.bytes) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.storage.count')" prop="count" width="100" />
        </el-table>
      </div>
    </section>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.storage.largeFiles') }}</h3>
      <div class="table-scroll">
        <el-table :data="summary.large_files || []" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.storage.key')" prop="key" min-width="280" show-overflow-tooltip />
          <el-table-column :label="t('console.storage.size')" width="140">
            <template #default="{ row }">{{ formatBytes(row.bytes) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.storage.order')" prop="order_no" width="140" />
        </el-table>
      </div>
    </section>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.storage.orphanList') }}</h3>
      <div class="table-scroll">
        <el-table :data="summary.orphans?.items || []" size="small" :empty-text="t('console.storage.noOrphans')">
          <el-table-column :label="t('console.storage.key')" prop="key" min-width="280" show-overflow-tooltip />
          <el-table-column :label="t('console.storage.size')" width="140">
            <template #default="{ row }">{{ formatBytes(row.bytes) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.storage.modifiedAt')" width="180">
            <template #default="{ row }">{{ formatDateTime(row.modified_at, locale) }}</template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.storage.history') }}</h3>
      <div class="table-scroll">
        <el-table :data="history" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.storage.date')" prop="date" width="140" />
          <el-table-column :label="t('console.storage.total')" width="160">
            <template #default="{ row }">{{ formatBytes(row.total_bytes) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.storage.count')" prop="object_count" width="120" />
        </el-table>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { consoleStorageReportApi, consoleStorageScanApi } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

const { t, te, locale } = useI18n()
const loading = ref(false)
const scanning = ref(false)
const report = ref(null)
const history = ref([])

const summary = computed(() => report.value?.summary || {})

const statusLabel = computed(() => {
  if (!report.value) return t('console.storage.none')
  const status = t(`console.storage.status.${report.value.status}`)
  const at = report.value.finished_at || report.value.started_at
  return at ? `${status} ${formatDateTime(at, locale.value)}` : status
})

function formatBytes(value) {
  if (value == null) return '-'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let size = Number(value)
  let index = 0
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024
    index += 1
  }
  return `${index ? size.toFixed(1) : Math.round(size)} ${units[index]}`
}

function prefixLabel(prefix) {
  const path = `console.storage.prefixes.${prefix}`
  return te(path) ? t(path) : prefix
}

function showError(error) {
  ElMessage.error(error?.message || t('common.loadFailed'))
}

async function load() {
  loading.value = true
  try {
    const res = await consoleStorageReportApi()
    report.value = res.data.report
    history.value = res.data.history || []
  } catch (error) {
    showError(error)
  } finally {
    loading.value = false
  }
}

async function rescan() {
  scanning.value = true
  try {
    await consoleStorageScanApi()
    ElMessage.success(t('console.storage.queued'))
    await load()
  } catch (error) {
    showError(error)
  } finally {
    scanning.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.console-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 12px;
}
.stat-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 16px;
  background: #fff;
  border: 1px solid var(--erp-border);
  border-radius: var(--erp-radius-md);
}
.stat-label,
.stat-sub {
  font-size: 12px;
  color: var(--erp-muted);
}
.stat-value {
  font-size: 22px;
  font-weight: 700;
}
</style>
