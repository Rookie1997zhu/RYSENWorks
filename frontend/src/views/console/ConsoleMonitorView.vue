<template>
  <div class="page console-page">
    <div class="toolbar">
      <span class="muted">{{ t('console.monitor.checkedAt') }} {{ checkedAtLabel }}</span>
      <el-button size="small" :loading="healthLoading || queueLoading" @click="reloadAll">
        {{ t('common.refresh') }}
      </el-button>
    </div>

    <section class="service-grid" v-loading="healthLoading">
      <div v-for="(service, name) in health?.services || {}" :key="name" class="service-card" :class="{ bad: !service.ok }">
        <div class="service-head">
          <span class="dot" />
          <span class="service-name">{{ t(`console.monitor.service.${name}`) }}</span>
          <span class="service-state">{{ service.ok ? t('console.monitor.ok') : t('console.monitor.bad') }}</span>
        </div>
        <span class="service-detail">{{ serviceDetail(name, service) }}</span>
      </div>
      <div class="service-card" :class="{ bad: backupStale }">
        <div class="service-head">
          <span class="dot" />
          <span class="service-name">{{ t('console.monitor.backup') }}</span>
          <span class="service-state">{{ backupStale ? t('console.monitor.bad') : t('console.monitor.ok') }}</span>
        </div>
        <span class="service-detail">{{ backupDetail }}</span>
      </div>
    </section>

    <section v-if="lastRuns.length" class="panel">
      <h3 class="panel-title">{{ t('console.monitor.schedulerJobs') }}</h3>
      <div class="table-scroll">
        <el-table :data="lastRuns" size="small">
          <el-table-column :label="t('console.monitor.job')" min-width="160">
            <template #default="{ row }">{{ jobLabel(row.name) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.lastRunAt')" width="170">
            <template #default="{ row }">{{ formatDateTime(row.at, locale) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.loginLogs.result')" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.ok ? 'success' : 'danger'">
                {{ row.ok ? t('console.monitor.ok') : t('console.monitor.bad') }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.detail')" prop="detail" min-width="260" show-overflow-tooltip />
        </el-table>
      </div>
    </section>

    <section class="panel" v-loading="queueLoading">
      <h3 class="panel-title">{{ t('console.monitor.queues') }}</h3>
      <div class="table-scroll">
        <el-table :data="queues.queues" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.monitor.queue')" prop="name" width="120" />
          <el-table-column :label="t('console.monitor.queued')" prop="queued" width="100" />
          <el-table-column :label="t('console.monitor.started')" prop="started" width="100" />
          <el-table-column :label="t('console.monitor.failed')" width="100">
            <template #default="{ row }">
              <span :class="{ 'text-danger': row.failed > 0 }">{{ row.failed }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.scheduled')" prop="scheduled" width="100" />
          <el-table-column :label="t('console.monitor.deferred')" prop="deferred" width="100" />
        </el-table>
      </div>
      <h4 class="sub-title">{{ t('console.monitor.workers') }}</h4>
      <div class="table-scroll">
        <el-table :data="queues.workers" size="small" :empty-text="t('console.monitor.noWorker')">
          <el-table-column :label="t('console.monitor.worker')" prop="name" min-width="200" show-overflow-tooltip />
          <el-table-column :label="t('console.monitor.state')" prop="state" width="100" />
          <el-table-column :label="t('console.monitor.queue')" width="140">
            <template #default="{ row }">{{ row.queues.join(', ') }}</template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.heartbeat')" width="170">
            <template #default="{ row }">{{ row.last_heartbeat ? formatDateTime(row.last_heartbeat, locale) : '-' }}</template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.currentJob')" prop="current_job" min-width="200" show-overflow-tooltip />
        </el-table>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">{{ t('console.monitor.failedJobs') }}</h3>
        <el-radio-group v-model="failedQueue" size="small" @change="loadFailedJobs">
          <el-radio-button v-for="queue in queueNames" :key="queue" :value="queue">{{ queue }}</el-radio-button>
        </el-radio-group>
      </div>
      <div class="table-scroll">
        <el-table :data="failedJobItems" v-loading="failedLoading" size="small" :empty-text="t('console.monitor.noFailedJobs')">
          <el-table-column :label="t('console.monitor.endedAt')" width="170">
            <template #default="{ row }">{{ row.ended_at ? formatDateTime(row.ended_at, locale) : '-' }}</template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.func')" prop="func_name" min-width="220" show-overflow-tooltip />
          <el-table-column :label="t('console.monitor.args')" prop="args" min-width="120" show-overflow-tooltip />
          <el-table-column :label="t('console.monitor.error')" prop="error" min-width="260" show-overflow-tooltip />
          <el-table-column :label="t('common.actions')" width="110" fixed="right">
            <template #default="{ row }">
              <el-button size="small" :loading="busyKey === `job:${row.id}`" @click="requeueJob(row)">
                {{ t('console.monitor.requeue') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">{{ t('console.monitor.documentFailures') }}</h3>
        <el-button size="small" :loading="documentLoading" @click="loadDocumentFailures">{{ t('common.refresh') }}</el-button>
      </div>
      <div class="table-scroll">
        <el-table :data="documentItems" v-loading="documentLoading" size="small" :empty-text="t('console.monitor.noDocumentFailures')">
          <el-table-column :label="t('console.monitor.updatedAt')" width="170">
            <template #default="{ row }">{{ formatDateTime(row.updated_at, locale) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.kind')" width="110">
            <template #default="{ row }">{{ t(`console.monitor.kinds.${row.kind}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.order')" width="130">
            <template #default="{ row }">
              <router-link v-if="row.order_id" :to="{ name: 'order-detail', params: { id: row.order_id } }">
                {{ row.order_no }}
              </router-link>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.monitor.document')" prop="label" min-width="140" show-overflow-tooltip />
          <el-table-column :label="t('console.monitor.error')" prop="error" min-width="260" show-overflow-tooltip />
          <el-table-column :label="t('common.actions')" width="110" fixed="right">
            <template #default="{ row }">
              <el-button size="small" :loading="busyKey === `doc:${row.kind}:${row.id}`" @click="retryDocument(row)">
                {{ t('console.monitor.retry') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  consoleDocumentFailureListApi,
  consoleDocumentRetryApi,
  consoleFailedJobListApi,
  consoleFailedJobRequeueApi,
  consoleMonitorHealthApi,
  consoleMonitorQueueApi,
} from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

const BACKUP_STALE_HOURS = 36

const { t, te, locale } = useI18n()

const health = ref(null)
const healthLoading = ref(false)
const queues = ref({ queues: [], workers: [] })
const queueLoading = ref(false)
const failedQueue = ref('pdf')
const failedJobItems = ref([])
const failedLoading = ref(false)
const documentItems = ref([])
const documentLoading = ref(false)
const busyKey = ref('')

const queueNames = computed(() => {
  const names = queues.value.queues.map((queue) => queue.name)
  return names.length ? names : ['pdf', 'notify']
})

const checkedAtLabel = computed(() => (health.value ? formatDateTime(health.value.checked_at, locale.value) : '-'))

const lastRuns = computed(() => {
  const runs = health.value?.scheduler?.last_runs || {}
  return Object.entries(runs).map(([name, run]) => ({ name, ...run }))
})

const backupStale = computed(() => {
  const latest = health.value?.backup?.latest
  return !latest || latest.age_hours > BACKUP_STALE_HOURS
})

const backupDetail = computed(() => {
  const backup = health.value?.backup
  if (!backup) return '-'
  if (!backup.available) return t('console.monitor.backupNotMounted', { path: backup.path })
  if (!backup.latest) return t('console.monitor.backupNone')
  return t('console.monitor.backupLatest', {
    time: formatDateTime(backup.latest.modified_at, locale.value),
    hours: backup.latest.age_hours,
  })
})

function serviceDetail(name, service) {
  if (name === 'scheduler') {
    const nextRun = health.value?.scheduler?.heartbeat?.next_run_at
    if (!service.ok) return t('console.monitor.schedulerStale')
    return nextRun ? t('console.monitor.nextRun', { time: formatDateTime(nextRun, locale.value) }) : ''
  }
  if (!service.ok) return service.detail
  return `${service.latency_ms}ms${service.detail ? ` · ${service.detail}` : ''}`
}

function jobLabel(name) {
  const path = `console.monitor.jobs.${name}`
  return te(path) ? t(path) : name
}

function showError(error) {
  ElMessage.error(error?.message || t('common.loadFailed'))
}

async function loadHealth() {
  healthLoading.value = true
  try {
    health.value = (await consoleMonitorHealthApi()).data
  } catch (error) {
    showError(error)
  } finally {
    healthLoading.value = false
  }
}

async function loadQueues() {
  queueLoading.value = true
  try {
    queues.value = (await consoleMonitorQueueApi()).data
  } catch (error) {
    showError(error)
  } finally {
    queueLoading.value = false
  }
}

async function loadFailedJobs() {
  failedLoading.value = true
  try {
    failedJobItems.value = (await consoleFailedJobListApi(failedQueue.value)).data.items
  } catch (error) {
    showError(error)
  } finally {
    failedLoading.value = false
  }
}

async function loadDocumentFailures() {
  documentLoading.value = true
  try {
    documentItems.value = (await consoleDocumentFailureListApi()).data.items
  } catch (error) {
    showError(error)
  } finally {
    documentLoading.value = false
  }
}

async function requeueJob(row) {
  busyKey.value = `job:${row.id}`
  try {
    await consoleFailedJobRequeueApi(row.queue, row.id)
    ElMessage.success(t('console.monitor.requeued'))
    await Promise.all([loadFailedJobs(), loadQueues()])
  } catch (error) {
    showError(error)
  } finally {
    busyKey.value = ''
  }
}

async function retryDocument(row) {
  busyKey.value = `doc:${row.kind}:${row.id}`
  try {
    await consoleDocumentRetryApi(row.kind, row.id)
    ElMessage.success(t('console.monitor.retried'))
    await loadDocumentFailures()
  } catch (error) {
    showError(error)
  } finally {
    busyKey.value = ''
  }
}

function reloadAll() {
  loadHealth()
  loadQueues()
  loadFailedJobs()
  loadDocumentFailures()
}

onMounted(reloadAll)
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
  justify-content: space-between;
  gap: 12px;
}
.service-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
}
.service-card {
  --state-color: #16a34a;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 16px;
  background: #fff;
  border: 1px solid var(--erp-border);
  border-radius: var(--erp-radius-md);
}
.service-card.bad {
  --state-color: #dc2626;
  border-color: #fecaca;
  background: #fef2f2;
}
.service-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--state-color);
}
.service-name {
  font-weight: 600;
}
.service-state {
  margin-left: auto;
  font-size: 12px;
  color: var(--state-color);
}
.service-detail {
  font-size: 12px;
  color: var(--erp-muted);
  word-break: break-all;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.panel-title {
  margin: 0 0 8px;
  font-size: 15px;
}
.panel-head .panel-title {
  margin: 0;
}
.sub-title {
  margin: 16px 0 8px;
  font-size: 13px;
  color: var(--erp-muted);
}
.text-danger {
  color: #dc2626;
  font-weight: 600;
}
</style>
