<template>
  <el-dialog v-model="visible" :title="t('announcement.title')" width="min(640px, calc(100vw - 16px))" @closed="onClosed">
    <div v-if="current" class="popup-body">
      <AnnouncementContent :item="current" />
    </div>
    <template #footer>
      <div class="popup-foot">
        <div v-if="items.length > 1" class="pager">
          <el-button size="small" :disabled="index === 0" @click="index -= 1">‹</el-button>
          <span>{{ index + 1 }} / {{ items.length }}</span>
          <el-button size="small" :disabled="index === items.length - 1" @click="index += 1">›</el-button>
        </div>
        <el-checkbox v-model="hide">{{ t('announcement.hideWeek') }}</el-checkbox>
        <el-button type="primary" @click="visible = false">{{ t('announcement.close') }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { announcementHideApi, announcementPopupApi, announcementReadApi } from '@/api/announcements'
import { useAnnouncementUnread } from '@/composables/useAnnouncementUnread'
import { markPopupShown, popupAlreadyShown } from '@/utils/announcementSession'
import AnnouncementContent from './AnnouncementContent.vue'

const props = defineProps({ userId: { type: Number, required: true } })
const { t } = useI18n()
const { refresh } = useAnnouncementUnread()
const items = ref([])
const index = ref(0)
const visible = ref(false)
const hide = ref(false)
const current = computed(() => items.value[index.value] || null)

// 翻到哪条，哪条算已读
watch([current, visible], async () => {
  if (!visible.value || !current.value) return
  try {
    await announcementReadApi(current.value.id)
    await refresh()
  } catch {
    // 记已读失败不打断阅读，下次打开再记
  }
})

onMounted(async () => {
  if (popupAlreadyShown(props.userId)) return
  try {
    items.value = (await announcementPopupApi()).data.items
  } catch {
    return
  }
  markPopupShown(props.userId)
  visible.value = items.value.length > 0
})

async function onClosed() {
  if (!hide.value) return
  try {
    await announcementHideApi(items.value.map((item) => item.id))
  } catch {
    // 没记上的话下次登录还会弹
  }
}
</script>

<style scoped>
.popup-body { max-height: 60vh; overflow-y: auto; }
.popup-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 14px; }
.pager { display: inline-flex; align-items: center; gap: 8px; margin-right: auto; }
</style>
