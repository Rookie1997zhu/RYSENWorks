<template>
  <article class="notice">
    <div class="notice-head">
      <h2>{{ shown.title }}</h2>
      <p class="muted">{{ item.starts_on }}<template v-if="item.ends_on"> ~ {{ item.ends_on }}</template></p>
    </div>
    <el-button class="translate" size="small" :loading="busy" @click="toggle">
      {{ translated ? t('announcement.showOriginal') : t('announcement.translate') }}
    </el-button>
    <div class="notice-body" v-html="shown.body_html" />
    <a v-if="item.link_url" class="notice-link" :href="item.link_url" target="_blank" rel="noopener noreferrer">
      {{ t('announcement.openLink') }}
    </a>
    <ul v-if="item.attachments?.length" class="notice-files">
      <li v-for="file in item.attachments" :key="file.id">
        <button type="button" @click="download(file)">{{ file.original_name }}</button>
      </li>
    </ul>
  </article>
</template>

<script setup>
// 公告正文：弹窗和列表详情共用。翻译只改显示，不写回公告。
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { announcementDownloadApi, announcementTranslateApi } from '@/api/announcements'
import { downloadFile } from '@/utils/fileDownload'

const props = defineProps({ item: { type: Object, required: true } })
const { t, locale } = useI18n()
const cache = ref({})
const showing = ref({})
const busy = ref(false)

// 按“公告 + 界面语言”记译文，换语言或翻页不会串
const key = computed(() => `${props.item.id}:${locale.value}`)
const translated = computed(() => Boolean(showing.value[key.value]))
const shown = computed(() => (translated.value ? cache.value[key.value] : props.item))

async function toggle() {
  const current = key.value
  if (showing.value[current]) {
    showing.value = { ...showing.value, [current]: false }
    return
  }
  if (!cache.value[current]) {
    busy.value = true
    try {
      const res = await announcementTranslateApi(props.item.id, locale.value)
      cache.value = { ...cache.value, [current]: res.data }
    } catch (e) {
      ElMessage.error(e?.message || t('announcement.translateFailed'))
      return
    } finally {
      busy.value = false
    }
  }
  showing.value = { ...showing.value, [current]: true }
}

async function download(file) {
  try {
    const blob = await announcementDownloadApi(file.id)
    const url = URL.createObjectURL(blob)
    await downloadFile(url, file.original_name)
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (e) {
    ElMessage.error(e?.message || t('common.downloadFailed'))
  }
}
</script>

<style scoped>
.notice h2 { margin: 0; font-size: 18px; overflow-wrap: anywhere; }
.notice-head p { margin: 4px 0 10px; font-size: 12px; }
.notice-body { margin-top: 12px; line-height: 1.7; overflow-wrap: anywhere; }
.notice-body :deep(img) { max-width: 100%; height: auto; }
.notice-body :deep(p) { margin: 0 0 8px; }
.notice-body :deep(li[data-list='bullet']) { list-style-type: disc; }
.notice-body :deep(li[data-list='ordered']) { list-style-type: decimal; }
.notice-link { display: block; margin-top: 14px; padding: 10px; border-radius: 8px; background: var(--erp-accent); color: #fff; text-align: center; }
.notice-files { margin: 14px 0 0; padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 8px; }
.notice-files button { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; border: 1px solid var(--erp-border); border-radius: 6px; background: none; padding: 4px 10px; color: var(--erp-accent); cursor: pointer; }
</style>
