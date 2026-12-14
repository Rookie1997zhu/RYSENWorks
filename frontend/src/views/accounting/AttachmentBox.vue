<template>
  <div class="attach">
    <span v-if="!ownerId" class="muted">{{ hint || t('accounting.attach.saveFirst') }}</span>
    <template v-else>
      <div v-for="file in files" :key="file.id" class="attach-row">
        <button type="button" class="attach-name" :title="file.original_name" @click="download(file)">
          {{ file.original_name }}
        </button>
        <button type="button" class="attach-del" :aria-label="t('common.delete')" @click="remove(file)">×</button>
      </div>
      <el-upload :show-file-list="false" :http-request="upload" accept=".jpg,.jpeg,.png,.gif,.webp,.pdf,.xlsx,.xls,.csv,.doc,.docx">
        <el-button size="small" :loading="busy" :title="t('accounting.attach.hint')">{{ t('accounting.attach.upload') }}</el-button>
      </el-upload>
    </template>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { attachmentDeleteApi, attachmentDownloadApi, attachmentUploadApi, attachmentsApi } from '@/api/accounting'
import { downloadFile } from '@/utils/fileDownload'
import { errorText } from './money'

const props = defineProps({
  ownerType: { type: String, required: true },
  ownerId: { type: Number, default: null },
  hint: { type: String, default: '' },
})
const { t } = useI18n()
const files = ref([])
const busy = ref(false)

async function load() {
  files.value = []
  if (!props.ownerId) return
  try {
    files.value = (await attachmentsApi(props.ownerType, props.ownerId)).data.items
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
}
watch(() => [props.ownerType, props.ownerId], load, { immediate: true })

async function upload({ file }) {
  busy.value = true
  try {
    await attachmentUploadApi(props.ownerType, props.ownerId, file)
    await load()
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    busy.value = false
  }
}

async function download(file) {
  try {
    const blob = await attachmentDownloadApi(file.id)
    const url = URL.createObjectURL(blob)
    await downloadFile(url, file.original_name)
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (e) {
    ElMessage.error(errorText(e, t('common.downloadFailed')))
  }
}

async function remove(file) {
  try {
    await ElMessageBox.confirm(t('accounting.deleteConfirm'), file.original_name, { type: 'warning' })
  } catch {
    return
  }
  try {
    await attachmentDeleteApi(file.id)
    await load()
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
}
</script>

<style scoped>
.attach { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; }
.attach-row { display: inline-flex; align-items: center; max-width: 100%; border: 1px solid var(--erp-border); border-radius: 6px; }
.attach-name { max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; border: 0; background: none; padding: 3px 8px; color: var(--erp-accent); cursor: pointer; }
.attach-del { border: 0; background: none; padding: 3px 7px; color: var(--erp-muted); cursor: pointer; }
</style>
