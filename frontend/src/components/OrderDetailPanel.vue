<template>
  <div class="detail-panel" v-loading="loading">
    <div v-if="order" class="detail-inner">
      <div class="detail-head">
        <div class="detail-heading">
          <h1>{{ t('order.detailTitle') }}</h1>
          <p>{{ t('order.detailSubtitle') }}</p>
        </div>
      <div class="detail-actions">
        <el-button v-if="showClose" :icon="ArrowLeft" @click="emit('close')">
          {{ t('order.backToList') }}
        </el-button>
        <el-button
          v-if="order && !loading && auth.canManageOrders"
          @click="emit('request-duplicate', order)"
        >
          {{ t('order.duplicate') }}
        </el-button>
        <el-button v-if="order && !loading" @click="printDetail">
          {{ t('order.print') }}
        </el-button>
        <el-button v-if="canRollbackOrder" :loading="rollingBack" @click="rollback">
          {{ isSampleOrder ? t('order.sampleRollback') : t('order.rollback') }}
        </el-button>
        <el-button
          v-if="order && !loading && auth.canDeleteOrders"
          type="danger"
          :loading="deleting"
          @click="deleteOrder"
        >
          {{ t('order.delete') }}
        </el-button>
        <el-button
          v-if="!isSampleOrder && order.current_stage === 'production' && auth.canUploadOrAdvance('production')"
          type="primary"
          @click="completeProduction"
          :loading="completingProduction"
        >
          {{ t('order.completeProduction') }}
        </el-button>
        <el-button
          v-if="isSampleOrder ? canManageSampleLifecycle && order.current_stage === 'order' : (order.current_stage !== 'done' && (auth.isAdmin || (order.current_stage === 'shipping' && auth.canUploadOrAdvance('shipping'))))"
          type="primary"
          @click="advance"
          :loading="advancing"
        >
          {{ isSampleOrder ? t('order.sampleComplete') : t('order.completeOrder') }}
        </el-button>
      </div>
      </div>

      <div class="card-block hero">
        <div class="hero-media">
          <div class="hero-image">
            <el-image
              v-if="order.cover_image_url"
              :src="order.cover_image_url"
              :preview-src-list="[order.cover_image_url]"
              preview-teleported
              fit="cover"
            />
            <el-icon v-else><Picture /></el-icon>
          </div>
          <button v-if="auth.canEditOrderMeta" type="button" class="hero-change" @click="changeCover">
            + {{ t('order.changeCover') }}
          </button>
        </div>
        <div class="hero-info">
          <h2 class="hero-title">{{ order.name || order.order_no }}</h2>
          <p class="hero-sub">
            {{ [order.order_no, order.customer_detail?.name, order.end_customer_detail?.name].filter(Boolean).join(' · ') }}
          </p>
          <div class="hero-tags">
            <span class="erp-pill" :class="`stage-${order.current_stage}`">
              {{ t(`order.stages.${order.current_stage}`) }}
            </span>
            <span v-if="overdueLabel" class="erp-pill red">{{ overdueLabel }}</span>
            <span class="erp-pill">{{ isSampleOrder ? t('order.typeSample') : t('order.typeProduction') }}</span>
          </div>
          <p v-if="order.created_at" class="hero-sub">
            {{ t('order.registeredAt') }}：{{ formatTime(order.created_at) }} · {{ t('order.owner') }}：{{ order.created_by_name || '—' }}
          </p>
          <div v-if="readyPercent != null" class="erp-meter" :title="t('order.readyRate')">
            <span class="erp-meter-track">
              <span class="erp-meter-fill" :class="{ low: readyPercent < 80 }" :style="{ width: `${readyPercent}%` }" />
            </span>
            <b>{{ readyPercent }}%</b>
          </div>
        </div>
        <div class="hero-metrics">
          <div v-if="order.quantity != null" class="metric">
            <span>{{ t('order.quantity') }}</span>
            <strong>{{ Number(order.quantity).toLocaleString() }}</strong>
          </div>
          <div class="metric">
            <span>{{ isSampleOrder ? t('order.sampleArrivalDate') : t('order.deliveryDate') }}</span>
            <strong :class="{ 'danger-text': overdueLabel }">{{ order.delivery_date || '—' }}</strong>
            <el-button
              v-if="!isSampleOrder && auth.canEditOrders"
              class="delivery-change-action"
              link
              type="primary"
              size="small"
              @click="openDeliveryChange"
            >
              {{ t('order.deliveryChange.change') }}
            </el-button>
          </div>
          <div class="metric">
            <span>{{ t('order.startDate') }}</span>
            <strong>{{ order.start_date || '—' }}</strong>
          </div>
        </div>
      </div>

      <section v-if="isSampleOrder" class="sample-board">
        <h3 class="sample-board-title">{{ t('order.sampleBoardTitle') }}</h3>
        <div class="sample-board-grid">
          <div class="sample-board-item">
            <span class="sample-board-label">{{ t('order.sampleCost') }}</span>
            <strong>{{ formatSampleMoney(order.sample_cost) }}</strong>
          </div>
          <div class="sample-board-item">
            <span class="sample-board-label">{{ t('order.sampleShippingFee') }}</span>
            <strong>{{ formatSampleMoney(order.sample_shipping_fee) }}</strong>
          </div>
          <div class="sample-board-item">
            <span class="sample-board-label">{{ t('order.sampleArrivalDate') }}</span>
            <strong>{{ order.delivery_date || '—' }}</strong>
          </div>
          <div class="sample-board-item">
            <span class="sample-board-label">{{ t('order.sampleStatus') }}</span>
            <strong>
              {{
                order.current_stage === 'done'
                  ? t('order.sampleStatusDone')
                  : t('order.sampleStatusActive')
              }}
            </strong>
          </div>
        </div>
        <StageFileTree
          :order-id="order.id"
          stage="order"
          :can-review="false"
          :force-upload="canManageSampleLifecycle"
          @changed="onWorkbenchChanged"
        />
      </section>

      <el-dialog
        v-model="deliveryChangeVisible"
        :title="t('order.deliveryChange.change')"
        width="440px"
        append-to-body
        @closed="resetDeliveryChangeForm"
      >
        <el-form
          ref="deliveryChangeFormRef"
          label-width="90px"
          :model="deliveryChangeForm"
          :rules="deliveryChangeRules"
          scroll-to-error
          @submit.prevent="saveDeliveryChange"
        >
          <el-form-item :label="t('order.deliveryDate')" prop="delivery_date" required>
            <el-date-picker
              v-model="deliveryChangeForm.delivery_date"
              type="date"
              value-format="YYYY-MM-DD"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item
            v-if="deliveryChangeDateDiffers"
            :label="t('order.deliveryChange.reason')"
            prop="reason"
            required
          >
            <el-input
              v-model="deliveryChangeForm.reason"
              type="textarea"
              :rows="2"
              maxlength="200"
              show-word-limit
              :placeholder="t('order.deliveryChange.reasonPlaceholder')"
            />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="deliveryChangeVisible = false">{{ t('common.cancel') }}</el-button>
          <el-button type="primary" :loading="deliveryChangeSaving" @click="saveDeliveryChange">
            {{ t('common.confirm') }}
          </el-button>
        </template>
      </el-dialog>

      <el-dialog
        v-model="milestoneDialogVisible"
        :title="t('order.milestones.add')"
        width="440px"
        append-to-body
        @closed="resetMilestoneForm"
      >
        <el-form
          ref="milestoneFormRef"
          label-width="90px"
          :model="milestoneForm"
          :rules="milestoneFormRules"
          scroll-to-error
          @submit.prevent="saveMilestone"
        >
          <el-form-item :label="t('order.milestones.kind')" prop="kind">
            <el-select v-model="milestoneForm.kind" style="width: 100%" @change="onMilestoneKindChange">
              <el-option
                v-for="opt in milestoneKindOptions"
                :key="opt.value"
                :label="opt.label"
                :value="opt.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item :label="t('order.milestones.date')" prop="date" required>
            <el-date-picker
              v-model="milestoneForm.date"
              type="date"
              value-format="YYYY-MM-DD"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item
            :label="t('order.milestones.note')"
            :prop="milestoneForm.kind === 'other' ? 'title' : undefined"
            :required="milestoneForm.kind === 'other'"
          >
            <el-input v-model="milestoneForm.title" maxlength="200" />
          </el-form-item>
          <el-form-item :label="t('order.milestones.quantity')">
            <el-input-number v-model="milestoneForm.quantity" :min="1" controls-position="right" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="milestoneDialogVisible = false">{{ t('common.cancel') }}</el-button>
          <el-button type="primary" :loading="milestoneSaving" @click="saveMilestone">
            {{ t('common.create') }}
          </el-button>
        </template>
      </el-dialog>

      <OrderImageSection
        v-if="isSampleOrder"
        ref="imageSectionRef"
        class="card-block"
        :order="order"
        @updated="onImageUpdated"
      />

      <template v-else>
        <OrderDocumentsOverview :docs="orderDocuments" />

        <div class="card-block stage-bar">
          <button
            v-for="s in stageKeys"
            :key="s"
            class="stage-tab"
            :class="chipClass(s)"
            type="button"
            @click="activeStage = s"
          >
            <el-icon><component :is="STAGE_ICONS[s]" /></el-icon>
            <span>{{ t(`order.stages.${s}`) }}<template v-if="chipClass(s).done"> ✓</template></span>
          </button>
          <el-tag
            v-if="order.shortage_in_production"
            class="shortage-tag"
            type="warning"
            effect="plain"
            size="small"
          >
            {{ t('order.shortageInProduction') }}
          </el-tag>
        </div>

        <div class="stage-hint">
          <el-icon><component :is="STAGE_ICONS[activeStage]" /></el-icon>
          <span>{{ t(`order.stageHints.${activeStage}`) }}</span>
        </div>

        <OrderArrivalBlock
          v-if="!auth.isCustomer"
          :order-no="order.order_no"
          @status="arrivalStatus = $event"
        />

        <StageWorkbench
          :key="order.id"
          ref="workbenchRef"
          :order-id="order.id"
          :stage="activeStage"
          :can-review="auth.canReviewAttachment && needsReview"
          :can-view-files="auth.canViewStageFiles(activeStage)"
          @changed="onWorkbenchChanged"
        >
          <div v-show="activeStage === 'order'" class="card-block milestones-block">
            <div class="milestones-header">
              <h3 class="milestones-title">{{ t('order.milestones.title') }}</h3>
              <el-button
                v-if="auth.canEditOrderMeta"
                size="small"
                type="primary"
                plain
                @click="openMilestoneCreate"
              >
                {{ t('order.milestones.add') }}
              </el-button>
            </div>
            <ul v-if="deliveryChanges.length" class="delivery-change-log">
              <li v-for="row in deliveryChanges" :key="row.id" class="delivery-change-item">
                <span>{{
                  t('order.deliveryChange.historyLine', {
                    from: formatMonthDay(row.from_date),
                    to: formatMonthDay(row.to_date),
                    reason: row.reason,
                  })
                }}</span>
                <span class="delivery-change-meta muted">
                  {{ row.actor_name || '—' }} · {{ formatTime(row.created_at) }}
                </span>
              </li>
            </ul>
            <EmptyState
              v-if="!milestones.length"
              class="milestones-empty"
              size="inline"
              :text="t('order.milestones.empty')"
            />
            <ul v-else class="milestones-list">
              <li
                v-for="m in milestones"
                :key="m.id"
                class="milestone-row"
                :class="{ overdue: isMilestoneOverdue(m), done: m.is_done }"
              >
                <div class="milestone-main">
                  <span class="milestone-kind">{{ kindLabel(m.kind) }}</span>
                  <span class="milestone-date">{{ m.date }}</span>
                  <span v-if="m.title" class="milestone-note">{{ m.title }}</span>
                  <span v-if="m.quantity != null" class="milestone-qty muted">
                    × {{ m.quantity }}
                  </span>
                  <span v-if="m.is_done" class="milestone-status done-tag">
                    {{ t('order.milestones.done') }}
                    <template v-if="m.done_at"> · {{ m.done_at }}</template>
                  </span>
                  <span v-else-if="isMilestoneOverdue(m)" class="milestone-status overdue-tag">
                    {{ t('order.milestones.overdue') }}
                  </span>
                </div>
                <div v-if="auth.canEditOrderMeta" class="milestone-actions">
                  <el-button
                    v-if="!m.is_done"
                    size="small"
                    text
                    type="primary"
                    :loading="milestoneBusyId === m.id"
                    @click="markMilestoneDone(m)"
                  >
                    {{ t('order.milestones.markDone') }}
                  </el-button>
                  <el-button
                    size="small"
                    text
                    type="danger"
                    :loading="milestoneBusyId === m.id"
                    @click="deleteMilestone(m)"
                  >
                    {{ t('common.delete') }}
                  </el-button>
                </div>
              </li>
            </ul>
          </div>

          <OrderImageSection
            v-show="activeStage === 'order'"
            ref="imageSectionRef"
            class="card-block stage-images"
            :order="order"
            @updated="onImageUpdated"
          />
        </StageWorkbench>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, provide, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft, Box, Document, Download, Picture, Setting, Van } from '@element-plus/icons-vue'
import {
  orderAdvanceApi,
  orderCompleteProductionApi,
  orderDeleteApi,
  orderDetailApi,
  orderMilestoneCreateApi,
  orderMilestoneDeleteApi,
  orderMilestoneListApi,
  orderMilestoneUpdateApi,
  orderRollbackApi,
  orderUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/formatDateTime'
import { formatAttentionOffset } from '@/utils/attention'
import EmptyState from '@/components/EmptyState.vue'
import OrderArrivalBlock from '@/components/OrderArrivalBlock.vue'
import OrderDocumentsOverview from '@/components/OrderDocumentsOverview.vue'
import OrderImageSection from '@/components/OrderImageSection.vue'
import StageFileTree from '@/components/StageFileTree.vue'
import { useOrderDocuments } from '@/composables/useOrderDocuments'

const StageWorkbench = defineAsyncComponent(() => import('@/components/StageWorkbench.vue'))

const props = defineProps({
  orderId: { type: [Number, String], required: true },
  initialStage: { type: String, default: '' },
  focusStage: { type: Boolean, default: false },
  showClose: { type: Boolean, default: true },
})

const emit = defineEmits(['close', 'changed', 'loaded', 'request-duplicate', 'deleted'])

const { t, locale } = useI18n()
const auth = useAuthStore()
const order = ref(null)
const isSampleOrder = computed(() => order.value?.order_type === 'sample')
const canRollbackOrder = computed(() => {
  if (!order.value) return false
  return isSampleOrder.value
    ? canManageSampleLifecycle.value && order.value.current_stage === 'done'
    : auth.canRollback(order.value.current_stage)
})
const overdueLabel = computed(() => {
  const o = order.value
  if (!o || isSampleOrder.value || o.current_stage === 'done' || !o.delivery_date) return ''
  const due = new Date(`${o.delivery_date}T00:00:00`)
  if (Number.isNaN(due.getTime())) return ''
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const offset = Math.round((due - today) / 86400000)
  return offset < 0 ? formatAttentionOffset(t, offset) : ''
})

const canManageSampleLifecycle = computed(() => auth.isAdmin || auth.isPurchase)
// 共享给子面板（如出货单），避免它们重复请求同一份订单详情
provide('orderDetail', order)

function formatSampleMoney(value) {
  if (value == null || value === '') return '—'
  const num = Number(value)
  if (!Number.isFinite(num)) return '—'
  const currency = order.value?.sample_currency || 'CNY'
  return `${num.toFixed(2)} ${currency}`
}
const loading = ref(false)
const advancing = ref(false)
const completingProduction = ref(false)
const rollingBack = ref(false)
const deleting = ref(false)
const stageKeys = ['order', 'purchase', 'warehouse', 'production', 'shipping']
const activeStage = ref('order')
const workbenchRef = ref(null)
const orderDocuments = useOrderDocuments({
  // 样品单没有这四张单据，不请求总览
  orderId: () => (order.value && !isSampleOrder.value ? order.value.id : null),
  workbench: workbenchRef,
})
provide('orderDocuments', orderDocuments)
const STAGE_ICONS = { order: Document, purchase: Box, warehouse: Download, production: Setting, shipping: Van }
const imageSectionRef = ref(null)
const arrivalStatus = ref(null)
const readyPercent = computed(() => {
  const status = arrivalStatus.value
  if (!status?.total) return null
  return Math.round((Number(status.complete || 0) / Number(status.total)) * 100)
})
watch(
  () => props.orderId,
  () => {
    arrivalStatus.value = null
  },
)
const milestones = ref([])
const milestoneBusyId = ref(null)
const milestoneDialogVisible = ref(false)
const milestoneSaving = ref(false)
const milestoneFormRef = ref(null)
const milestoneForm = reactive({
  kind: 'confirm_sample',
  date: '',
  title: '',
  quantity: null,
})
const deliveryChanges = computed(() => order.value?.delivery_changes || [])
const deliveryChangeVisible = ref(false)
const deliveryChangeSaving = ref(false)
const deliveryChangeFormRef = ref(null)
const deliveryChangeForm = reactive({
  delivery_date: '',
  reason: '',
})
const deliveryChangeDateDiffers = computed(() => {
  return String(deliveryChangeForm.delivery_date || '') !== String(order.value?.delivery_date || '')
})
const deliveryChangeRules = computed(() => {
  const rules = {
    delivery_date: [{ required: true, message: t('order.fillRequired'), trigger: 'change' }],
  }
  if (deliveryChangeDateDiffers.value) {
    rules.reason = [
      {
        required: true,
        trigger: 'blur',
        validator: (_rule, value, callback) => {
          if (!String(value || '').trim()) callback(new Error(t('order.deliveryChange.reasonRequired')))
          else callback()
        },
      },
    ]
  }
  return rules
})

function resetDeliveryChangeForm() {
  deliveryChangeForm.delivery_date = order.value?.delivery_date || ''
  deliveryChangeForm.reason = ''
  deliveryChangeFormRef.value?.clearValidate()
}

function openDeliveryChange() {
  resetDeliveryChangeForm()
  deliveryChangeVisible.value = true
}

function formatMonthDay(isoDate) {
  const text = String(isoDate || '').slice(0, 10)
  const parts = text.split('-')
  if (parts.length !== 3) return text || '—'
  const year = Number(parts[0])
  const month = Number(parts[1])
  const day = Number(parts[2])
  if (!month || !day) return text
  const thisYear = new Date().getFullYear()
  if (locale.value === 'ko-KR') {
    return year === thisYear ? `${month}월 ${day}일` : `${year}년 ${month}월 ${day}일`
  }
  return year === thisYear ? `${month}月${day}日` : `${year}年${month}月${day}日`
}

async function saveDeliveryChange() {
  try {
    await deliveryChangeFormRef.value?.validate()
  } catch {
    return
  }
  if (!deliveryChangeDateDiffers.value) {
    deliveryChangeVisible.value = false
    return
  }
  deliveryChangeSaving.value = true
  try {
    const res = await orderUpdateApi(order.value.id, {
      delivery_date: deliveryChangeForm.delivery_date,
      delivery_change_reason: deliveryChangeForm.reason.trim(),
    })
    order.value = res.data
    deliveryChangeVisible.value = false
    emit('changed', { order: res.data, refreshList: true })
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    deliveryChangeSaving.value = false
  }
}

const milestoneFormRules = computed(() => {
  const rules = {
    date: [{ required: true, message: t('order.fillRequired'), trigger: 'change' }],
  }
  if (milestoneForm.kind === 'other') {
    rules.title = [
      {
        required: true,
        trigger: 'blur',
        validator: (_rule, value, callback) => {
          if (!String(value || '').trim()) callback(new Error(t('order.fillRequired')))
          else callback()
        },
      },
    ]
  }
  return rules
})

function onMilestoneKindChange() {
  milestoneFormRef.value?.clearValidate('title')
}

const KIND_I18N = {
  confirm_sample: 'confirmSample',
  pre_production_sample: 'preProductionSample',
  bulk_sample: 'bulkSample',
  checkpoint: 'checkpoint',
  other: 'other',
}

const milestoneKindOptions = computed(() =>
  Object.entries(KIND_I18N).map(([value, key]) => ({
    value,
    label: t(`order.milestones.kinds.${key}`),
  })),
)

const needsReview = computed(() =>
  ['purchase', 'warehouse', 'production', 'shipping'].includes(activeStage.value),
)

function todayKey() {
  const d = new Date()
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function kindLabel(kind) {
  const key = KIND_I18N[kind]
  return key ? t(`order.milestones.kinds.${key}`) : kind
}

function isMilestoneOverdue(m) {
  if (!m || m.is_done || !m.date) return false
  return m.date < todayKey()
}

function resetMilestoneForm() {
  milestoneForm.kind = 'confirm_sample'
  milestoneForm.date = ''
  milestoneForm.title = ''
  milestoneForm.quantity = null
  milestoneFormRef.value?.clearValidate()
}

function openMilestoneCreate() {
  resetMilestoneForm()
  milestoneDialogVisible.value = true
}

async function loadMilestones() {
  if (!props.orderId) {
    milestones.value = []
    return
  }
  try {
    const res = await orderMilestoneListApi(props.orderId)
    milestones.value = res.data || []
  } catch (e) {
    milestones.value = []
    ElMessage.error(e?.message || t('common.loadFailed'))
  }
}

async function saveMilestone() {
  try {
    await milestoneFormRef.value?.validate()
  } catch {
    return
  }
  milestoneSaving.value = true
  try {
    const payload = {
      kind: milestoneForm.kind,
      date: milestoneForm.date,
      title: (milestoneForm.title || '').trim(),
    }
    if (milestoneForm.quantity != null) payload.quantity = milestoneForm.quantity
    await orderMilestoneCreateApi(props.orderId, payload)
    ElMessage.success(t('order.milestones.createSuccess'))
    milestoneDialogVisible.value = false
    await loadMilestones()
  } catch (e) {
    ElMessage.error(e?.message || t('order.createFailed'))
  } finally {
    milestoneSaving.value = false
  }
}

async function markMilestoneDone(m) {
  milestoneBusyId.value = m.id
  try {
    await orderMilestoneUpdateApi(props.orderId, m.id, { is_done: true })
    ElMessage.success(t('order.milestones.updateSuccess'))
    await loadMilestones()
  } catch (e) {
    ElMessage.error(e?.message || t('order.updateFailed'))
  } finally {
    milestoneBusyId.value = null
  }
}

async function deleteMilestone(m) {
  try {
    await ElMessageBox.confirm(t('order.milestones.deleteConfirm'), t('common.delete'))
  } catch {
    return
  }
  milestoneBusyId.value = m.id
  try {
    await orderMilestoneDeleteApi(props.orderId, m.id)
    ElMessage.success(t('order.milestones.deleteSuccess'))
    await loadMilestones()
  } catch (e) {
    ElMessage.error(e?.message || t('order.deleteFailed'))
  } finally {
    milestoneBusyId.value = null
  }
}

function stageIndex(s) {
  return stageKeys.indexOf(s)
}

function chipClass(s) {
  const cur = order.value?.current_stage
  return {
    current: cur === s,
    done: cur === 'done' || stageIndex(cur) > stageIndex(s),
    active: activeStage.value === s,
  }
}

function resolveLandingStage() {
  if (props.focusStage && props.initialStage && stageKeys.includes(props.initialStage)) {
    return props.initialStage
  }
  return 'order'
}

function onImageUpdated(html) {
  if (order.value) {
    order.value.image_html = html
    emit('changed', { order: { ...order.value, image_html: html } })
  }
}

async function changeCover() {
  if (!isSampleOrder.value) activeStage.value = 'order'
  await nextTick()
  imageSectionRef.value?.startEdit()
  imageSectionRef.value?.$el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function formatTime(value) {
  return formatDateTime(value, locale.value)
}

function printDetail() {
  document.body.classList.add('printing-order-detail')
  const cleanup = () => {
    document.body.classList.remove('printing-order-detail')
    window.removeEventListener('afterprint', cleanup)
  }
  window.addEventListener('afterprint', cleanup)
  window.print()
}

async function deleteOrder() {
  if (!order.value?.id || deleting.value) return
  try {
    await ElMessageBox.confirm(order.value.order_no, t('order.delete'))
  } catch {
    return
  }
  deleting.value = true
  try {
    await orderDeleteApi(order.value.id)
    ElMessage.success(t('order.deleteSuccess'))
    emit('deleted', order.value.id)
  } catch (e) {
    ElMessage.error(e?.message || t('order.deleteFailed'))
  } finally {
    deleting.value = false
  }
}

async function load() {
  if (!props.orderId) return
  loading.value = true
  try {
    const [res] = await Promise.all([
      orderDetailApi(props.orderId),
      loadMilestones(),
    ])
    order.value = res.data
    activeStage.value = resolveLandingStage()
    emit('loaded', order.value)
  } catch (e) {
    ElMessage.error(e?.message || t('common.loadFailed'))
  } finally {
    loading.value = false
  }
}

async function onWorkbenchChanged(payload) {
  if (!isSampleOrder.value) orderDocuments.refresh()
  try {
    const res = await orderDetailApi(props.orderId)
    order.value = res.data
    emit('changed', { order: order.value, refreshList: true, ...(payload || {}) })
  } catch {
    emit('changed', payload)
  }
}

async function advance() {
  const sample = isSampleOrder.value
  try {
    await ElMessageBox.confirm(
      sample ? t('order.sampleCompleteConfirm') : t('order.completeOrderConfirm'),
      sample ? t('order.sampleComplete') : t('order.completeOrder'),
    )
  } catch {
    return
  }
  advancing.value = true
  try {
    const res = await orderAdvanceApi(order.value.id)
    order.value = res.data
    if (!sample && order.value.current_stage === 'done') {
      activeStage.value = 'shipping'
    }
    ElMessage.success(sample ? t('order.sampleCompleteSuccess') : t('order.completeOrderSuccess'))
    emit('changed', { order: order.value, refreshList: true })
  } catch (e) {
    ElMessage.error(e?.message || (sample ? t('order.sampleCompleteFailed') : t('order.completeOrderFailed')))
  } finally {
    advancing.value = false
  }
}

async function completeProduction() {
  try {
    await ElMessageBox.confirm(t('order.completeProductionConfirm'), t('order.completeProduction'))
  } catch {
    return
  }
  completingProduction.value = true
  try {
    const res = await orderCompleteProductionApi(order.value.id)
    order.value = res.data
    activeStage.value = order.value.current_stage || 'shipping'
    ElMessage.success(t('order.completeProductionSuccess'))
    emit('changed', { order: order.value, refreshList: true })
  } catch (e) {
    ElMessage.error(e?.message || t('order.completeProductionFailed'))
  } finally {
    completingProduction.value = false
  }
}

async function rollback() {
  const sample = isSampleOrder.value
  try {
    await ElMessageBox.confirm(
      sample ? t('order.sampleRollbackConfirm') : t('order.rollbackConfirm'),
      sample ? t('order.sampleRollback') : t('order.rollback'),
    )
  } catch {
    return
  }
  rollingBack.value = true
  try {
    const res = await orderRollbackApi(order.value.id)
    order.value = res.data
    if (!sample) {
      if (order.value.current_stage === 'done') {
        activeStage.value = 'shipping'
      } else {
        activeStage.value = order.value.current_stage
      }
    }
    ElMessage.success(sample ? t('order.sampleRollbackSuccess') : t('order.rollbackSuccess'))
    emit('changed', { order: order.value, refreshList: true })
  } catch (e) {
    ElMessage.error(e?.message || (sample ? t('order.sampleRollbackFailed') : t('order.rollbackFailed')))
  } finally {
    rollingBack.value = false
  }
}

watch(
  () => [props.orderId, props.initialStage, props.focusStage],
  () => {
    load()
  },
  { immediate: true },
)

defineExpose({ reload: load })
</script>

<style scoped>
.detail-panel {
  height: 100%;
  min-width: 0;
}
.danger-text {
  color: #c81e1e;
}
.milestones-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.milestones-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}
.delivery-change-log {
  list-style: none;
  margin: 0 0 8px;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.delivery-change-item {
  font-size: 13px;
  line-height: 1.45;
}
.delivery-change-meta {
  margin-left: 8px;
  font-size: 12px;
}
.sample-board {
  margin: 0;
  padding: 12px 14px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 12px;
  background: #fff;
}
.sample-board-title {
  margin: 0 0 10px;
  font-size: 15px;
  font-weight: 600;
  color: var(--erp-ink, #1f2933);
}
.sample-board-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 16px;
  margin-bottom: 12px;
}
.sample-board-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.sample-board-label {
  font-size: 12px;
  color: var(--erp-muted, #6b7280);
}
.sample-board-item strong {
  font-size: 14px;
  font-weight: 600;
  color: var(--erp-ink, #1f2933);
}
.milestones-empty {
  margin: 0;
  font-size: 13px;
}
.milestones-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.milestone-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #fff;
  border: 1px solid var(--erp-border);
}
.milestone-row.overdue {
  border-color: #f6d5d5;
  background: #fff7f7;
  box-shadow: inset 3px 0 0 #dc2626;
}
.milestone-row.done {
  opacity: 0.85;
}
.milestone-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  min-width: 0;
  font-size: 13px;
}
.milestone-kind {
  font-weight: 600;
  color: var(--erp-accent);
}
.milestone-date {
  font-variant-numeric: tabular-nums;
}
.milestone-note {
  color: #374151;
}
.milestone-status {
  font-size: 12px;
}
.done-tag {
  color: #047857;
}
.overdue-tag {
  padding: 1px 8px;
  border-radius: 999px;
  background: #fdecec;
  color: #a31515;
  font-weight: 600;
}
.milestone-actions {
  display: flex;
  flex-shrink: 0;
  gap: 0;
}
.shortage-tag {
  margin-left: 4px;
  align-self: center;
}
.detail-panel {
  container-type: inline-size;
}
.detail-inner {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}
.detail-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px 16px;
}
.detail-heading h1 {
  margin: 0;
  font-size: 22px;
}
.detail-heading p {
  margin: 4px 0 0;
  color: var(--erp-muted);
  font-size: 13px;
}
.detail-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}
.detail-actions .el-button + .el-button {
  margin-left: 0;
}
.card-block {
  margin: 0;
  padding: 16px 18px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  background: var(--erp-panel);
  box-shadow: var(--erp-shadow-panel);
}
.stage-images {
  margin-top: 0;
}
.hero {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
}
.hero-media {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.hero-image {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 120px;
  height: 120px;
  overflow: hidden;
  border: 1px solid var(--erp-border);
  border-radius: 10px;
  background: #eef2f2;
  color: #8a9b9f;
  font-size: 30px;
}
.hero-image :deep(.el-image) {
  width: 100%;
  height: 100%;
}
.hero-change {
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--erp-accent);
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.hero-info {
  display: flex;
  flex: 1 1 220px;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.hero-title {
  margin: 0;
  font-size: 22px;
  overflow-wrap: anywhere;
}
.hero-sub {
  margin: 0;
  color: var(--erp-muted);
  font-size: 13px;
}
.hero-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.hero-metrics {
  display: grid;
  flex: 1 1 100%;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  align-content: start;
}
.metric {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--erp-border);
  border-radius: 8px;
}
.metric span {
  color: var(--erp-muted);
  font-size: 12px;
}
.metric strong {
  font-size: 15px;
}
.stage-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 6px;
  padding: 8px;
}
.stage-tab {
  display: flex;
  flex: 1 1 80px;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 10px 6px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--erp-muted);
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.stage-tab .el-icon {
  font-size: 17px;
}
.stage-tab.done {
  color: #07554e;
}
.stage-tab.current {
  color: var(--erp-accent);
}
.stage-tab:hover {
  background: var(--erp-accent-softer);
}
.stage-tab.active {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
}
.shortage-tag {
  align-self: center;
}
.stage-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--erp-accent-softer);
  color: #35575a;
  font-size: 13px;
}
@container (min-width: 900px) {
  .hero-metrics {
    flex: 0 0 380px;
  }
}
@media print {
  .milestones-block,
  .stage-images {
    display: block !important;
  }
}
</style>
