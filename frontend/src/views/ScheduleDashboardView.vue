<template>
  <div class="page dashboard-page">
    <div class="header-row">
      <h2 class="page-title">{{ t('dashboard.title') }}</h2>
      <div class="header-tools">
        <el-button @click="router.push({ name: 'orders' })">{{ t('nav.orders') }}</el-button>
        <el-button @click="router.push({ name: 'schedule' })">{{ t('dashboard.openCalendar') }}</el-button>
        <el-button
          :loading="loading || workspaceLoading || weatherLoading || staffLoading || otherLoading || scheduleLoading"
          @click="refreshAll"
        >
          {{ t('common.refresh') }}
        </el-button>
      </div>
    </div>

    <div class="as-of-row">
      <div class="as-of-weather">
        <p class="muted as-of" v-if="payload.as_of">{{ t('dashboard.asOf', { date: payload.as_of }) }}</p>
        <p class="weather-line" v-loading="weatherLoading">
          <span>{{ weatherDateLabel }}</span>
          <span v-if="weather.available">
            · {{ weather.city }} {{ weather.weather_label }}
            <template v-if="weather.temperature_c != null"> {{ weather.temperature_c }}°C</template>
          </span>
          <span v-else-if="!weatherLoading"> · {{ t('dashboard.weatherUnavailable') }}</span>
        </p>
      </div>
      <el-radio-group v-model="mustSeeMode" size="small" class="must-see-toggle" @change="persistMustSeeMode">
        <el-radio-button value="urgent">{{ t('dashboard.mustSeeUrgent') }}</el-radio-button>
        <el-radio-button value="window">{{ t('dashboard.mustSeeWindow', { days: aheadDays }) }}</el-radio-button>
      </el-radio-group>
    </div>

    <div class="ops-layout">
      <aside class="ops-side ops-side-left panel">
        <h3 class="section-title">{{ t('dashboard.stageBacklog') }}</h3>
        <EmptyState
          v-if="!loading && !payload.stage_backlog?.length"
          class="empty-hint"
          :text="t('dashboard.stageBacklogEmpty')"
        />
        <ul v-else class="stage-list" v-loading="loading">
          <li v-for="row in payload.stage_backlog" :key="row.stage">
            <button
              type="button"
              class="stage-item"
              :class="{ active: activeStage === row.stage }"
              @click="toggleStage(row.stage)"
            >
              <span class="stage-name">{{ stageLabel(row.stage) }}</span>
              <span class="stage-count">{{ row.count }}</span>
            </button>
          </li>
        </ul>
      </aside>

      <main class="ops-main">
        <section class="workspace-summary" v-loading="workspaceLoading">
          <h3 class="section-title">{{ t('dashboard.workspaceSummary') }}</h3>
          <div class="metric-groups">
            <div
              v-for="group in workspaceMetricGroups"
              :key="group.key"
              class="metric-group"
              :class="group.tone"
            >
              <h4 class="metric-group-title">{{ group.title }}</h4>
              <div class="metric-group-grid">
                <div v-for="item in group.items" :key="item.key" class="metric-group-item">
                  <span class="metric-group-label">{{ item.label }}</span>
                  <b class="metric-group-value">{{ item.value }}</b>
                </div>
              </div>
            </div>
          </div>
        </section>

        <div class="metric-grid" v-loading="loading">
          <button
            v-for="card in metricCards"
            :key="card.key"
            type="button"
            class="metric-card"
            :class="[card.tone, { active: activeFilter === card.key }]"
            @click="setFilter(card.key)"
          >
            <div class="metric-value">{{ card.value }}</div>
            <div class="metric-label">{{ card.label }}</div>
          </button>
        </div>

        <div class="panel todo-panel">
          <div class="section-head">
            <h3 class="section-title section-title-row">
              <span>{{ todoSectionTitle }}</span>
              <span v-if="todoSectionCount" class="section-count">{{ todoSectionCount }}</span>
              <el-button
                v-if="activeFilter !== 'all' || activeStage"
                link
                type="primary"
                @click="clearFilters"
              >
                {{ t('dashboard.clearFilter') }}
              </el-button>
              <el-button
                v-if="isApprovalsFilter"
                link
                type="primary"
                @click="router.push({ name: 'approvals' })"
              >
                {{ t('dashboard.openApprovals') }}
              </el-button>
              <el-button
                v-if="isArrivalsOpenFilter || isArrivalsChangedFilter"
                link
                type="primary"
                @click="router.push({ name: 'arrivals', query: { view: 'orders' } })"
              >
                {{ t('dashboard.openArrivals') }}
              </el-button>
              <el-button
                v-if="isAttachmentsFilter && attachmentPendingCount > 0"
                type="primary"
                size="small"
                :loading="approveAllLoading"
                @click="approveAllPending"
              >
                {{ t('dashboard.approveAllPending') }}
              </el-button>
              <el-button
                v-if="isNotificationsFilter || isMentionsFilter"
                link
                type="primary"
                @click="router.push({ name: 'notifications' })"
              >
                {{ t('dashboard.openNotifications') }}
              </el-button>
            </h3>
            <el-button-group v-if="!isSpecialListFilter" class="view-toggle">
              <el-tooltip :content="t('order.viewList')" placement="top">
                <el-button
                  :type="listViewMode === 'table' ? 'primary' : 'default'"
                  @click="setListViewMode('table')"
                >
                  <el-icon><List /></el-icon>
                </el-button>
              </el-tooltip>
              <el-tooltip :content="t('order.viewCover')" placement="top">
                <el-button
                  :type="listViewMode === 'cover' ? 'primary' : 'default'"
                  @click="setListViewMode('cover')"
                >
                  <el-icon><Grid /></el-icon>
                </el-button>
              </el-tooltip>
            </el-button-group>
          </div>

          <template v-if="isApprovalsFilter">
            <el-table
              :data="approvalRows"
              v-loading="approvalLoading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openApproval"
            >
              <el-table-column prop="doc_no" :label="t('approval.docNo')" min-width="160" />
              <el-table-column :label="t('approval.formType')" min-width="140">
                <template #default="{ row }">{{ t(`approval.types.${row.form_type}`) }}</template>
              </el-table-column>
              <el-table-column :label="t('approval.docTitle')" min-width="160" show-overflow-tooltip>
                <template #default="{ row }">{{ approvalDisplayTitle(row) }}</template>
              </el-table-column>
              <el-table-column :label="t('approval.applicant')" min-width="100">
                <template #default="{ row }">
                  {{ row.applicant?.first_name || row.applicant?.username || '—' }}
                </template>
              </el-table-column>
              <el-table-column :label="t('approval.submittedAt')" min-width="150">
                <template #default="{ row }">{{ formatApprovalDate(row.created_at) }}</template>
              </el-table-column>
            </el-table>
            <EmptyState
              v-if="!approvalLoading && !approvalRows.length"
              class="empty-hint"
              :text="t('dashboard.approvalsTodoEmpty')"
            />
          </template>

          <template v-else-if="isArrivalsOpenFilter || isArrivalsChangedFilter">
            <el-table
              :data="arrivalRows"
              v-loading="arrivalLoading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openArrivalRow"
            >
              <el-table-column prop="customer_order_no" :label="t('arrival.customerOrderNo')" min-width="180" />
              <el-table-column :label="t('dashboard.arrivalComplete')" min-width="160">
                <template #default="{ row }">
                  {{ t('arrival.progress', { complete: row.complete || 0, total: row.total || 0 }) }}
                </template>
              </el-table-column>
              <el-table-column :label="t('dashboard.arrivalPartial')" min-width="90">
                <template #default="{ row }">{{ row.partial || 0 }}</template>
              </el-table-column>
              <el-table-column :label="t('dashboard.arrivalPending')" min-width="90">
                <template #default="{ row }">{{ row.pending || 0 }}</template>
              </el-table-column>
              <el-table-column
                v-if="isArrivalsChangedFilter"
                :label="t('dashboard.arrivalChangedCount')"
                min-width="90"
              >
                <template #default="{ row }">{{ row.changed || 0 }}</template>
              </el-table-column>
            </el-table>
            <EmptyState
              v-if="!arrivalLoading && !arrivalRows.length"
              class="empty-hint"
              :text="
                isArrivalsChangedFilter
                  ? t('dashboard.arrivalsChangedEmpty')
                  : t('dashboard.arrivalsOpenEmpty')
              "
            />
          </template>

          <template v-else-if="isAttachmentsFilter">
            <el-table
              :data="attachmentRows"
              v-loading="attachmentLoading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openAttachmentRow"
            >
              <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
              <el-table-column :label="t('order.stage')" min-width="100">
                <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
              </el-table-column>
              <el-table-column prop="original_name" :label="t('dashboard.attachmentName')" min-width="180" show-overflow-tooltip />
              <el-table-column prop="uploaded_by_name" :label="t('dashboard.uploadedBy')" min-width="100" />
              <el-table-column :label="t('dashboard.uploadedAt')" min-width="150">
                <template #default="{ row }">{{ formatApprovalDate(row.uploaded_at) }}</template>
              </el-table-column>
            </el-table>
            <EmptyState
              v-if="!attachmentLoading && !attachmentRows.length"
              class="empty-hint"
              :text="t('dashboard.attachmentsPendingEmpty')"
            />
          </template>

          <template v-else-if="isNotificationsFilter || isMentionsFilter">
            <el-table
              :data="notificationRows"
              v-loading="notificationLoading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openNotificationRow"
            >
              <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
              <el-table-column :label="t('order.stage')" min-width="100">
                <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
              </el-table-column>
              <el-table-column :label="t('dashboard.todoType')" min-width="120">
                <template #default="{ row }">
                  <span>{{ notificationEventLabel(row.event_type) }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="summary" :label="t('notification.title')" min-width="200" show-overflow-tooltip />
              <el-table-column :label="t('dashboard.uploadedAt')" min-width="150">
                <template #default="{ row }">{{ formatApprovalDate(row.created_at) }}</template>
              </el-table-column>
            </el-table>
            <EmptyState
              v-if="!notificationLoading && !notificationRows.length"
              class="empty-hint"
              :text="isMentionsFilter ? t('dashboard.mentionsEmpty') : t('dashboard.unreadEmpty')"
            />
          </template>

          <template v-else>
            <el-table
              v-if="listViewMode === 'table'"
              :data="filteredTodos"
              v-loading="loading"
              :empty-text="t('common.emptyDash')"
              highlight-current-row
              style="cursor: pointer"
              @row-click="openOrder"
            >
              <el-table-column :label="t('dashboard.todoType')" min-width="100">
                <template #default="{ row }">
                  <span class="type-tag" :class="row.source">{{ todoTypeLabel(row) }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
              <el-table-column :label="t('order.name')" min-width="160" show-overflow-tooltip>
                <template #default="{ row }">
                  {{ row.name || todoDetailLabel(row) }}
                </template>
              </el-table-column>
              <el-table-column :label="t('order.customer')" min-width="140" show-overflow-tooltip>
                <template #default="{ row }">
                  {{ row.customer_name || '—' }}
                </template>
              </el-table-column>
              <el-table-column :label="t('dashboard.todoDate')" min-width="120">
                <template #default="{ row }">
                  {{ row.event_date || '—' }}
                </template>
              </el-table-column>
              <el-table-column :label="t('dashboard.urgency')" min-width="120">
                <template #default="{ row }">
                  <span class="level-tag" :class="row.level">{{ formatAttentionOffset(t, row.offset_days) }}</span>
                </template>
              </el-table-column>
            </el-table>

            <div v-else class="cover-grid" v-loading="loading">
              <article
                v-for="row in filteredTodos"
                :key="row.row_key"
                class="cover-card"
                @click="openOrder(row)"
              >
                <div class="cover-media">
                  <el-image
                    v-if="row.cover_image_url"
                    :src="row.cover_image_url"
                    fit="cover"
                    class="cover-img"
                    lazy
                  />
                  <div v-else class="cover-placeholder">{{ t('order.noCover') }}</div>
                </div>
                <div class="cover-body">
                  <p class="cover-title" :title="`${row.order_no} ${row.name || ''}`">
                    <strong>{{ row.order_no }}</strong>
                    <span v-if="row.name"> · {{ row.name }}</span>
                  </p>
                  <p class="cover-meta muted">
                    <span class="type-tag" :class="row.source">{{ todoTypeLabel(row) }}</span>
                    <span>·</span>
                    <span>{{ row.event_date || '—' }}</span>
                  </p>
                  <span class="level-tag" :class="row.level">{{ formatAttentionOffset(t, row.offset_days) }}</span>
                </div>
              </article>
            </div>

            <EmptyState
              v-if="!loading && !filteredTodos.length"
              class="empty-hint"
              :text="t('dashboard.todoEmpty')"
            />
          </template>
        </div>

        <div class="panel">
          <div class="section-head">
            <h3 class="section-title section-title-row">
              <span>{{ t('dashboard.otherDeliverySection') }}</span>
              <span v-if="otherPagination.count" class="section-count">{{ otherPagination.count }}</span>
            </h3>
            <el-button-group class="view-toggle">
              <el-tooltip :content="t('order.viewList')" placement="top">
                <el-button
                  :type="listViewMode === 'table' ? 'primary' : 'default'"
                  @click="setListViewMode('table')"
                >
                  <el-icon><List /></el-icon>
                </el-button>
              </el-tooltip>
              <el-tooltip :content="t('order.viewCover')" placement="top">
                <el-button
                  :type="listViewMode === 'cover' ? 'primary' : 'default'"
                  @click="setListViewMode('cover')"
                >
                  <el-icon><Grid /></el-icon>
                </el-button>
              </el-tooltip>
            </el-button-group>
          </div>
          <el-table
            v-if="listViewMode === 'table'"
            :data="otherItems"
            v-loading="otherLoading"
            :empty-text="t('common.emptyDash')"
            highlight-current-row
            style="cursor: pointer"
            @row-click="openOrder"
          >
            <el-table-column prop="order_no" :label="t('order.orderNo')" min-width="120" />
            <el-table-column prop="name" :label="t('order.name')" min-width="160" show-overflow-tooltip />
            <el-table-column prop="customer_name" :label="t('order.customer')" min-width="140" show-overflow-tooltip />
            <el-table-column :label="t('order.stage')" min-width="100">
              <template #default="{ row }">
                {{ stageLabel(row.current_stage) }}
              </template>
            </el-table-column>
            <el-table-column prop="delivery_date" :label="t('order.deliveryDate')" min-width="120" />
            <el-table-column :label="t('dashboard.urgency')" min-width="120">
              <template #default="{ row }">
                <span class="level-tag soon">{{ formatAttentionOffset(t, row.offset_days) }}</span>
              </template>
            </el-table-column>
          </el-table>
          <div v-else class="cover-grid">
            <article
              v-for="row in otherItems"
              :key="row.order_id"
              class="cover-card"
              @click="openOrder(row)"
            >
              <div class="cover-media">
                <el-image
                  v-if="row.cover_image_url"
                  :src="row.cover_image_url"
                  fit="cover"
                  class="cover-img"
                  lazy
                />
                <div v-else class="cover-placeholder">{{ t('order.noCover') }}</div>
              </div>
              <div class="cover-body">
                <p class="cover-title" :title="`${row.order_no} ${row.name || ''}`">
                  <strong>{{ row.order_no }}</strong>
                  <span v-if="row.name"> · {{ row.name }}</span>
                </p>
                <p class="cover-meta muted">
                  <span>{{ row.customer_name || '—' }}</span>
                  <span>·</span>
                  <span>{{ stageLabel(row.current_stage) || '—' }}</span>
                  <span>·</span>
                  <span>{{ row.delivery_date || '—' }}</span>
                </p>
                <span class="level-tag soon">{{ formatAttentionOffset(t, row.offset_days) }}</span>
              </div>
            </article>
          </div>
          <EmptyState
            v-if="!otherLoading && !otherItems.length"
            class="empty-hint"
            :text="t('dashboard.otherDeliveryEmpty')"
          />
          <div ref="otherSentinel" class="list-sentinel">
            <span v-if="otherLoadingMore" class="muted">{{ t('common.loading') }}</span>
          </div>
        </div>
      </main>

      <aside class="ops-side ops-side-right panel">
        <section class="staff-wall" v-loading="staffLoading">
          <div class="section-head">
            <h3 class="section-title">{{ t('dashboard.staffWall') }}</h3>
          </div>
          <EmptyState
            v-if="!staffLoading && !staffItems.length"
            class="empty-hint"
            :text="t('dashboard.staffWallEmpty')"
          />
          <ul v-else class="staff-wall-list">
            <li
              v-for="row in staffItems"
              :key="row.user_id"
              class="staff-wall-item"
              :class="{ 'is-on-leave': row.on_leave }"
            >
              <div class="staff-wall-main">
                <div class="staff-wall-name-row">
                  <strong>{{ row.display_name }}</strong>
                  <el-tag v-if="row.on_leave" size="small" type="warning" effect="dark">
                    {{
                      row.leave?.form_type === 'sick_leave'
                        ? t('dashboard.onSickLeave')
                        : t('dashboard.onLeave')
                    }}
                  </el-tag>
                </div>
                <span class="staff-wall-balance">
                  {{
                    t('dashboard.leaveBalanceShort', {
                      remaining: row.leave_remaining ?? '0',
                      total: row.leave_total ?? '0',
                    })
                  }}
                </span>
                <span class="staff-wall-status">{{ staffStatusText(row) }}</span>
              </div>
              <el-select
                v-if="canEditStaffStatus(row)"
                size="small"
                class="staff-status-select"
                :model-value="row.work_status"
                :disabled="staffSavingId === row.user_id"
                @change="(val) => updateStaffStatus(row, val)"
              >
                <el-option
                  v-for="opt in workStatusOptions"
                  :key="opt.value"
                  :label="opt.label"
                  :value="opt.value"
                />
              </el-select>
            </li>
          </ul>
        </section>

        <div class="section-head">
          <h3 class="section-title">{{ t('dashboard.scheduleSection') }}</h3>
        </div>
        <p class="muted schedule-hint">{{ t('dashboard.scheduleHint') }}</p>
        <EmptyState
          v-if="!scheduleLoading && !scheduleDays.length"
          class="empty-hint"
          :text="t('dashboard.scheduleEmpty')"
        />
        <div v-loading="scheduleLoading" class="schedule-days">
          <section v-for="day in scheduleDays" :key="day.date" class="schedule-day">
            <h4 class="schedule-day-title">
              <span>{{ day.date }}</span>
              <span v-if="day.isToday" class="today-pill">{{ t('dashboard.todayDue') }}</span>
            </h4>
            <ul class="schedule-items">
              <li v-for="item in day.items" :key="item.key">
                <button type="button" class="schedule-item" @click="openOrder(item)">
                  <span class="type-tag" :class="item.source">{{ scheduleItemTypeLabel(item) }}</span>
                  <span
                    class="schedule-item-text"
                    :title="scheduleItemTitle(item)"
                  >{{ scheduleItemTitle(item) }}</span>
                </button>
              </li>
            </ul>
          </section>
        </div>
        <el-button class="schedule-open-btn" @click="router.push({ name: 'schedule' })">
          {{ t('dashboard.openCalendar') }}
        </el-button>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Grid, List } from '@element-plus/icons-vue'
import {
  approvalListApi,
  arrivalOrdersApi,
  attachmentApproveAllPendingApi,
  attachmentPendingReviewApi,
  notificationListApi,
  notificationReadApi,
  notificationUnreadApi,
  orderAttentionApi,
  orderOtherDeliveryApi,
  orderScheduleApi,
  orderWorkspaceSummaryApi,
  workspaceStaffStatusListApi,
  workspaceStaffStatusUpdateApi,
  workspaceWeatherApi,
} from '@/api'
import EmptyState from '@/components/EmptyState.vue'
import { refreshApprovalTodo, useApprovalTodo } from '@/composables/useApprovalTodo'
import { refreshArrivalUnread, useArrivalUnread } from '@/composables/useArrivalUnread'
import { isAuthHandledError } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { ATTENTION_AHEAD_DAYS, formatAttentionOffset } from '@/utils/attention'

const MILESTONE_KIND_KEYS = {
  confirm_sample: 'confirmSample',
  pre_production_sample: 'preProductionSample',
  bulk_sample: 'bulkSample',
  checkpoint: 'checkpoint',
  other: 'other',
}

const VIEW_MODE_KEY = 'erp.dashboardAttentionViewMode'
const MUST_SEE_MODE_KEY = 'dashboard.mustSeeMode'
const SPECIAL_FILTERS = new Set([
  'approvals_todo',
  'arrivals_open',
  'arrivals_changed',
  'attachments_pending',
  'notifications_unread',
  'notifications_mention',
])
const SCHEDULE_DAYS = 7

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const { todoCount } = useApprovalTodo()
const { unreadCount: arrivalUnread } = useArrivalUnread()

function toastLoadError(e, fallbackKey = 'common.loadFailed') {
  if (isAuthHandledError(e)) return
  ElMessage.error(e?.message || t(fallbackKey))
}

const APPROVAL_DEFAULT_TITLES = {
  leave: '休假申请书',
  sick_leave: '病假申请书',
  expense: '费用支出审批单',
}

function loadViewMode() {
  try {
    const raw = localStorage.getItem(VIEW_MODE_KEY)
    if (raw === 'cover' || raw === 'table') return raw
  } catch {
    /* ignore */
  }
  return 'table'
}

function loadMustSeeMode() {
  try {
    const raw = localStorage.getItem(MUST_SEE_MODE_KEY)
    if (raw === 'urgent' || raw === 'window') return raw
  } catch {
    /* ignore */
  }
  return 'window'
}

const listViewMode = ref(loadViewMode())
const mustSeeMode = ref(loadMustSeeMode())
const aheadDays = ref(ATTENTION_AHEAD_DAYS)

function setListViewMode(mode) {
  if (mode !== 'table' && mode !== 'cover') return
  listViewMode.value = mode
  try {
    localStorage.setItem(VIEW_MODE_KEY, mode)
  } catch {
    /* ignore */
  }
}

function persistMustSeeMode() {
  try {
    localStorage.setItem(MUST_SEE_MODE_KEY, mustSeeMode.value)
  } catch {
    /* ignore */
  }
}

function stageLabel(stage) {
  if (!stage) return ''
  return t(`order.stages.${stage}`)
}

function milestoneLabel(row) {
  const key = MILESTONE_KIND_KEYS[row?.kind]
  const kindText = key ? t(`order.milestones.kinds.${key}`) : (row?.kind || '')
  const title = (row?.title || '').trim()
  if (title) return `${kindText} · ${title}`
  return kindText
}

function todoTypeLabel(row) {
  if (row.source === 'milestone') return t('dashboard.todoTypeMilestone')
  return t('dashboard.todoTypeDelivery')
}

function todoDetailLabel(row) {
  if (row.source === 'milestone') return milestoneLabel(row)
  return row.current_stage_label || stageLabel(row.current_stage) || '—'
}

function scheduleItemTypeLabel(item) {
  if (item.source === 'milestone') return t('dashboard.todoTypeMilestone')
  return t('dashboard.todoTypeDelivery')
}

function scheduleItemTitle(item) {
  const no = String(item?.order_no || '').trim()
  const name = String(item?.name || '').trim()
  if (no && name) return `${no} ${name}`
  return no || name || '—'
}

function formatLeaveRange(leave) {
  if (!leave?.start_date) return ''
  const start = String(leave.start_date).slice(5).replace('-', '/')
  const end = leave.end_date
    ? String(leave.end_date).slice(5).replace('-', '/')
    : start
  return start === end ? start : `${start}～${end}`
}

function staffStatusText(row) {
  const used = t('dashboard.usedLeaveDays', { days: row.used_leave_days ?? '0' })
  if (row.on_leave && row.leave) {
    const range = formatLeaveRange(row.leave)
    return range ? `${range} · ${used}` : used
  }
  const statusLabel = t(`dashboard.workStatus.${row.work_status || 'on_site'}`)
  const note = String(row.work_note || '').trim()
  const base = note ? `${statusLabel} · ${note}` : statusLabel
  return `${base} · ${used}`
}

function canEditStaffStatus(row) {
  if (!row?.user_id) return false
  if (auth.isAdmin) return true
  return Number(auth.user?.id) === Number(row.user_id)
}

function formatRatio(done, total) {
  const d = Number(done) || 0
  const n = Number(total) || 0
  if (n <= 0) return String(d)
  return `${d}/${n}`
}

function formatRate(rate) {
  if (rate == null || rate === '') return '—'
  return `${rate}%`
}

function formatDate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function addDays(date, days) {
  const next = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  next.setDate(next.getDate() + days)
  return next
}

const loading = ref(false)
const workspaceLoading = ref(false)
const weatherLoading = ref(false)
const staffLoading = ref(false)
const staffSavingId = ref(null)
const otherLoading = ref(false)
const otherLoadingMore = ref(false)
const scheduleLoading = ref(false)
const workspaceSummary = reactive({
  as_of: '',
  week_start: '',
  week_end: '',
  overview: {},
  shipping: {},
  materials: {},
  production_qc: {},
  approvals: null,
})
const weather = reactive({
  as_of: '',
  weekday: '',
  city: '',
  available: false,
  temperature_c: null,
  weather_code: null,
  weather_label: null,
})
const staffItems = ref([])

const workStatusOptions = computed(() => [
  { value: 'on_site', label: t('dashboard.workStatus.on_site') },
  { value: 'remote', label: t('dashboard.workStatus.remote') },
  { value: 'travel', label: t('dashboard.workStatus.travel') },
  { value: 'other', label: t('dashboard.workStatus.other') },
])

const weatherDateLabel = computed(() => {
  const date = weather.as_of || payload.as_of || ''
  const weekday = weather.weekday
    ? t(`dashboard.weekday.${weather.weekday}`)
    : ''
  if (date && weekday) return `${date} ${weekday}`
  return date || weekday || ''
})
const approvalLoading = ref(false)
const arrivalLoading = ref(false)
const attachmentLoading = ref(false)
const approveAllLoading = ref(false)
const notificationLoading = ref(false)
const otherSentinel = ref(null)
const otherItems = ref([])
const scheduleDays = ref([])
const approvalRows = ref([])
const arrivalRows = ref([])
const attachmentRows = ref([])
const notificationRows = ref([])
const arrivalOpenCount = ref(0)
const attachmentPendingCount = ref(0)
const unreadCount = ref(0)
const mentionUnreadCount = ref(0)
const replyUnreadCount = ref(0)
const activeFilter = ref('all')
const activeStage = ref('')
const otherPagination = reactive({
  page: 1,
  page_size: 20,
  count: 0,
})
let otherRequestId = 0
let otherObserver = null
const isApprovalsFilter = computed(() => activeFilter.value === 'approvals_todo')
const isArrivalsOpenFilter = computed(() => activeFilter.value === 'arrivals_open')
const isArrivalsChangedFilter = computed(() => activeFilter.value === 'arrivals_changed')
const isAttachmentsFilter = computed(() => activeFilter.value === 'attachments_pending')
const isNotificationsFilter = computed(() => activeFilter.value === 'notifications_unread')
const isMentionsFilter = computed(() => activeFilter.value === 'notifications_mention')
const isSpecialListFilter = computed(() => SPECIAL_FILTERS.has(activeFilter.value))
const mentionReplyCount = computed(
  () => (mentionUnreadCount.value || 0) + (replyUnreadCount.value || 0),
)

const hasMoreOther = computed(() => otherItems.value.length < otherPagination.count)
const payload = reactive({
  as_of: '',
  summary: {},
  stage_backlog: [],
  delivery: [],
  milestone: [],
})

const todoSectionTitle = computed(() => {
  if (isApprovalsFilter.value) return t('dashboard.approvalsTodoSection')
  if (isArrivalsOpenFilter.value) return t('dashboard.arrivalsOpenSection')
  if (isArrivalsChangedFilter.value) return t('dashboard.arrivalsChangedSection')
  if (isAttachmentsFilter.value) return t('dashboard.attachmentsPendingSection')
  if (isMentionsFilter.value) return t('dashboard.mentionsSection')
  if (isNotificationsFilter.value) return t('dashboard.unreadSection')
  return t('dashboard.todoSection')
})

const todoSectionCount = computed(() => {
  if (isApprovalsFilter.value) return approvalRows.value.length
  if (isArrivalsOpenFilter.value || isArrivalsChangedFilter.value) return arrivalRows.value.length
  if (isAttachmentsFilter.value) return attachmentRows.value.length
  if (isNotificationsFilter.value || isMentionsFilter.value) return notificationRows.value.length
  return filteredTodos.value.length
})

const mergedTodos = computed(() => {
  const deliveryRows = (payload.delivery || []).map((row) => ({
    ...row,
    source: 'delivery',
    row_key: `delivery-${row.order_id}`,
    event_date: row.delivery_date,
    sortKey: row.offset_days,
  }))
  const milestoneRows = (payload.milestone || []).map((row) => ({
    ...row,
    source: 'milestone',
    row_key: `milestone-${row.milestone_id}`,
    event_date: row.date,
    sortKey: row.offset_days,
    name: row.name || '',
    customer_name: row.customer_name || '',
  }))
  return deliveryRows.concat(milestoneRows).sort((a, b) => {
    if (a.sortKey !== b.sortKey) return a.sortKey - b.sortKey
    return String(a.order_no || '').localeCompare(String(b.order_no || ''))
  })
})

const filteredTodos = computed(() => {
  let rows = mergedTodos.value
  const filter = activeFilter.value
  if (filter === 'must_see') {
    if (mustSeeMode.value === 'window') {
      rows = rows.filter((row) =>
        row.level === 'overdue' || row.level === 'today' || row.level === 'soon',
      )
    } else {
      rows = rows.filter((row) => {
        if (row.source === 'delivery') return row.level === 'overdue' || row.level === 'today'
        return row.level === 'overdue'
      })
    }
  } else if (filter === 'delivery_overdue') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'overdue')
  } else if (filter === 'delivery_today') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'today')
  } else if (filter === 'delivery_soon') {
    rows = rows.filter((row) => row.source === 'delivery' && row.level === 'soon')
  } else if (filter === 'milestone_overdue') {
    rows = rows.filter((row) => row.source === 'milestone' && row.level === 'overdue')
  } else if (filter === 'milestone_soon') {
    rows = rows.filter((row) => row.source === 'milestone' && row.level === 'soon')
  }
  if (activeStage.value) {
    rows = rows.filter((row) => row.source === 'delivery' && row.current_stage === activeStage.value)
  }
  return rows
})

const workspaceMetricGroups = computed(() => {
  const o = workspaceSummary.overview || {}
  const ship = workspaceSummary.shipping || {}
  const mat = workspaceSummary.materials || {}
  const pq = workspaceSummary.production_qc || {}
  const groups = [
    {
      key: 'overview',
      tone: 'tone-overview',
      title: t('dashboard.groupOverview'),
      items: [
        {
          key: 'total_active',
          label: t('dashboard.metricTotalActive'),
          value: o.total_active ?? 0,
        },
        {
          key: 'week_orders',
          label: t('dashboard.metricWeekOrders'),
          value: o.week_order_count ?? 0,
        },
        ...(auth.isAdmin
          ? [
              {
                key: 'week_amount',
                label: t('dashboard.metricWeekAmount'),
                value: o.week_order_amount ?? '0.00',
              },
            ]
          : []),
        {
          key: 'purchase_complete',
          label: t('dashboard.metricPurchaseComplete'),
          value: `${o.purchase_complete_count ?? 0} (${formatRate(o.purchase_complete_rate)})`,
        },
        {
          key: 'warehouse_complete',
          label: t('dashboard.metricWarehouseComplete'),
          value: `${o.warehouse_complete_count ?? 0} (${formatRate(o.warehouse_complete_rate)})`,
        },
      ],
    },
    {
      key: 'shipping',
      tone: 'tone-shipping',
      title: t('dashboard.groupShipping'),
      items: [
        {
          key: 'ship_overdue',
          label: t('dashboard.metricDeliveryOverdue'),
          value: ship.overdue ?? 0,
        },
        {
          key: 'ship_today',
          label: t('dashboard.metricDeliveryToday'),
          value: ship.today ?? 0,
        },
        {
          key: 'ship_soon',
          label: t('dashboard.metricDeliverySoon', { days: ship.ahead_days || 7 }),
          value: ship.soon ?? 0,
        },
        {
          key: 'ship_total',
          label: t('dashboard.metricShippingTotal'),
          value: ship.total ?? 0,
        },
      ],
    },
    {
      key: 'materials',
      tone: 'tone-materials',
      title: t('dashboard.groupMaterials'),
      items: [
        {
          key: 'mat_purchase',
          label: t('dashboard.metricPurchaseComplete'),
          value: formatRatio(mat.purchase_complete, mat.purchase_total),
        },
        {
          key: 'mat_warehouse',
          label: t('dashboard.metricWarehouseInbound'),
          value: formatRatio(mat.warehouse_complete, mat.warehouse_linked_total),
        },
        {
          key: 'mat_partial',
          label: t('dashboard.metricPartialInbound'),
          value: formatRatio(mat.partial_count, mat.partial_open_total),
        },
        {
          key: 'mat_updates',
          label: t('dashboard.metricArrivalsChanged'),
          value: mat.arrival_updates ?? 0,
        },
      ],
    },
    {
      key: 'production_qc',
      tone: 'tone-production',
      title: t('dashboard.groupProductionQc'),
      items: [
        {
          key: 'qc_incoming',
          label: t('dashboard.metricIncomingQc'),
          value: formatRatio(pq.incoming_qc_done, pq.incoming_qc_total),
        },
        {
          key: 'qc_finished',
          label: t('dashboard.metricFinishedQc'),
          value: formatRatio(pq.finished_qc_done, pq.finished_qc_total),
        },
        {
          key: 'prod_in',
          label: t('dashboard.metricProductionInProgress'),
          value: pq.production_in_progress ?? 0,
        },
        {
          key: 'prod_done',
          label: t('dashboard.metricProductionComplete'),
          value: pq.production_complete ?? 0,
        },
      ],
    },
  ]
  if (auth.isAdmin && workspaceSummary.approvals) {
    const ap = workspaceSummary.approvals
    groups.push({
      key: 'approvals',
      tone: 'tone-approvals',
      title: t('dashboard.groupApprovals'),
      items: [
        { key: 'ap_leave', label: t('dashboard.metricLeave'), value: ap.leave ?? 0 },
        { key: 'ap_todo', label: t('dashboard.metricApprovalsTodo'), value: ap.todo ?? 0 },
        { key: 'ap_done', label: t('dashboard.metricApprovalsDone'), value: ap.done ?? 0 },
      ],
    })
  }
  return groups
})

const metricCards = computed(() => {
  const s = payload.summary || {}
  const urgentMustSee =
    (s.delivery_overdue || 0) + (s.delivery_today || 0) + (s.milestone_overdue || 0)
  const windowMustSee =
    urgentMustSee + (s.delivery_soon || 0) + (s.milestone_soon || 0)
  const mustSee = mustSeeMode.value === 'window' ? windowMustSee : urgentMustSee
  const cards = [
    {
      key: 'must_see',
      value: mustSee,
      label: t('dashboard.metricMustSee'),
      tone: 'tone-must',
    },
  ]
  if (auth.isAdmin) {
    cards.push({
      key: 'approvals_todo',
      value: todoCount.value || 0,
      label: t('dashboard.metricApprovalsTodo'),
      tone: 'tone-approval',
    })
  }
  if (!auth.isCustomer) {
    cards.push({
      key: 'arrivals_open',
      value: arrivalOpenCount.value || 0,
      label: t('dashboard.metricArrivalsOpen'),
      tone: 'tone-warn',
    })
    cards.push({
      key: 'arrivals_changed',
      value: arrivalUnread.value || 0,
      label: t('dashboard.metricArrivalsChanged'),
      tone: 'tone-warn',
    })
  }
  if (auth.canReviewAttachment) {
    cards.push({
      key: 'attachments_pending',
      value: attachmentPendingCount.value || 0,
      label: t('dashboard.metricAttachmentsPending'),
      tone: 'tone-approval',
    })
  }
  cards.push({
    key: 'notifications_mention',
    value: mentionReplyCount.value || 0,
    label: t('dashboard.metricMentions'),
    tone: 'tone-must',
  })
  cards.push({
    key: 'notifications_unread',
    value: unreadCount.value || 0,
    label: t('dashboard.metricUnread'),
    tone: 'tone-info',
  })
  cards.push(
    {
      key: 'delivery_overdue',
      value: s.delivery_overdue || 0,
      label: t('dashboard.metricDeliveryOverdue'),
      tone: 'tone-danger',
    },
    {
      key: 'delivery_today',
      value: s.delivery_today || 0,
      label: t('dashboard.metricDeliveryToday'),
      tone: 'tone-warn',
    },
    {
      key: 'delivery_soon',
      value: s.delivery_soon || 0,
      label: t('dashboard.metricDeliverySoon', { days: aheadDays.value }),
      tone: 'tone-info',
    },
    {
      key: 'milestone_overdue',
      value: s.milestone_overdue || 0,
      label: t('dashboard.metricMilestoneOverdue'),
      tone: 'tone-danger',
    },
    {
      key: 'milestone_soon',
      value: s.milestone_soon || 0,
      label: t('dashboard.metricMilestoneSoon'),
      tone: 'tone-info',
    },
  )
  return cards
})

function setFilter(key) {
  if (!auth.isAdmin && key === 'approvals_todo') return
  if (auth.isCustomer && (key === 'arrivals_open' || key === 'arrivals_changed')) return
  if (!auth.canReviewAttachment && key === 'attachments_pending') return
  const next = activeFilter.value === key ? 'all' : key
  activeFilter.value = next
  if (SPECIAL_FILTERS.has(next)) {
    activeStage.value = ''
  }
  if (next === 'approvals_todo') loadApprovalsTodo()
  if (next === 'arrivals_open') loadArrivalsOpen({ withList: true })
  if (next === 'arrivals_changed') loadArrivalsChanged({ withList: true })
  if (next === 'attachments_pending') loadAttachmentsPending({ withList: true })
  if (next === 'notifications_unread') loadNotificationsUnread({ withList: true })
  if (next === 'notifications_mention') loadNotificationsMention({ withList: true })
}

function toggleStage(stage) {
  if (SPECIAL_FILTERS.has(activeFilter.value)) {
    activeFilter.value = 'all'
  }
  activeStage.value = activeStage.value === stage ? '' : stage
}

function clearFilters() {
  activeFilter.value = 'all'
  activeStage.value = ''
}

function approvalDisplayTitle(row) {
  if (!row?.title || APPROVAL_DEFAULT_TITLES[row.form_type] === row.title) {
    return t(`approval.types.${row.form_type}`)
  }
  return row.title
}

function formatApprovalDate(value) {
  return value ? String(value).replace('T', ' ').slice(0, 16) : ''
}

async function loadApprovalsTodo() {
  if (!auth.isAdmin) return
  approvalLoading.value = true
  try {
    const res = await approvalListApi({
      scope: 'todo',
      page: 1,
      page_size: 20,
      ordering: '-created_at',
    })
    approvalRows.value = res.data?.items || []
  } catch (e) {
    approvalRows.value = []
    toastLoadError(e)
  } finally {
    approvalLoading.value = false
  }
}

function openApproval(row) {
  if (!row?.id) return
  router.push({ name: 'approval-detail', params: { id: row.id } })
}

async function loadArrivalsOpen({ withList = false } = {}) {
  if (auth.isCustomer) return
  arrivalLoading.value = true
  try {
    const res = await arrivalOrdersApi({
      bucket: 'open',
      page: 1,
      page_size: withList || activeFilter.value === 'arrivals_open' ? 20 : 1,
    })
    const data = res.data || {}
    arrivalOpenCount.value = data.pagination?.count || 0
    if (withList || activeFilter.value === 'arrivals_open') {
      arrivalRows.value = data.items || []
    }
  } catch (e) {
    arrivalOpenCount.value = 0
    if (withList || activeFilter.value === 'arrivals_open') arrivalRows.value = []
    toastLoadError(e)
  } finally {
    arrivalLoading.value = false
  }
}

async function loadArrivalsChanged({ withList = false } = {}) {
  if (auth.isCustomer) return
  if (!(withList || activeFilter.value === 'arrivals_changed')) return
  arrivalLoading.value = true
  try {
    const res = await arrivalOrdersApi({
      changed: '1',
      page: 1,
      page_size: 20,
    })
    arrivalRows.value = res.data?.items || []
  } catch (e) {
    arrivalRows.value = []
    toastLoadError(e)
  } finally {
    arrivalLoading.value = false
  }
}

async function loadAttachmentsPending({ withList = false } = {}) {
  if (!auth.canReviewAttachment) return
  attachmentLoading.value = true
  try {
    const res = await attachmentPendingReviewApi({ limit: 50 })
    const data = res.data || {}
    attachmentPendingCount.value = data.count || 0
    if (withList || activeFilter.value === 'attachments_pending') {
      attachmentRows.value = data.items || []
    }
  } catch (e) {
    attachmentPendingCount.value = 0
    if (withList || activeFilter.value === 'attachments_pending') attachmentRows.value = []
    toastLoadError(e)
  } finally {
    attachmentLoading.value = false
  }
}

async function loadUnreadCount() {
  try {
    const res = await notificationUnreadApi()
    const data = res.data || {}
    unreadCount.value = data.unread || 0
    mentionUnreadCount.value = data.mention_unread || 0
    replyUnreadCount.value = data.reply_unread || 0
  } catch {
    unreadCount.value = 0
    mentionUnreadCount.value = 0
    replyUnreadCount.value = 0
  }
}

async function loadNotificationRows(params) {
  notificationLoading.value = true
  try {
    await loadUnreadCount()
    const res = await notificationListApi({
      unread_only: 1,
      page: 1,
      page_size: 20,
      ...params,
    })
    notificationRows.value = res.data?.items || []
  } catch (e) {
    notificationRows.value = []
    toastLoadError(e)
  } finally {
    notificationLoading.value = false
  }
}

async function loadNotificationsUnread({ withList = false } = {}) {
  if (!withList && activeFilter.value !== 'notifications_unread') {
    await loadUnreadCount()
    return
  }
  await loadNotificationRows({})
}

async function loadNotificationsMention({ withList = false } = {}) {
  if (!withList && activeFilter.value !== 'notifications_mention') {
    await loadUnreadCount()
    return
  }
  await loadNotificationRows({ event_types: 'mention,reply' })
}

async function approveAllPending() {
  if (!auth.canReviewAttachment || approveAllLoading.value) return
  try {
    await ElMessageBox.confirm(
      t('dashboard.approveAllPendingConfirm'),
      t('dashboard.approveAllPending'),
      { type: 'warning', confirmButtonText: t('common.confirm'), cancelButtonText: t('common.cancel') },
    )
  } catch {
    return
  }
  approveAllLoading.value = true
  try {
    const res = await attachmentApproveAllPendingApi()
    const count = res.data?.approved_count || 0
    ElMessage.success(t('dashboard.approveAllPendingDone', { count }))
    await loadAttachmentsPending({ withList: true })
  } catch (e) {
    toastLoadError(e, 'common.error')
  } finally {
    approveAllLoading.value = false
  }
}

function openArrivalRow(row) {
  if (row?.order_id) {
    router.push({ name: 'orders', query: { order: String(row.order_id) } })
    return
  }
  router.push({ name: 'arrivals' })
}

function openAttachmentRow(row) {
  if (!row?.order_id) return
  router.push({
    name: 'orders',
    query: {
      order: String(row.order_id),
      stage: row.stage || undefined,
      focusStage: '1',
    },
  })
}

function notificationEventLabel(type) {
  if (type === 'comment') return t('notification.comment')
  if (type === 'advance') return t('notification.advance')
  if (type === 'rollback') return t('notification.rollback')
  if (type === 'mention') return t('notification.mention')
  if (type === 'reply') return t('notification.reply')
  if (type === 'delivery_due') return t('notification.deliveryDue')
  if (type === 'milestone_due') return t('notification.milestoneDue')
  if (type === 'upload') return t('notification.upload')
  return type || '—'
}

async function openNotificationRow(row) {
  if (!row?.id) return
  try {
    await notificationReadApi(row.id)
  } catch {
    /* still navigate */
  }
  router.push({
    name: 'orders',
    query: {
      order: String(row.order),
      stage: row.stage || 'order',
      focusStage: '1',
    },
  })
  unreadCount.value = Math.max(0, (unreadCount.value || 0) - 1)
  if (row.event_type === 'mention') {
    mentionUnreadCount.value = Math.max(0, (mentionUnreadCount.value || 0) - 1)
  }
  if (row.event_type === 'reply') {
    replyUnreadCount.value = Math.max(0, (replyUnreadCount.value || 0) - 1)
  }
  notificationRows.value = notificationRows.value.filter((item) => item.id !== row.id)
}

async function load() {
  loading.value = true
  try {
    const res = await orderAttentionApi({
      limit: 50,
    })
    const data = res.data || {}
    payload.as_of = data.as_of || ''
    payload.summary = data.summary || {}
    payload.stage_backlog = data.stage_backlog || []
    payload.delivery = data.delivery || []
    payload.milestone = data.milestone || []
    if (data.ahead_days != null) aheadDays.value = Number(data.ahead_days) || ATTENTION_AHEAD_DAYS
  } catch (e) {
    toastLoadError(e)
  } finally {
    loading.value = false
  }
}

async function loadWorkspaceSummary() {
  if (auth.isCustomer) return
  workspaceLoading.value = true
  try {
    const res = await orderWorkspaceSummaryApi()
    const data = res.data || {}
    workspaceSummary.as_of = data.as_of || ''
    workspaceSummary.week_start = data.week_start || ''
    workspaceSummary.week_end = data.week_end || ''
    workspaceSummary.overview = data.overview || {}
    workspaceSummary.shipping = data.shipping || {}
    workspaceSummary.materials = data.materials || {}
    workspaceSummary.production_qc = data.production_qc || {}
    workspaceSummary.approvals = data.approvals || null
  } catch (e) {
    toastLoadError(e)
  } finally {
    workspaceLoading.value = false
  }
}

async function loadWeather() {
  if (auth.isCustomer) return
  weatherLoading.value = true
  try {
    const res = await workspaceWeatherApi()
    const data = res.data || {}
    weather.as_of = data.as_of || ''
    weather.weekday = data.weekday || ''
    weather.city = data.city || ''
    weather.available = Boolean(data.available)
    weather.temperature_c = data.temperature_c ?? null
    weather.weather_code = data.weather_code ?? null
    weather.weather_label = data.weather_label || null
  } catch (e) {
    weather.available = false
    toastLoadError(e)
  } finally {
    weatherLoading.value = false
  }
}

async function loadStaffWall() {
  if (auth.isCustomer) return
  staffLoading.value = true
  try {
    const res = await workspaceStaffStatusListApi()
    const data = res.data || {}
    staffItems.value = Array.isArray(data.items) ? data.items : []
  } catch (e) {
    staffItems.value = []
    toastLoadError(e)
  } finally {
    staffLoading.value = false
  }
}

async function updateStaffStatus(row, status) {
  if (!canEditStaffStatus(row) || !status) return
  staffSavingId.value = row.user_id
  try {
    await workspaceStaffStatusUpdateApi(row.user_id, {
      status,
      note: row.work_note || '',
    })
    row.work_status = status
    ElMessage.success(t('common.saved'))
  } catch (e) {
    toastLoadError(e, 'common.saveFailed')
  } finally {
    staffSavingId.value = null
  }
}

async function loadSchedule() {
  scheduleLoading.value = true
  try {
    const today = new Date()
    const from = formatDate(today)
    const to = formatDate(addDays(today, SCHEDULE_DAYS - 1))
    const res = await orderScheduleApi({ from, to })
    const orders = Array.isArray(res.data) ? res.data : []
    const byDate = new Map()
    for (let i = 0; i < SCHEDULE_DAYS; i += 1) {
      const date = formatDate(addDays(today, i))
      byDate.set(date, [])
    }
    for (const order of orders) {
      const delivery = order.delivery_date
      if (delivery && byDate.has(delivery)) {
        byDate.get(delivery).push({
          key: `d-${order.id}-${delivery}`,
          order_id: order.id,
          order_no: order.order_no,
          name: order.name || '',
          source: 'delivery',
        })
      }
      for (const m of order.milestones || []) {
        if (m.date && byDate.has(m.date)) {
          byDate.get(m.date).push({
            key: `m-${m.id || `${order.id}-${m.date}`}`,
            order_id: order.id,
            order_no: order.order_no,
            name: order.name || '',
            source: 'milestone',
            kind: m.kind,
            title: m.title,
          })
        }
      }
    }
    const todayStr = formatDate(today)
    scheduleDays.value = [...byDate.entries()]
      .filter(([, items]) => items.length > 0)
      .map(([date, items]) => ({
        date,
        isToday: date === todayStr,
        items,
      }))
  } catch {
    scheduleDays.value = []
  } finally {
    scheduleLoading.value = false
  }
}

async function loadOtherDelivery({ append = false } = {}) {
  if (append && (otherLoading.value || otherLoadingMore.value || !hasMoreOther.value)) return
  const requestId = ++otherRequestId
  const page = append ? otherPagination.page + 1 : 1
  if (append) otherLoadingMore.value = true
  else otherLoading.value = true
  try {
    const res = await orderOtherDeliveryApi({
      ahead: aheadDays.value,
      page,
      page_size: otherPagination.page_size,
    })
    if (requestId !== otherRequestId) return
    const data = res.data || {}
    const items = Array.isArray(data.items) ? data.items : []
    const pg = data.pagination || {}
    if (append) {
      const seen = new Set(otherItems.value.map((row) => row.order_id))
      const fresh = items.filter((row) => !seen.has(row.order_id))
      otherItems.value = otherItems.value.concat(fresh)
      otherPagination.page = page
      otherPagination.count = fresh.length ? (pg.count || 0) : otherItems.value.length
    } else {
      otherItems.value = items
      otherPagination.page = 1
      otherPagination.count = pg.count || 0
    }
    otherPagination.page_size = pg.page_size || otherPagination.page_size
  } catch (e) {
    if (requestId !== otherRequestId) return
    toastLoadError(e)
  } finally {
    if (requestId === otherRequestId) {
      otherLoading.value = false
      otherLoadingMore.value = false
      nextTick(() => maybeLoadMoreOther())
    }
  }
}

function maybeLoadMoreOther() {
  const el = otherSentinel.value
  if (!el || otherLoading.value || otherLoadingMore.value || !hasMoreOther.value) return
  const rect = el.getBoundingClientRect()
  if (rect.top <= window.innerHeight + 120) loadOtherDelivery({ append: true })
}

function setupOtherObserver() {
  if (otherObserver) otherObserver.disconnect()
  if (!otherSentinel.value) return
  otherObserver = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        loadOtherDelivery({ append: true })
      }
    },
    { root: null, rootMargin: '120px' },
  )
  otherObserver.observe(otherSentinel.value)
}

function refreshAll() {
  const tasks = [
    load().then(() => loadOtherDelivery()),
    loadWorkspaceSummary(),
    loadWeather(),
    loadStaffWall(),
    loadSchedule(),
    loadUnreadCount(),
  ]
  if (!auth.isCustomer) {
    tasks.push(refreshArrivalUnread())
    tasks.push(loadArrivalsOpen({ withList: activeFilter.value === 'arrivals_open' }))
    if (activeFilter.value === 'arrivals_changed') {
      tasks.push(loadArrivalsChanged({ withList: true }))
    }
  }
  if (auth.canReviewAttachment) {
    tasks.push(loadAttachmentsPending({ withList: activeFilter.value === 'attachments_pending' }))
  }
  if (auth.isAdmin) {
    tasks.push(refreshApprovalTodo())
    if (activeFilter.value === 'approvals_todo') tasks.push(loadApprovalsTodo())
  }
  if (activeFilter.value === 'notifications_unread') {
    tasks.push(loadNotificationsUnread({ withList: true }))
  }
  if (activeFilter.value === 'notifications_mention') {
    tasks.push(loadNotificationsMention({ withList: true }))
  }
  return Promise.all(tasks)
}

function openOrder(row) {
  if (!row?.order_id) return
  router.push({ name: 'orders', query: { order: String(row.order_id) } })
}

onMounted(async () => {
  await refreshAll()
  await nextTick()
  setupOtherObserver()
})

onBeforeUnmount(() => {
  if (otherObserver) otherObserver.disconnect()
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.header-tools {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.as-of-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin: 0 0 12px;
}
.as-of-weather {
  min-width: 0;
}
.as-of {
  margin: 0;
  font-size: 13px;
}
.weather-line {
  margin: 4px 0 0;
  font-size: 13px;
  color: #334155;
  min-height: 20px;
}
.staff-wall {
  margin-bottom: 14px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--erp-border, #e5e7eb);
}
.staff-wall-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 240px;
  overflow: auto;
}
.staff-wall-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid transparent;
}
.staff-wall-item.is-on-leave {
  background: #fff7ed;
  border-color: #fdba74;
}
.staff-wall-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.staff-wall-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.staff-wall-main strong {
  font-size: 14px;
  color: #0f172a;
}
.staff-wall-item.is-on-leave .staff-wall-main strong {
  font-size: 15px;
  font-weight: 700;
}
.staff-wall-balance {
  font-size: 15px;
  font-weight: 700;
  line-height: 1.2;
  color: #0f172a;
}
.staff-wall-item.is-on-leave .staff-wall-balance {
  color: #c2410c;
}
.staff-wall-status {
  font-size: 12px;
  line-height: 1.4;
  color: #64748b;
}
.staff-status-select {
  width: 100%;
}
.must-see-toggle {
  flex-shrink: 0;
}
.notif-hint {
  margin-left: 6px;
  font-size: 12px;
  color: var(--erp-accent, #0f766e);
}
.ops-layout {
  display: grid;
  grid-template-columns: minmax(180px, 220px) minmax(0, 1fr) minmax(220px, 280px);
  gap: 16px;
  align-items: start;
}
.ops-side {
  position: sticky;
  top: 12px;
  padding: 14px;
}
.ops-main {
  min-width: 0;
}
.workspace-summary {
  margin-bottom: 16px;
}
.metric-groups {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(128px, 1fr));
  gap: 6px;
}
.metric-group {
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: var(--erp-radius-lg, 12px);
  padding: 6px 8px;
  background: #fff;
  min-width: 0;
}
.metric-group-title {
  margin: 0 0 4px;
  font-size: 12px;
  font-weight: 700;
  color: #334155;
}
.metric-group-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 3px;
}
.metric-group-item {
  min-width: 0;
}
.metric-group-label {
  display: block;
  font-size: 11px;
  line-height: 1.3;
  color: var(--erp-muted, #64748b);
}
.metric-group-value {
  display: block;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.15;
  color: #0f172a;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.metric-group.tone-overview {
  background: #f8fafc;
}
.metric-group.tone-shipping {
  background: #e7f0f8;
}
.metric-group.tone-materials {
  background: #fff0e7;
}
.metric-group.tone-production {
  background: #e7f5e5;
}
.metric-group.tone-approvals {
  background: #f9eafb;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(148px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.metric-card {
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: var(--erp-radius-lg, 12px);
  background: #fff;
  padding: 12px 10px;
  text-align: left;
  cursor: pointer;
  transition: box-shadow 0.15s ease, transform 0.15s ease, outline-color 0.15s ease;
}
.metric-card:hover {
  box-shadow: var(--erp-shadow-lg, 0 6px 18px rgba(15, 23, 42, 0.08));
  transform: translateY(-1px);
}
.metric-card.active {
  outline: 2px solid var(--erp-accent, #0f766e);
  outline-offset: 1px;
}
.metric-value {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
  color: #0f172a;
}
.metric-label {
  margin-top: 6px;
  font-size: 13px;
  color: var(--erp-muted, #6b7280);
}
.tone-must {
  border-color: #fbcfe8;
  background: linear-gradient(180deg, #fdf2f8 0%, #fff 70%);
}
.tone-must .metric-value {
  color: #be185d;
}
.tone-approval {
  border-color: #ddd6fe;
  background: linear-gradient(180deg, #f5f3ff 0%, #fff 70%);
}
.tone-approval .metric-value {
  color: #6d28d9;
}
.tone-danger {
  border-color: var(--erp-level-overdue-border, #fecaca);
  background: linear-gradient(180deg, var(--erp-level-overdue-bg, #fff5f5) 0%, #fff 70%);
}
.tone-danger .metric-value {
  color: var(--erp-level-overdue, #dc2626);
}
.tone-warn {
  border-color: var(--erp-level-today-border, #fed7aa);
  background: linear-gradient(180deg, var(--erp-level-today-bg, #fff7ed) 0%, #fff 70%);
}
.tone-warn .metric-value {
  color: var(--erp-level-today, #ea580c);
}
.tone-info {
  border-color: var(--erp-level-soon-border, #bfdbfe);
  background: linear-gradient(180deg, var(--erp-level-soon-bg, #eff6ff) 0%, #fff 70%);
}
.tone-info .metric-value {
  color: var(--erp-level-soon, #2563eb);
}
.panel {
  margin-bottom: 16px;
}
.todo-panel {
  padding-top: 4px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.section-head .section-title {
  margin: 0;
}
.view-toggle :deep(.el-button) {
  padding: 8px 10px;
}
.section-title {
  margin: 0 0 12px;
  font-size: 16px;
  font-weight: 650;
}
.section-title-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}
.section-count {
  font-size: 13px;
  font-weight: 500;
  color: var(--erp-muted, #6b7280);
}
.stage-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.stage-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 10px;
  background: #f8fafc;
  padding: 10px 12px;
  cursor: pointer;
  text-align: left;
}
.stage-item:hover,
.stage-item.active {
  border-color: var(--erp-accent, #0f766e);
  background: #f0fdfa;
}
.stage-name {
  font-size: 13px;
  color: #334155;
}
.stage-count {
  font-weight: 700;
  color: #0f172a;
}
.cover-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 14px;
  padding: 4px 2px 12px;
}
.cover-card {
  display: flex;
  flex-direction: column;
  background: #fff;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 12px;
  overflow: hidden;
  cursor: pointer;
}
.cover-card:hover {
  border-color: var(--erp-accent, #0f766e);
  box-shadow: var(--erp-shadow-md, 0 4px 14px rgba(15, 23, 42, 0.06));
}
.cover-media {
  position: relative;
  aspect-ratio: 4 / 3;
  background: #f1f5f9;
}
.cover-img {
  width: 100%;
  height: 100%;
  display: block;
}
.cover-img :deep(img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.cover-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  color: #94a3b8;
  font-size: 13px;
}
.cover-body {
  padding: 10px 12px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.cover-title {
  margin: 0;
  font-size: 13px;
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cover-meta {
  margin: 0;
  font-size: 12px;
  line-height: 1.4;
}
.type-tag {
  display: inline-flex;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}
.type-tag.delivery {
  background: #eff6ff;
  color: #1d4ed8;
}
.type-tag.milestone {
  background: #f5f3ff;
  color: #6d28d9;
}
.level-tag {
  font-weight: 600;
}
.level-tag.overdue {
  color: var(--erp-level-overdue, #dc2626);
}
.level-tag.today {
  color: var(--erp-level-today, #ea580c);
}
.level-tag.soon {
  color: var(--erp-level-soon, #2563eb);
}
.empty-hint {
  margin-top: 8px;
  font-size: 13px;
}
.list-sentinel {
  min-height: 24px;
  margin-top: 8px;
  text-align: center;
  font-size: 13px;
}
.schedule-hint {
  margin: -4px 0 12px;
  font-size: 12px;
}
.schedule-days {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: calc(100vh - 220px);
  overflow: auto;
}
.schedule-day-title {
  margin: 0 0 6px;
  font-size: 13px;
  font-weight: 650;
  display: flex;
  align-items: center;
  gap: 8px;
}
.today-pill {
  font-size: 11px;
  font-weight: 600;
  color: #ea580c;
  background: #fff7ed;
  border-radius: 999px;
  padding: 1px 6px;
}
.schedule-items {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.schedule-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 8px;
  background: #fff;
  padding: 8px 10px;
  cursor: pointer;
  text-align: left;
}
.schedule-item:hover {
  border-color: var(--erp-accent, #0f766e);
}
.schedule-item-text {
  font-size: 13px;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.schedule-open-btn {
  width: 100%;
  margin-top: 12px;
}
@media (max-width: 1200px) {
  .ops-layout {
    grid-template-columns: minmax(160px, 200px) minmax(0, 1fr);
  }
  .ops-side-right {
    grid-column: 1 / -1;
    position: static;
  }
  .schedule-days {
    max-height: none;
  }
}
@media (max-width: 1400px) {
  .metric-groups {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 900px) {
  .ops-layout {
    grid-template-columns: 1fr;
  }
  .ops-side {
    position: static;
  }
  .metric-groups {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .metric-grid {
    grid-template-columns: repeat(auto-fill, minmax(136px, 1fr));
  }
}
@media (max-width: 560px) {
  .metric-grid {
    grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  }
  .metric-groups {
    grid-template-columns: 1fr;
  }
  .metric-group-grid {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
