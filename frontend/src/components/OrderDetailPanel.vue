<template>
  <div class="detail-panel" v-loading="loading">
    <div v-if="order" class="detail-inner">
      <div class="meta">
        <div>
          <div class="title-row">
            <h2 class="page-title" style="margin-bottom: 4px">{{ order.order_no }}</h2>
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
              · {{ t('order.deliveryDate') }} {{ order.delivery_date }}
            </p>
          </div>
        </div>
        <div class="meta-actions">
          <div class="meta-action-buttons">
            <el-button v-if="order && !loading" @click="printDetail">
              {{ t('order.print') }}
            </el-button>
            <el-button
              v-if="auth.canRollback(order.current_stage)"
              :loading="rollingBack"
              @click="rollback"
            >
              {{ t('order.rollback') }}
            </el-button>
            <el-button v-if="showClose" @click="emit('close')">
              {{ t('order.closeDetail') }}
            </el-button>
            <el-button
              v-if="order.current_stage !== 'done' && auth.canUploadOrAdvance(order.current_stage)"
              type="primary"
              @click="advance"
              :loading="advancing"
            >
              {{ t('order.advance') }}
            </el-button>
          </div>
          <p v-if="order.created_at" class="meta-creator muted">
            {{ order.created_by_name || '—' }} · {{ formatTime(order.created_at) }}
          </p>
        </div>
      </div>

      <div class="stage-bar">
        <button
          v-for="s in stageKeys"
          :key="s"
          class="stage-chip"
          :class="chipClass(s)"
          @click="activeStage = s"
          type="button"
        >
          <span class="mark">{{ stageMark(s) }}</span>
          {{ t(`order.stages.${s}`) }}
        </button>
        <span class="stage-chip" :class="{ done: order.current_stage === 'done' }">
          <span class="mark">{{ order.current_stage === 'done' ? '✓' : '○' }}</span>
          {{ t('order.stages.done') }}
        </span>
      </div>

      <StageWorkbench
        v-if="activeStage !== 'done'"
        :key="`${order.id}-${activeStage}`"
        :order-id="order.id"
        :stage="activeStage"
        :image-html="order.image_html || ''"
        :can-review="auth.isAdmin && needsReview"
        :can-view-files="auth.canViewStageFiles(activeStage)"
        :can-edit-image="!auth.isCustomer"
        @changed="emit('changed')"
        @image-updated="onImageUpdated"
      />
      <p v-else class="muted">{{ t('order.doneHint') }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { orderAdvanceApi, orderDetailApi, orderRollbackApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const StageWorkbench = defineAsyncComponent(() => import('@/components/StageWorkbench.vue'))

const props = defineProps({
  orderId: { type: [Number, String], required: true },
  initialStage: { type: String, default: '' },
  focusStage: { type: Boolean, default: false },
  showClose: { type: Boolean, default: true },
})

const emit = defineEmits(['close', 'changed', 'loaded'])

const { t, locale } = useI18n()
const auth = useAuthStore()
const order = ref(null)
const loading = ref(false)
const advancing = ref(false)
const rollingBack = ref(false)
const stageKeys = ['order', 'purchase', 'warehouse', 'production', 'shipping']
const activeStage = ref('order')

const needsReview = computed(() =>
  ['purchase', 'warehouse', 'production', 'shipping'].includes(activeStage.value),
)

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

function formatTime(value) {
  if (!value) return ''
  return new Date(value).toLocaleString(locale.value === 'ko-KR' ? 'ko-KR' : 'zh-CN')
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

async function load() {
  if (!props.orderId) return
  loading.value = true
  try {
    const res = await orderDetailApi(props.orderId)
    order.value = res.data
    activeStage.value = resolveLandingStage()
    emit('loaded', order.value)
  } catch (e) {
    ElMessage.error(e?.message || '加载失败')
  } finally {
    loading.value = false
  }
}

async function advance() {
  try {
    await ElMessageBox.confirm(t('order.advanceConfirm'), t('order.advance'))
  } catch {
    return
  }
  advancing.value = true
  try {
    const res = await orderAdvanceApi(order.value.id)
    order.value = res.data
    if (order.value.current_stage !== 'done') {
      activeStage.value = order.value.current_stage
    }
    ElMessage.success(t('order.advanceSuccess'))
    emit('changed', { order: order.value, refreshList: true })
  } catch (e) {
    ElMessage.error(e?.message || '推进失败')
  } finally {
    advancing.value = false
  }
}

async function rollback() {
  try {
    await ElMessageBox.confirm(t('order.rollbackConfirm'), t('order.rollback'))
  } catch {
    return
  }
  rollingBack.value = true
  try {
    const res = await orderRollbackApi(order.value.id)
    order.value = res.data
    if (order.value.current_stage === 'done') {
      activeStage.value = 'shipping'
    } else {
      activeStage.value = order.value.current_stage
    }
    ElMessage.success(t('order.rollbackSuccess'))
    emit('changed', { order: order.value, refreshList: true })
  } catch (e) {
    ElMessage.error(e?.message || '回档失败')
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
.detail-inner {
  background: #fff;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  padding: 16px;
}
.title-row {
  display: flex;
  align-items: flex-start;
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
.stage-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 20px;
}
.stage-chip {
  border: 1px solid var(--erp-border);
  background: #fff;
  border-radius: 999px;
  padding: 8px 14px;
  cursor: pointer;
  color: var(--erp-muted);
}
.stage-chip.active {
  border-color: var(--erp-accent);
  color: var(--erp-accent);
}
.stage-chip.current {
  background: var(--erp-accent-soft);
}
.stage-chip.done {
  color: #047857;
}
.mark {
  margin-right: 4px;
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
  .stage-chip {
    padding: 6px 10px;
    font-size: 13px;
  }
}
</style>
