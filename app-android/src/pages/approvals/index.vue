<template>
  <AppPage composer>
    <view v-if="canUseTodoScopes" class="tabs-row">
      <view
        v-for="item in scopes"
        :key="item"
        class="tab"
        :class="{ active: scope === item }"
        @click="onScope(item)"
      >
        {{ t(`approval.${item}`) }}
        <text v-if="item === 'todo' && todoCount > 0" class="chip-count">{{ todoCount }}</text>
      </view>
    </view>

    <view class="tools-row">
      <view class="tools-search">
        <SearchField
          v-model="search"
          :placeholder="t('approval.searchPlaceholder')"
          :confirm-text="t('common.search')"
          @confirm="reload"
        />
      </view>
      <AppButton variant="secondary" size="mini" @click="filterVisible = true">
        {{ t('common.filter') }}
      </AppButton>
    </view>

    <view class="filter-meta">
      <text class="meta-text">{{ typeLabel }} · {{ statusLabel }}</text>
      <AppButton
        v-if="formType || status"
        variant="text"
        size="mini"
        @click="clearFilters"
      >{{ t('common.clear') }}</AppButton>
    </view>

    <view v-if="balance" class="balance">
      <text class="balance-title">{{ t('approval.balanceYear', { year: balance.year }) }}</text>
      <text v-if="!balance.hire_date" class="balance-warn">{{ t('approval.missingHireDate') }}</text>
      <view class="balance-row">
        <text>{{ t('approval.balanceTotal') }} {{ balance.total }}</text>
        <text>{{ t('approval.balanceUsed') }} {{ balance.used }}</text>
        <text>{{ t('approval.balanceRemaining') }} {{ balance.remaining }}</text>
      </view>
    </view>

    <view v-if="loading && !items.length" class="empty">{{ t('common.loading') }}</view>
    <PageState v-else-if="!items.length" :title="t('approval.empty')" />

    <view v-for="item in items" :key="item.id" class="row" @click="openItem(item)">
      <view class="row-top">
        <text class="doc">{{ item.doc_no }}</text>
        <StatusChip :tone="statusTone(item.status)" :label="t(`approval.statuses.${item.status}`)" />
      </view>
      <text class="title">{{ displayTitle(item) }}</text>
      <text class="meta">{{ t(`approval.types.${item.form_type}`) }}</text>
      <view class="row-bottom">
        <text class="meta">{{ personName(item.applicant) }}</text>
        <text class="meta">{{ formatTime(item.created_at) }}</text>
      </view>
    </view>

    <view v-if="loadingMore" class="footer">{{ t('common.loadingMore') }}</view>
    <view v-else-if="finished && items.length" class="footer">{{ t('common.noMore') }}</view>

    <BottomActionBar>
      <AppButton variant="primary" block @click="onCreate">{{ t('approval.create') }}</AppButton>
    </BottomActionBar>

    <FilterSheet
      :visible="filterVisible"
      :title="filterMode === 'status' ? t('approval.status') : t('approval.formType')"
      :options="filterSheetOptions"
      :model-value="filterSheetValue"
      :cancel-text="t('common.cancel')"
      @update:model-value="onFilterPick"
      @close="onFilterClose"
    />
  </AppPage>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { approvalListApi, approvalSummaryApi, leaveBalanceApi } from '../../api/index.js'
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import BottomActionBar from '../../components/app/BottomActionBar.vue'
import FilterSheet from '../../components/app/FilterSheet.vue'
import PageState from '../../components/app/PageState.vue'
import SearchField from '../../components/app/SearchField.vue'
import StatusChip from '../../components/app/StatusChip.vue'
import { setNavTitle, syncTabBarLocale } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { isCustomer } from '../../utils/permissions.js'
import { approvalErrorText } from '../../utils/approvalError.js'
import { refreshApprovalTabBadge } from '../../utils/tabBar.js'

const FORM_TYPES = ['leave', 'sick_leave', 'incident', 'expense', 'proposal']
const STATUSES = ['pending', 'approved', 'rejected', 'withdrawn']
const DEFAULT_TITLES = {
  leave: '休假申请书',
  sick_leave: '病假申请书',
  expense: '费用支出审批单',
}

const { t } = useI18n()
const user = ref(getUser())
const canUseTodoScopes = computed(() => {
  const role = user.value?.role
  return role === 'admin' || role === 'purchase'
})
const scopes = ['mine', 'todo', 'all']
const scope = ref('mine')
const todoCount = ref(0)
const formType = ref('')
const status = ref('')
const search = ref('')
const filterVisible = ref(false)
const filterMode = ref('type')
const keepFilterOpen = ref(false)
const items = ref([])
const balance = ref(null)
const loading = ref(false)
const loadingMore = ref(false)
const page = ref(1)
const totalPages = ref(1)
const finished = ref(false)
const pageSize = 20

const typeLabels = computed(() => [t('approval.filterAll'), ...FORM_TYPES.map((key) => t(`approval.types.${key}`))])
const statusLabels = computed(() => [t('approval.filterAll'), ...STATUSES.map((key) => t(`approval.statuses.${key}`))])
const typeIndex = computed(() => (formType.value ? FORM_TYPES.indexOf(formType.value) + 1 : 0))
const statusIndex = computed(() => (status.value ? STATUSES.indexOf(status.value) + 1 : 0))
const typeLabel = computed(() => typeLabels.value[typeIndex.value] || t('approval.formType'))
const statusLabel = computed(() => statusLabels.value[statusIndex.value] || t('approval.status'))

const filterSheetOptions = computed(() => {
  if (filterMode.value === 'status') {
    return [
      { value: '', label: `${t('approval.status')}: ${t('approval.filterAll')}` },
      ...STATUSES.map((key) => ({ value: `status:${key}`, label: t(`approval.statuses.${key}`) })),
      { value: '__switch_type__', label: t('approval.formType') },
    ]
  }
  return [
    { value: '', label: `${t('approval.formType')}: ${t('approval.filterAll')}` },
    ...FORM_TYPES.map((key) => ({ value: `type:${key}`, label: t(`approval.types.${key}`) })),
    { value: '__switch_status__', label: t('approval.status') },
  ]
})

const filterSheetValue = computed(() => {
  if (filterMode.value === 'status') {
    return status.value ? `status:${status.value}` : ''
  }
  return formType.value ? `type:${formType.value}` : ''
})

function onFilterClose() {
  if (keepFilterOpen.value) {
    keepFilterOpen.value = false
    filterVisible.value = true
    return
  }
  filterVisible.value = false
}

function onFilterPick(value) {
  if (value === '__switch_status__') {
    filterMode.value = 'status'
    keepFilterOpen.value = true
    return
  }
  if (value === '__switch_type__') {
    filterMode.value = 'type'
    keepFilterOpen.value = true
    return
  }
  if (!value) {
    if (filterMode.value === 'status') status.value = ''
    else formType.value = ''
  } else if (String(value).startsWith('type:')) {
    formType.value = String(value).slice(5)
  } else if (String(value).startsWith('status:')) {
    status.value = String(value).slice(7)
  }
  reload()
}

function clearFilters() {
  formType.value = ''
  status.value = ''
  reload()
}

function statusTone(value) {
  if (value === 'approved') return 'success'
  if (value === 'rejected') return 'danger'
  if (value === 'pending') return 'warn'
  return 'neutral'
}

function deny() {
  uni.showToast({ title: t('common.noPermission'), icon: 'none' })
  setTimeout(() => uni.navigateBack({ fail: () => uni.switchTab({ url: '/pages/profile/index' }) }), 400)
}

function personName(person) {
  return person?.first_name || person?.username || '-'
}

function displayTitle(row) {
  if (!row.title || DEFAULT_TITLES[row.form_type] === row.title) return t(`approval.types.${row.form_type}`)
  return row.title
}

function formatTime(iso) {
  if (!iso) return ''
  return String(iso).replace('T', ' ').slice(0, 16)
}

async function loadBalance() {
  try {
    const res = await leaveBalanceApi()
    balance.value = res.data || null
  } catch {
    balance.value = null
  }
}

async function loadPage(nextPage, append = false) {
  if (append) loadingMore.value = true
  else loading.value = true
  try {
    const res = await approvalListApi({
      scope: scope.value,
      form_type: formType.value || undefined,
      status: status.value || undefined,
      search: search.value.trim() || undefined,
      page: nextPage,
      page_size: pageSize,
    })
    const data = res.data || {}
    const rows = data.items || []
    const pagination = data.pagination || {}
    totalPages.value = pagination.total_pages || 1
    page.value = pagination.page || nextPage
    items.value = append ? items.value.concat(rows) : rows
    finished.value = page.value >= totalPages.value
  } catch (err) {
    uni.showToast({ title: approvalErrorText(err, t) || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
    loadingMore.value = false
    uni.stopPullDownRefresh()
  }
}

function reload() {
  page.value = 1
  finished.value = false
  loadPage(1, false)
}

function onScope(item) {
  if (scope.value === item) return
  scope.value = item
  reload()
}

function openItem(item) {
  uni.navigateTo({ url: `/pages/approval-detail/index?id=${item.id}` })
}

function onCreate() {
  uni.showActionSheet({
    itemList: FORM_TYPES.map((key) => t(`approval.types.${key}`)),
    success(res) {
      const type = FORM_TYPES[res.tapIndex]
      if (!type) return
      uni.navigateTo({ url: `/pages/approval-form/index?type=${type}` })
    },
  })
}

onShow(() => {
  setNavTitle('nav.approvals')
  syncTabBarLocale()
  user.value = getUser()
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (isCustomer(user.value)) {
    deny()
    return
  }
  if (!canUseTodoScopes.value) scope.value = 'mine'
  loadBalance()
  loadTodoCount()
  refreshApprovalTabBadge()
  reload()
})

async function loadTodoCount() {
  if (!canUseTodoScopes.value) {
    todoCount.value = 0
    return
  }
  try {
    const res = await approvalSummaryApi()
    todoCount.value = Number(res.data?.todo_count) || 0
  } catch {
    todoCount.value = 0
  }
}

onPullDownRefresh(() => {
  reload()
})

onReachBottom(() => {
  if (loading.value || loadingMore.value || finished.value) return
  loadPage(page.value + 1, true)
})
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.tabs-row {
  display: flex;
  background: $rw-paper;
  border-radius: $rw-radius-control;
  overflow: hidden;
  margin-bottom: $rw-space-md;
}
.tab {
  flex: 1;
  text-align: center;
  padding: 22rpx 0;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.tab.active {
  color: $rw-brand;
  font-weight: 600;
  border-bottom: 4rpx solid $rw-accent;
}
.chip-count {
  margin-left: 6rpx;
  font-size: 20rpx;
}
.tools-row {
  display: flex;
  align-items: flex-start;
  gap: $rw-space-sm;
  margin-bottom: $rw-space-sm;
}
.tools-search {
  flex: 1;
  min-width: 0;
}
.tools-search :deep(.search-field) {
  margin-bottom: 0;
}
.filter-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: $rw-space-md;
}
.meta-text {
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.balance {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
  margin-bottom: $rw-space-md;
}
.balance-title {
  display: block;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.balance-warn,
.meta {
  display: block;
  margin-top: 8rpx;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.balance-row {
  display: flex;
  justify-content: space-between;
  margin-top: $rw-space-sm;
  font-size: $rw-font-chip;
  color: $rw-brand;
}
.row {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: $rw-space-lg;
  margin-bottom: $rw-space-md;
}
.row-top,
.row-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $rw-space-sm;
}
.doc {
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-brand;
}
.title {
  display: block;
  margin-top: 8rpx;
  font-size: $rw-font-body;
  color: $rw-text;
  font-weight: 600;
}
.empty,
.footer {
  text-align: center;
  padding: 40rpx;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
</style>
