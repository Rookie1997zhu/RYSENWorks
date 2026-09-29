<template>
  <div class="page console-page">
    <div class="agent" :class="{ online: agentOnline }">
      <span class="dot" />
      <span>{{ agentOnline ? t('console.release.agentOnline') : t('console.release.agentOffline') }}</span>
      <span v-if="!agentOnline" class="hint">{{ t('console.release.agentOfflineHint') }}</span>
    </div>

    <div class="actions">
      <el-button type="primary" :disabled="publishDisabled" @click="openPassword('frontend')">
        {{ t('console.release.publishFrontend') }}
      </el-button>
      <el-button type="primary" plain :disabled="publishDisabled" @click="openPassword('backend')">
        {{ t('console.release.publishBackend') }}
      </el-button>
      <el-button :disabled="publishDisabled" @click="openPassword('all')">
        {{ t('console.release.publishAll') }}
      </el-button>
    </div>

    <section class="panel">
      <h3 class="panel-title">{{ t('console.release.history') }}</h3>
      <div class="table-scroll">
        <el-table :data="items" size="small" v-loading="loading" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.release.time')" width="170">
            <template #default="{ row }">{{ formatDateTime(row.created_at, locale) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.release.target')" width="100">
            <template #default="{ row }">{{ targetLabel(row.target) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.release.status')" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="statusTag(row.status)">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.release.requester')" prop="requested_by_name" width="140" />
          <el-table-column :label="t('console.release.error')" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ errorLabel(row.error_code) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.release.actions')" width="160">
            <template #default="{ row }">
              <el-button text size="small" @click="openLog(row)">{{ t('console.release.viewLog') }}</el-button>
              <el-button
                v-if="row.status === 'pending'"
                text
                size="small"
                type="danger"
                @click="cancelJob(row)"
              >
                {{ t('console.release.cancelJob') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <el-dialog v-model="dialogOpen" :title="t('console.release.passwordTitle')" width="400px" @closed="password = ''">
      <p class="dialog-label">{{ t('console.release.passwordLabel') }}</p>
      <el-input
        v-model="password"
        type="password"
        show-password
        autocomplete="current-password"
        :placeholder="t('console.release.passwordPlaceholder')"
        @keyup.enter="submitRelease"
      />
      <template #footer>
        <el-button @click="dialogOpen = false">{{ t('console.release.cancel') }}</el-button>
        <el-button type="primary" :loading="submitting" @click="submitRelease">
          {{ t('console.release.confirm') }}
        </el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="logOpen" :title="t('console.release.logTitle')" size="480px" @closed="stopLogPoll">
      <p v-if="logHint" class="hint">{{ logHint }}</p>
      <pre class="log">{{ logText || t('console.release.emptyLog') }}</pre>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { releaseCancelApi, releaseCreateApi, releaseDetailApi, releaseListApi } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

const { t, te, locale } = useI18n()

const items = ref([])
const agentOnline = ref(false)
const loading = ref(false)
const dialogOpen = ref(false)
const password = ref('')
const pendingTarget = ref('')
const submitting = ref(false)
const logOpen = ref(false)
const logText = ref('')
const logHint = ref('')
const activeJobId = ref(null)

let listTimer = null
let logTimer = null

const hasActiveJob = computed(() => items.value.some((row) => row.status === 'pending' || row.status === 'running'))
const publishDisabled = computed(() => !agentOnline.value || hasActiveJob.value)

function targetLabel(target) {
  const key = `console.release.targets.${target}`
  return te(key) ? t(key) : target
}

function statusLabel(status) {
  const key = `console.release.statuses.${status}`
  return te(key) ? t(key) : status
}

function statusTag(status) {
  if (status === 'succeeded') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'running') return 'warning'
  return 'info'
}

function errorLabel(code) {
  if (!code) return ''
  const key = `errors.${code}`
  return te(key) ? t(key) : code
}

function showReleaseError(error) {
  const code = error?.code
  const key = code ? `errors.${code}` : ''
  if (key && te(key)) {
    ElMessage.error(t(key))
    return
  }
  ElMessage.error(error?.message || t('common.error'))
}

async function loadList(silent = false) {
  if (!silent) loading.value = true
  try {
    const payload = await releaseListApi({ page_size: 20 })
    items.value = payload.data?.items || []
    agentOnline.value = Boolean(payload.data?.agent_online)
  } catch (error) {
    if (!silent) showReleaseError(error)
  } finally {
    if (!silent) loading.value = false
  }
}

function openPassword(target) {
  pendingTarget.value = target
  password.value = ''
  dialogOpen.value = true
}

async function submitRelease() {
  if (!password.value || submitting.value) return
  submitting.value = true
  const secret = password.value
  password.value = ''
  try {
    const payload = await releaseCreateApi({ target: pendingTarget.value, password: secret })
    dialogOpen.value = false
    await loadList()
    if (payload.data?.id) openLog(payload.data)
  } catch (error) {
    showReleaseError(error)
  } finally {
    submitting.value = false
  }
}

async function cancelJob(row) {
  try {
    await releaseCancelApi(row.id)
    await loadList()
  } catch (error) {
    showReleaseError(error)
  }
}

function openLog(row) {
  activeJobId.value = row.id
  logText.value = row.log || ''
  logHint.value = ''
  logOpen.value = true
  refreshLog()
  stopLogPoll()
  logTimer = setInterval(refreshLog, 3000)
}

function stopLogPoll() {
  if (logTimer) {
    clearInterval(logTimer)
    logTimer = null
  }
}

async function refreshLog() {
  if (!activeJobId.value) return
  try {
    const payload = await releaseDetailApi(activeJobId.value)
    const job = payload.data || {}
    logText.value = job.log || ''
    logHint.value = ''
    const index = items.value.findIndex((row) => row.id === job.id)
    if (index >= 0) items.value.splice(index, 1, { ...items.value[index], ...job, log: undefined })
    if (job.status !== 'pending' && job.status !== 'running') stopLogPoll()
  } catch {
    logHint.value = t('console.release.backendRestarting')
  }
}

onMounted(() => {
  loadList()
  listTimer = setInterval(() => loadList(true), 10000)
})

onUnmounted(() => {
  if (listTimer) clearInterval(listTimer)
  stopLogPoll()
})
</script>

<style scoped>
.console-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.agent {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  background: #f8fafc;
  border: 1px solid var(--erp-border);
  border-radius: var(--erp-radius-md);
  color: #64748b;
}
.agent.online {
  background: #f0fdf4;
  border-color: #bbf7d0;
  color: #166534;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #94a3b8;
}
.agent.online .dot {
  background: #16a34a;
}
.hint {
  color: var(--erp-muted);
  font-size: 13px;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.panel {
  background: #fff;
  border: 1px solid var(--erp-border);
  border-radius: var(--erp-radius-md);
  padding: 14px 16px;
}
.panel-title {
  margin: 0 0 12px;
  font-size: 15px;
}
.table-scroll {
  overflow-x: auto;
}
.dialog-label {
  margin: 0 0 8px;
}
.log {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
  background: #0f172a;
  color: #e2e8f0;
  border-radius: var(--erp-radius-md);
  padding: 12px;
  min-height: 240px;
}
</style>
