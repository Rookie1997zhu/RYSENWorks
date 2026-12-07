<template>
  <div class="detail-panel" v-loading="loading">
    <div v-if="order" class="detail-inner">
      <div class="meta">
        <div>
          <div class="title-row">
            <h2 class="page-title" style="margin-bottom: 4px">{{ order.order_no }}</h2>
            <span v-if="overdueLabel" class="overdue-pill">{{ overdueLabel }}</span>
          </div>
          <div class="meta-lines muted">
            <p class="meta-line">
              {{ order.name || order.order_no }}
              <template v-if="order.customer_detail?.name">
                · {{ order.customer_detail.name }}
              </template>
            </p>
            <p class="meta-line">
              {{ t('order.startDate') }} {{ order.start_date }}
              · {{ isSampleOrder ? t('order.sampleArrivalDate') : t('order.deliveryDate') }}
              {{ order.delivery_date }}
            </p>
          </div>
        </div>
        <div class="meta-actions">
          <div class="meta-action-buttons">
            <el-dropdown
              v-if="order && !loading"
              trigger="click"
              :disabled="deleting || rollingBack"
              @command="onMoreCommand"
            >
              <el-button :loading="deleting || rollingBack">{{ t('common.more') }}</el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-if="auth.canManageOrders" command="duplicate">
                    {{ t('order.duplicate') }}
                  </el-dropdown-item>
                  <el-dropdown-item command="print">{{ t('order.print') }}</el-dropdown-item>
                  <el-dropdown-item v-if="canRollbackOrder" command="rollback">
                    {{ isSampleOrder ? t('order.sampleRollback') : t('order.rollback') }}
                  </el-dropdown-item>
                  <el-dropdown-item v-if="auth.canDeleteOrders" divided command="delete">
                    <span class="danger-text">{{ t('order.delete') }}</span>
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-button v-if="showClose" @click="emit('close')">
              {{ t('order.closeDetail') }}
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
              v-if="isSampleOrder ? canManageSampleLifecycle && order.current_stage === 'order' : (order.current_stage === 'shipping' && auth.canUploadOrAdvance('shipping'))"
              type="primary"
              @click="advance"
              :loading="advancing"
            >
              {{ isSampleOrder ? t('order.sampleComplete') : t('order.completeOrder') }}
            </el-button>
          </div>
          <p v-if="order.created_at" class="meta-creator muted">
            {{ order.created_by_name || '—' }} · {{ formatTime(order.created_at) }}
          </p>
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

      <div v-if="!isSampleOrder" class="milestones-block">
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
        <div class="milestones-delivery-row">
          <p class="milestones-delivery muted">
            {{ t('order.milestones.deliveryLabel') }}
            · {{ order.delivery_date || '—' }}
          </p>
          <el-button
            v-if="auth.canEditOrders"
            class="delivery-change-action"
            size="small"
            text
            type="primary"
            @click="openDeliveryChange"
          >
            {{ t('order.deliveryChange.change') }}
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

      <section class="image-section">
        <div class="section-head">
          <h3>{{ t('order.images') }}</h3>
          <el-button v-if="auth.canEditOrderMeta && !imageEditing" size="small" @click="startImageEdit">
            {{ t('order.editContent') }}
          </el-button>
          <template v-else-if="auth.canEditOrderMeta && imageEditing">
            <el-button size="small" @click="cancelImageEdit">{{ t('common.cancel') }}</el-button>
            <el-button size="small" type="primary" :loading="imageSaving" @click="saveImageContent">
              {{ t('order.saveContent') }}
            </el-button>
          </template>
        </div>
        <div v-if="!imageEditing">
          <div v-if="order.image_html" class="rich-readonly" v-html="order.image_html" />
          <p v-else class="image-empty">{{ t('order.noImages') }}</p>
        </div>
        <RichTextEditor
          v-else
          ref="imageEditorRef"
          v-model="imageDraft"
          :placeholder="t('order.imageEditorPlaceholder')"
          :upload-image="uploadRichImage"
          :upload-file="uploadRichFile"
          :image-label="t('order.attachImage')"
          :file-label="t('order.attachFile')"
          :drop-hint="t('order.composerDropHint')"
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

      <template v-if="!isSampleOrder">
        <div class="stage-bar">
          <template v-for="(s, idx) in stageKeys" :key="s">
            <span v-if="idx > 0" class="stage-line" :class="{ reached: chipClass(s).done || chipClass(s).current }" />
            <button class="stage-chip" :class="chipClass(s)" type="button" @click="activeStage = s">
              <span class="mark">{{ chipClass(s).done ? '✓' : '' }}</span>
              {{ t(`order.stages.${s}`) }}
            </button>
          </template>
          <span class="stage-line" :class="{ reached: order.current_stage === 'done' }" />
          <span class="stage-chip is-static" :class="{ done: order.current_stage === 'done' }">
            <span class="mark">{{ order.current_stage === 'done' ? '✓' : '' }}</span>
            {{ t('order.stages.done') }}
          </span>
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

        <OrderArrivalBlock v-if="!auth.isCustomer" :order-no="order.order_no" />

        <StageWorkbench
          v-if="activeStage !== 'done'"
          :key="order.id"
          :order-id="order.id"
          :stage="activeStage"
          :can-review="auth.canReviewAttachment && needsReview"
          :can-view-files="auth.canViewStageFiles(activeStage)"
          @changed="onWorkbenchChanged"
        />
        <p v-else class="muted">{{ t('order.doneHint') }}</p>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, provide, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  orderAdvanceApi,
  orderCompleteProductionApi,
  orderDeleteApi,
  orderDetailApi,
  orderImageContentApi,
  orderMilestoneCreateApi,
  orderMilestoneDeleteApi,
  orderMilestoneListApi,
  orderMilestoneUpdateApi,
  orderRichFileApi,
  orderRichMediaApi,
  orderRollbackApi,
  orderUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/formatDateTime'
import { formatAttentionOffset } from '@/utils/attention'
import EmptyState from '@/components/EmptyState.vue'
import OrderArrivalBlock from '@/components/OrderArrivalBlock.vue'
import StageFileTree from '@/components/StageFileTree.vue'

const StageWorkbench = defineAsyncComponent(() => import('@/components/StageWorkbench.vue'))
const RichTextEditor = defineAsyncComponent(() => import('@/components/RichTextEditor.vue'))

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

function onMoreCommand(command) {
  if (command === 'duplicate') emit('request-duplicate', order.value)
  else if (command === 'print') printDetail()
  else if (command === 'rollback') rollback()
  else if (command === 'delete') deleteOrder()
}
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

function stageMark(s) {
  const cur = order.value?.current_stage
  if (cur === 'done' || stageIndex(cur) > stageIndex(s)) return '✓'
  if (cur === s) return '●'
  return '○'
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

const imageEditing = ref(false)
const imageDraft = ref('')
const imageSaving = ref(false)
const imageEditorRef = ref(null)

function startImageEdit() {
  imageDraft.value = order.value?.image_html || ''
  imageEditing.value = true
}

function cancelImageEdit() {
  imageEditing.value = false
  imageDraft.value = ''
}

async function uploadRichImage(file) {
  return orderRichMediaApi(props.orderId, file)
}

async function uploadRichFile(file) {
  return orderRichFileApi(props.orderId, file)
}

async function saveImageContent() {
  if (!props.orderId) return
  imageSaving.value = true
  try {
    const html = imageEditorRef.value?.getHtml?.() ?? imageDraft.value
    const res = await orderImageContentApi(props.orderId, html)
    onImageUpdated(res.data?.image_html ?? html)
    imageEditing.value = false
    ElMessage.success(t('order.saveContent'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    imageSaving.value = false
  }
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
    imageEditing.value = false
    imageDraft.value = ''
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
.detail-inner {
  background: #fff;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  padding: 16px;
}
.title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.title-row .page-title {
  font-size: 24px;
}
.overdue-pill {
  padding: 2px 10px;
  border-radius: 999px;
  background: #fdecec;
  color: #a31515;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
.danger-text {
  color: #c81e1e;
}
.meta {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  margin-bottom: 16px;
}
.meta-lines {
  margin: 0;
}
.meta-line {
  margin: 0;
  line-height: 1.5;
}
.meta-line + .meta-line {
  margin-top: 2px;
}
.meta-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
  flex-shrink: 0;
}
.meta-action-buttons {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.meta-creator {
  margin: 0;
  font-size: 12px;
  line-height: 1.4;
  text-align: right;
}
.milestones-block {
  margin-bottom: 16px;
  padding: 14px 16px;
  border-radius: 10px;
  background: #f6f7fa;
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
.milestones-delivery-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.milestones-delivery {
  margin: 0;
  font-size: 13px;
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
  margin: 0 0 16px;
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
.stage-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 4px;
  margin-bottom: 20px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f6f7fa;
}
.stage-line {
  flex: 1 1 16px;
  max-width: 56px;
  height: 2px;
  border-radius: 1px;
  background: #d9dde6;
}
.stage-line.reached {
  background: var(--erp-accent);
}
.image-empty {
  margin: 0;
  padding: 22px 12px;
  border: 1px dashed #c9cfda;
  border-radius: 10px;
  text-align: center;
  font-size: 13px;
  color: var(--erp-muted);
}
.image-section {
  margin-bottom: 20px;
}
.section-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.section-head h3 {
  margin: 0;
  font-size: 16px;
}
.rich-readonly {
  line-height: 1.6;
  color: var(--erp-ink);
  word-break: break-word;
}
.rich-readonly :deep(img) {
  max-width: 100%;
  height: auto;
  border-radius: 8px;
  margin: 8px 0;
  display: inline-block;
  vertical-align: middle;
}
.rich-readonly :deep(a) {
  color: var(--erp-accent);
}
.shortage-tag {
  margin-left: 4px;
  align-self: center;
}
.stage-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: 0;
  background: transparent;
  border-radius: 999px;
  padding: 5px 12px 5px 6px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
  color: var(--erp-muted);
  font-weight: 500;
  line-height: 1.2;
  white-space: nowrap;
  transition: background-color 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
}
.stage-chip.is-static {
  cursor: default;
}
.stage-chip:hover:not(.active):not(.is-static) {
  background: #eceef3;
}
.mark {
  width: 20px;
  height: 20px;
  box-sizing: border-box;
  border-radius: 50%;
  border: 2px solid #c9cfda;
  display: grid;
  place-items: center;
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
  color: #fff;
}
/* 已完成阶段：实心主色圆 + 对勾 */
.stage-chip.done {
  color: var(--erp-ink);
  font-weight: 600;
}
.stage-chip.done .mark {
  border-color: var(--erp-accent);
  background: var(--erp-accent);
}
/* 业务当前阶段：主色圆环 + 圆点 */
.stage-chip.current {
  color: var(--erp-accent);
  font-weight: 700;
}
.stage-chip.current .mark {
  border-color: var(--erp-accent);
  background: radial-gradient(circle, var(--erp-accent) 0 4px, transparent 5px);
}
/* 正在查看的阶段：白底胶囊，切换时一眼能看出 */
.stage-chip.active {
  background: #fff;
  color: var(--erp-accent);
  font-weight: 700;
  box-shadow: 0 0 0 1px var(--erp-accent), 0 2px 6px rgba(52, 81, 209, 0.16);
}

@media (max-width: 768px) {
  .detail-inner {
    padding: 12px;
  }
  .meta {
    flex-direction: column;
    gap: 12px;
  }
  .meta-actions {
    width: 100%;
    align-items: stretch;
  }
  .meta-action-buttons {
    width: 100%;
  }
  .meta-action-buttons .el-button {
    flex: 1;
  }
  .meta-creator {
    text-align: left;
  }
  .stage-line {
    max-width: 20px;
  }
}
</style>
