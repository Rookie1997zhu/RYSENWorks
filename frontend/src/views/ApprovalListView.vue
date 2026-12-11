<template>
  <div class="page">
    <h2 class="page-title">{{ t('approval.title') }}<small class="page-sub">{{ t('pageSub.approvals') }}</small></h2>

    <LeaveBalanceCard :balance="balance">
      <el-button v-for="item in formTypes" :key="item" plain @click="createOf(item)">
        {{ t(`approval.types.${item}`) }}
      </el-button>
    </LeaveBalanceCard>

    <div v-if="!balance" class="create-row">
      <el-button v-for="item in formTypes" :key="item" plain @click="createOf(item)">
        {{ t(`approval.types.${item}`) }}
      </el-button>
    </div>

    <el-tabs v-model="scope" @tab-change="reload">
      <el-tab-pane :label="t('approval.mine')" name="mine" />
      <el-tab-pane v-if="canReviewApprovals" :label="t('approval.todo')" name="todo" />
      <el-tab-pane v-if="canReviewApprovals" :label="t('approval.all')" name="all" />
    </el-tabs>

    <div class="filters">
      <el-select v-model="formType" clearable :placeholder="t('approval.formType')" style="width: 180px" @change="reload">
        <el-option
          v-for="item in filterFormTypes"
          :key="item"
          :label="t(`approval.types.${item}`)"
          :value="item"
        />
      </el-select>
      <el-select v-model="status" clearable :placeholder="t('approval.status')" style="width: 140px" @change="reload">
        <el-option v-for="item in statuses" :key="item" :label="t(`approval.statuses.${item}`)" :value="item" />
      </el-select>
      <SearchCapsule
        v-model="search"
        :placeholder="t('approval.searchPlaceholder')"
        :button-label="t('common.search')"
        @search="reload"
      />
    </div>

    <div class="panel list-panel">
      <el-table :data="rows" v-loading="loading" @row-click="openRow">
        <el-table-column prop="doc_no" :label="t('approval.docNo')" min-width="160" class-name="cell-docno" />
        <el-table-column :label="t('approval.formType')" min-width="140">
          <template #default="{ row }">{{ t(`approval.types.${row.form_type}`) }}</template>
        </el-table-column>
        <el-table-column :label="t('approval.docTitle')" min-width="160">
          <template #default="{ row }">{{ displayTitle(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('approval.applicant')" min-width="100">
          <template #default="{ row }">{{ row.applicant?.first_name || row.applicant?.username }}</template>
        </el-table-column>
        <el-table-column :label="t('approval.status')" width="110">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" round effect="light">{{ t(`approval.statuses.${row.status}`) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="amount" :label="t('approval.total')" width="110" />
        <el-table-column :label="t('approval.submittedAt')" min-width="150">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
      </el-table>
      <div v-if="pagination.total_pages > 1" class="pager">
        <el-pagination
          background
          layout="prev, pager, next"
          :current-page="page"
          :page-size="20"
          :total="pagination.count"
          @current-change="onPage"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import SearchCapsule from '@/components/SearchCapsule.vue'
import LeaveBalanceCard from '@/components/approvals/LeaveBalanceCard.vue'
import { approvalListApi, leaveBalanceApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const formTypes = ['leave', 'sick_leave', 'incident', 'expense', 'proposal', 'supply_purchase']
const canReviewApprovals = computed(() => auth.isAdmin || auth.isPurchase)
const filterFormTypes = computed(() => {
  if (auth.isPurchase && !auth.isAdmin && (scope.value === 'todo' || scope.value === 'all')) {
    return ['supply_purchase']
  }
  return formTypes
})
const statuses = ['pending', 'approved', 'rejected', 'withdrawn']
const scope = ref('mine')
const formType = ref('')
const status = ref('')
const search = ref('')
const page = ref(1)
const loading = ref(false)
const rows = ref([])
const balance = ref(null)
const pagination = reactive({ count: 0, total_pages: 1 })

function statusType(value) {
  if (value === 'approved') return 'success'
  if (value === 'rejected') return 'danger'
  if (value === 'withdrawn') return 'info'
  return 'warning'
}

const defaultTitles = {
  leave: '休假申请书',
  sick_leave: '病假申请书',
  expense: '费用支出审批单',
  supply_purchase: '内部采购申请',
}

function displayTitle(row) {
  if (!row.title || defaultTitles[row.form_type] === row.title) {
    return t(`approval.types.${row.form_type}`)
  }
  return row.title
}

function formatDate(value) {
  return value ? String(value).replace('T', ' ').slice(0, 16) : ''
}

async function load() {
  loading.value = true
  try {
    const res = await approvalListApi({
      scope: scope.value,
      form_type: formType.value || undefined,
      status: status.value || undefined,
      search: search.value.trim() || undefined,
      page: page.value,
      page_size: 20,
      ordering: '-created_at',
    })
    rows.value = res.data.items || []
    pagination.count = res.data.pagination?.count || 0
    pagination.total_pages = res.data.pagination?.total_pages || 1
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    loading.value = false
  }
}

function reload() {
  if (
    auth.isPurchase &&
    !auth.isAdmin &&
    (scope.value === 'todo' || scope.value === 'all') &&
    formType.value &&
    formType.value !== 'supply_purchase'
  ) {
    formType.value = ''
  }
  page.value = 1
  load()
}

function onPage(next) {
  page.value = next
  load()
}

function createOf(type) {
  router.push({ name: 'approval-new', params: { type } })
}

function openRow(row) {
  router.push({ name: 'approval-detail', params: { id: row.id } })
}

async function loadBalance() {
  try {
    const res = await leaveBalanceApi()
    balance.value = res.data
  } catch {
    balance.value = null
  }
}

onMounted(() => {
  load()
  loadBalance()
})
</script>

<style scoped>
.create-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0 0 4px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 4px 0 12px;
}
.list-panel :deep(.el-table__row) {
  cursor: pointer;
}
.list-panel :deep(.cell-docno) {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
