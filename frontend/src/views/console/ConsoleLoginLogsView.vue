<template>
  <div class="page console-page">
    <section class="panel">
      <div class="filters">
        <el-select v-model="filters.days" size="small" style="width: 120px" @change="reload">
          <el-option v-for="option in RANGE_OPTIONS" :key="option" :value="option" :label="t('console.analytics.rangeDays', { n: option })" />
        </el-select>
        <el-select
          v-model="filters.success"
          size="small"
          clearable
          style="width: 120px"
          :placeholder="t('console.loginLogs.result')"
          @change="reload"
        >
          <el-option value="true" :label="t('console.loginLogs.success')" />
          <el-option value="false" :label="t('console.loginLogs.failed')" />
        </el-select>
        <el-select
          v-model="filters.method"
          size="small"
          clearable
          style="width: 130px"
          :placeholder="t('console.loginLogs.method')"
          @change="reload"
        >
          <el-option v-for="method in METHODS" :key="method" :value="method" :label="t(`console.loginLogs.methods.${method}`)" />
        </el-select>
        <el-input
          v-model="filters.search"
          size="small"
          clearable
          style="width: 220px"
          :placeholder="t('console.loginLogs.searchPlaceholder')"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-button size="small" :loading="loading" @click="load">{{ t('common.refresh') }}</el-button>
      </div>
      <div class="table-scroll">
        <el-table :data="items" v-loading="loading" size="small" :empty-text="t('console.common.noData')">
          <el-table-column :label="t('console.analytics.col.time')" width="170">
            <template #default="{ row }">{{ formatDateTime(row.created_at, locale) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.loginLogs.username')" prop="username" width="140" />
          <el-table-column :label="t('console.loginLogs.result')" width="100">
            <template #default="{ row }">
              <el-tag :type="row.success ? 'success' : 'danger'" size="small">
                {{ row.success ? t('console.loginLogs.success') : t('console.loginLogs.failed') }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('console.loginLogs.reason')" min-width="150">
            <template #default="{ row }">{{ reasonLabel(row.reason) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.loginLogs.method')" width="110">
            <template #default="{ row }">{{ t(`console.loginLogs.methods.${row.method}`) }}</template>
          </el-table-column>
          <el-table-column :label="t('console.analytics.col.client')" width="90">
            <template #default="{ row }">{{ row.client ? t(`console.analytics.client.${row.client}`) : '-' }}</template>
          </el-table-column>
          <el-table-column label="IP" prop="ip" width="140" />
          <el-table-column label="User-Agent" prop="user_agent" min-width="220" show-overflow-tooltip />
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
import { consoleLoginLogListApi } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'

const RANGE_OPTIONS = [1, 7, 30, 90]
const METHODS = ['password', 'wechat', 'wechat_bind']
const PAGE_SIZE = 20

const { t, te, locale } = useI18n()

const filters = reactive({ days: 7, success: '', method: '', search: '' })
const items = ref([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)

function reasonLabel(reason) {
  if (!reason) return '-'
  const path = `console.loginLogs.reasons.${reason}`
  return te(path) ? t(path) : reason
}

async function load() {
  loading.value = true
  try {
    const res = await consoleLoginLogListApi({
      page: page.value,
      page_size: PAGE_SIZE,
      days: filters.days,
      success: filters.success || undefined,
      method: filters.method || undefined,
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
</style>
