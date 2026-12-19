<template>
  <div class="page console-page">
    <section class="panel">
      <div class="toolbar">
        <div class="toolbar-left">
          <el-date-picker
            v-model="weekPick"
            type="week"
            size="small"
            :format="t('console.aiReport.weekFormat')"
            :placeholder="t('console.aiReport.weekPlaceholder')"
            :disabled-date="isFutureWeek"
            clearable
          />
          <el-button type="primary" size="small" :loading="creating" @click="generate">
            {{ t('console.aiReport.generate') }}
          </el-button>
          <el-button size="small" :loading="loading" @click="load">{{ t('common.refresh') }}</el-button>
        </div>
        <router-link class="settings-link" :to="{ name: 'console-settings' }">{{ t('console.aiReport.goSettings') }}</router-link>
      </div>
      <p class="muted hint">{{ t('console.aiReport.hint') }}</p>

      <div v-loading="loading" class="report-layout">
        <aside class="report-list">
          <div v-if="!items.length" class="muted empty">{{ t('console.common.noData') }}</div>
          <button
            v-for="report in items"
            :key="report.id"
            type="button"
            class="report-item"
            :class="{ active: report.id === selectedId }"
            @click="selectedId = report.id"
          >
            <span class="report-week">{{ report.week_start }} ~ {{ report.week_end }}</span>
            <el-tag size="small" :type="STATUS_TAG[report.status]">{{ t(`console.aiReport.status.${report.status}`) }}</el-tag>
          </button>
          <el-pagination
            v-if="total > PAGE_SIZE"
            small
            layout="prev, pager, next"
            :total="total"
            :page-size="PAGE_SIZE"
            :current-page="page"
            @current-change="onPageChange"
          />
        </aside>

        <article v-if="selected" class="report-body">
          <header class="report-head">
            <h3>{{ selected.week_start }} ~ {{ selected.week_end }}</h3>
            <span class="muted meta">
              {{ selected.model_name || '-' }} · {{ formatDateTime(selected.updated_at, locale) }}
              <template v-if="selected.created_by_name"> · {{ selected.created_by_name }}</template>
            </span>
          </header>
          <div v-if="selected.status === 'pending'" class="muted">{{ t('console.aiReport.pendingTip') }}</div>
          <el-alert
            v-else-if="selected.status === 'failed'"
            type="error"
            :closable="false"
            :title="t('console.aiReport.failedTip')"
            :description="selected.error"
            show-icon
          />
          <div v-else class="summary">
            <template v-for="(line, index) in summaryLines" :key="index">
              <h4 v-if="line.kind === 'heading'">{{ line.text }}</h4>
              <li v-else-if="line.kind === 'bullet'">{{ line.text }}</li>
              <div v-else-if="line.kind === 'blank'" class="spacer" />
              <p v-else>{{ line.text }}</p>
            </template>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { consoleAiReportCreateApi, consoleAiReportListApi } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

const PAGE_SIZE = 20
const POLL_MS = 5000
const STATUS_TAG = { pending: 'warning', done: 'success', failed: 'danger' }

const { t, te, locale } = useI18n()

const items = ref([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const creating = ref(false)
const selectedId = ref(null)
const weekPick = ref(null)
let pollTimer = null

const selected = computed(() => items.value.find((report) => report.id === selectedId.value) || null)

const summaryLines = computed(() =>
  String(selected.value?.summary || '')
    .split(/\r?\n/)
    .map((raw) => {
      const line = raw.trim()
      if (!line) return { kind: 'blank', text: '' }
      const heading = line.match(/^#{1,6}\s+(.*)$/)
      if (heading) return { kind: 'heading', text: stripEmphasis(heading[1]) }
      const bullet = line.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/)
      if (bullet) return { kind: 'bullet', text: stripEmphasis(bullet[1]) }
      return { kind: 'text', text: stripEmphasis(line) }
    }),
)

function stripEmphasis(text) {
  return text.replace(/\*\*(.+?)\*\*/g, '$1').replace(/`([^`]+)`/g, '$1')
}

function isFutureWeek(date) {
  return date.getTime() > Date.now()
}

function toIsoDate(date) {
  const pad = (value) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function schedulePoll() {
  clearTimeout(pollTimer)
  if (items.value.some((report) => report.status === 'pending')) {
    pollTimer = setTimeout(() => load({ silent: true }), POLL_MS)
  }
}

async function load({ silent = false } = {}) {
  if (!silent) loading.value = true
  try {
    const res = await consoleAiReportListApi({ page: page.value, page_size: PAGE_SIZE })
    items.value = res.data.items
    total.value = res.data.pagination.count
    if (!selected.value && items.value.length) selectedId.value = items.value[0].id
    schedulePoll()
  } catch (error) {
    ElMessage.error(error?.message || t('common.loadFailed'))
  } finally {
    loading.value = false
  }
}

async function generate() {
  creating.value = true
  try {
    // picker returns the locale's week start (Sunday or Monday); +1 day keeps the backend's Monday alignment in the chosen week
    const payload = weekPick.value
      ? { week_start: toIsoDate(new Date(weekPick.value.getTime() + 86400000)) }
      : {}
    const res = await consoleAiReportCreateApi(payload)
    ElMessage.success(t('console.aiReport.queued'))
    selectedId.value = res.data?.id ?? null
    page.value = 1
    await load()
  } catch (error) {
    const path = error?.code ? `console.aiReport.errors.${error.code}` : ''
    ElMessage.error(path && te(path) ? t(path) : error?.message || t('common.error'))
  } finally {
    creating.value = false
  }
}

function onPageChange(value) {
  page.value = value
  load()
}

watch(page, () => {
  selectedId.value = null
})

onMounted(load)
onBeforeUnmount(() => clearTimeout(pollTimer))
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.toolbar-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.settings-link {
  font-size: 13px;
  color: var(--erp-accent);
}
.hint {
  margin: 10px 0 14px;
  font-size: 13px;
}
.report-layout {
  display: grid;
  grid-template-columns: 260px 1fr;
  gap: 16px;
  min-height: 320px;
}
.report-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  border-right: 1px solid var(--erp-border);
  padding-right: 12px;
}
.report-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  cursor: pointer;
  text-align: left;
  font-size: 13px;
  color: var(--erp-ink);
}
.report-item:hover {
  background: var(--erp-bg);
}
.report-item.active {
  border-color: var(--erp-accent);
  background: var(--erp-accent-soft);
}
.report-head h3 {
  margin: 0 0 4px;
  font-size: 16px;
}
.meta {
  font-size: 12px;
}
.summary {
  margin-top: 14px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--erp-ink);
}
.summary h4 {
  margin: 12px 0 4px;
  font-size: 15px;
}
.summary p {
  margin: 0;
}
.summary li {
  margin-left: 18px;
}
.spacer {
  height: 8px;
}
.empty {
  padding: 16px 0;
  font-size: 13px;
}
@media (max-width: 900px) {
  .report-layout {
    grid-template-columns: 1fr;
  }
  .report-list {
    border-right: none;
    padding-right: 0;
  }
}
</style>
