<template>
  <div class="page">
    <div class="page-head">
      <h1>{{ t('announcement.title') }}</h1>
    </div>
    <div class="panel" v-loading="loading">
      <p v-if="!loading && !items.length" class="muted">{{ t('announcement.empty') }}</p>
      <button v-for="item in items" :key="item.id" type="button" class="row" @click="open(item)">
        <span class="dot" :class="{ on: item.unread }" />
        <span class="title" :class="{ unread: item.unread }">{{ item.title }}</span>
        <span v-if="item.state === 'expired'" class="muted tag">{{ t('announcement.state.expired') }}</span>
        <span class="muted date">{{ item.starts_on }}</span>
      </button>
    </div>
    <el-dialog :model-value="Boolean(current)" :title="t('announcement.title')" width="min(720px, calc(100vw - 16px))" destroy-on-close @close="current = null">
      <AnnouncementContent v-if="current" :item="current" />
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { announcementListApi, announcementReadApi } from '@/api/announcements'
import AnnouncementContent from '@/components/AnnouncementContent.vue'
import { useAnnouncementUnread } from '@/composables/useAnnouncementUnread'

const { t } = useI18n()
const { refresh } = useAnnouncementUnread()
const items = ref([])
const current = ref(null)
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    items.value = (await announcementListApi()).data.items
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    loading.value = false
  }
})

async function open(item) {
  current.value = item
  if (!item.unread) return
  try {
    await announcementReadApi(item.id)
    item.unread = false
    await refresh()
  } catch {
    // 记已读失败不影响阅读
  }
}
</script>

<style scoped>
.row { display: flex; align-items: center; gap: 10px; width: 100%; padding: 12px 4px; border: 0; border-bottom: 1px solid var(--erp-border); background: none; font: inherit; text-align: left; cursor: pointer; }
.dot { flex: none; width: 8px; height: 8px; border-radius: 50%; }
.dot.on { background: #d93a4a; }
.title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.title.unread { font-weight: 700; }
.tag, .date { flex: none; font-size: 12px; }
</style>
