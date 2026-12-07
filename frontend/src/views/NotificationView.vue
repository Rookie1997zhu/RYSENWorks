<template>
  <div class="page">
    <div class="header-row">
      <h2 class="page-title">{{ t('notification.title') }}</h2>
      <el-button @click="markAll">{{ t('notification.markAllRead') }}</el-button>
    </div>
    <div class="panel" v-loading="loading">
      <EmptyState v-if="!loading && items.length === 0" :text="t('notification.empty')" />
      <div
        v-for="n in items"
        :key="n.id"
        class="notif-item"
        :class="{ unread: !n.is_read }"
        @click="open(n)"
      >
        <div class="line">
          <strong>{{ n.order_no }}</strong>
          <span>· {{ stageLabel(n.stage) }}</span>
          <span>· {{ n.actor_name }}</span>
          <span>· {{ eventLabel(n.event_type) }}</span>
        </div>
        <div class="summary">{{ n.summary }}</div>
        <div class="muted time">{{ formatTime(n.created_at) }}</div>
      </div>
      <div v-if="pagination.count > 0" class="pager">
        <el-pagination
          v-model:current-page="page"
          background
          layout="total, prev, pager, next"
          :page-size="PAGE_SIZE"
          :total="pagination.count"
          @current-change="onPageChange"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { notificationListApi, notificationReadAllApi, notificationReadApi } from '@/api'
import { formatDateTime } from '@/utils/formatDateTime'
import EmptyState from '@/components/EmptyState.vue'

const PAGE_SIZE = 20

const { t, locale } = useI18n()
const router = useRouter()
const items = ref([])
const page = ref(1)
const loading = ref(false)
const pagination = reactive({
  count: 0,
})

function formatTime(v) {
  return formatDateTime(v, locale.value)
}

function stageLabel(s) {
  return t(`order.stages.${s}`)
}

function eventLabel(type) {
  if (type === 'comment') return t('notification.comment')
  if (type === 'advance') return t('notification.advance')
  if (type === 'rollback') return t('notification.rollback')
  if (type === 'mention') return t('notification.mention')
  if (type === 'reply') return t('notification.reply')
  if (type === 'delivery_due') return t('notification.deliveryDue')
  if (type === 'milestone_due') return t('notification.milestoneDue')
  return t('notification.upload')
}

async function load({ page: targetPage } = {}) {
  const nextPage = Number(targetPage) > 0 ? Number(targetPage) : page.value || 1
  loading.value = true
  try {
    const res = await notificationListApi({
      page: nextPage,
      page_size: PAGE_SIZE,
    })
    const payload = res.data || {}
    items.value = Array.isArray(payload.items) ? payload.items : (Array.isArray(payload) ? payload : [])
    page.value = nextPage
    pagination.count = Number(payload.pagination?.count ?? items.value.length)
  } catch (e) {
    ElMessage.error(e?.message || t('common.loadFailed'))
  } finally {
    loading.value = false
  }
}

function onPageChange(next) {
  load({ page: Number(next) || 1 })
}

async function markAll() {
  try {
    await notificationReadAllApi()
    page.value = 1
    await load({ page: 1 })
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

async function open(n) {
  await notificationReadApi(n.id)
  router.push({
    name: 'orders',
    query: {
      order: String(n.order),
      stage: n.stage || 'order',
      focusStage: '1',
    },
  })
}

onMounted(() => load({ page: 1 }))
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.notif-item {
  padding: 12px 0;
  border-bottom: 1px solid var(--erp-border);
  cursor: pointer;
}
.notif-item.unread {
  background: var(--erp-accent-softer, #f3f5fd);
  margin: 0 -12px;
  padding-left: 12px;
  padding-right: 12px;
  border-radius: 8px;
}
.line {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.summary {
  margin-top: 4px;
}
.time {
  margin-top: 4px;
  font-size: 12px;
}
.pager {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
}
</style>
