<template>
  <view class="page">
    <view v-if="canUseTodoScopes" class="scopes">
      <text
        v-for="item in scopes"
        :key="item"
        class="chip"
        :class="{ on: scope === item }"
        @click="onScope(item)"
      >
        {{ t(`approval.${item}`) }}
        <text v-if="item === 'todo' && todoCount > 0" class="chip-count">{{ todoCount }}</text>
      </text>
    </view>

    <view class="filters">
      <picker :range="typeLabels" :value="typeIndex" @change="onType">
        <view class="chip">{{ typeLabel }}</view>
      </picker>
      <picker :range="statusLabels" :value="statusIndex" @change="onStatus">
        <view class="chip">{{ statusLabel }}</view>
      </picker>
    </view>

    <view class="search-row">
      <input
        v-model="search"
        class="search"
        confirm-type="search"
        :placeholder="t('approval.searchPlaceholder')"
        @confirm="reload"
      />
      <text class="search-btn" @click="reload">{{ t('common.search') }}</text>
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
    <view v-else-if="!items.length" class="empty">{{ t('approval.empty') }}</view>

    <view v-for="item in items" :key="item.id" class="row" @click="openItem(item)">
      <view class="row-top">
        <text class="doc">{{ item.doc_no }}</text>
        <text class="status" :class="item.status">{{ t(`approval.statuses.${item.status}`) }}</text>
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

    <view class="create" @click="onCreate">{{ t('approval.create') }}</view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onPullDownRefresh, onReachBottom, onShow } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import { approvalListApi, approvalSummaryApi, leaveBalanceApi } from '../../api/index.js'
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

const { t, te } = useI18n()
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
      ordering: '-created_at',
    })
    const data = res.data || {}
    const rows = data.items || []
    const pagination = data.pagination || {}
    page.value = pagination.page || nextPage
    totalPages.value = pagination.total_pages || 1
    finished.value = page.value >= totalPages.value
    items.value = append ? [...items.value, ...rows] : rows
  } catch (err) {
    if (err?.code === 'AUTH_FORBIDDEN') {
      deny()
      return
    }
    uni.showToast({ title: approvalErrorText(err, t, te), icon: 'none' })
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

function onScope(next) {
  if (scope.value === next) return
  scope.value = next
  reload()
}

function onType(event) {
  const index = Number(event.detail.value)
  formType.value = index > 0 ? FORM_TYPES[index - 1] : ''
  reload()
}

function onStatus(event) {
  const index = Number(event.detail.value)
  status.value = index > 0 ? STATUSES[index - 1] : ''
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

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx 28rpx calc(140rpx + env(safe-area-inset-bottom));
  background: #f4f6f8;
  box-sizing: border-box;
}
.scopes,
.filters,
.search-row,
.balance-row,
.row-top,
.row-bottom {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.scopes,
.filters {
  flex-wrap: wrap;
  margin-bottom: 16rpx;
}
.chip {
  padding: 8rpx 18rpx;
  border-radius: 999rpx;
  background: #fff;
  color: #5a6f7a;
  font-size: 24rpx;
}
.chip.on {
  background: #1a3a4a;
  color: #fff;
}
.chip-count {
  margin-left: 6rpx;
  font-size: 20rpx;
}
.search-row {
  margin-bottom: 16rpx;
}
.search {
  flex: 1;
  background: #fff;
  border-radius: 12rpx;
  padding: 16rpx 20rpx;
  font-size: 26rpx;
}
.search-btn {
  color: #1a6f8a;
  font-size: 26rpx;
}
.balance {
  background: #fff;
  border-radius: 14rpx;
  padding: 20rpx 24rpx;
  margin-bottom: 16rpx;
}
.balance-title {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.balance-warn,
.meta {
  display: block;
  margin-top: 8rpx;
  font-size: 22rpx;
  color: #889;
}
.balance-row {
  margin-top: 12rpx;
  justify-content: space-between;
  font-size: 24rpx;
  color: #1a3a4a;
}
.row {
  background: #fff;
  border-radius: 14rpx;
  padding: 24rpx 28rpx;
  margin-bottom: 16rpx;
}
.doc {
  font-size: 26rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.status {
  margin-left: auto;
  font-size: 22rpx;
  color: #9a6b12;
}
.status.approved {
  color: #1f7a4d;
}
.status.rejected {
  color: #c45c4a;
}
.status.withdrawn {
  color: #889;
}
.title {
  display: block;
  margin-top: 8rpx;
  font-size: 28rpx;
  color: #222;
}
.row-bottom {
  justify-content: space-between;
}
.empty,
.footer {
  text-align: center;
  padding: 40rpx;
  color: #889;
  font-size: 28rpx;
}
.create {
  position: fixed;
  left: 28rpx;
  right: 28rpx;
  bottom: calc(24rpx + env(safe-area-inset-bottom));
  height: 88rpx;
  line-height: 88rpx;
  text-align: center;
  background: #1a3a4a;
  color: #fff;
  border-radius: 14rpx;
  font-size: 30rpx;
}
</style>
