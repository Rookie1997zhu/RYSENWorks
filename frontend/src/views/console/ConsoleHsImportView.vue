<template>
  <div class="page console-page">
    <section class="panel">
      <p class="muted">{{ t('console.hsImport.hint') }}</p>
      <div class="row">
        <input ref="fileInput" type="file" accept=".xlsx" @change="onFile" />
        <el-button type="primary" :loading="uploading" :disabled="!file" @click="preview">
          {{ t('console.hsImport.preview') }}
        </el-button>
        <el-button type="danger" :loading="confirming" :disabled="!previewData" @click="confirm">
          {{ t('console.hsImport.confirm') }}
        </el-button>
      </div>
      <template v-if="previewData">
        <p>{{ t('console.hsImport.counts', previewData.counts) }}</p>
        <p v-if="previewData.tariff_note" class="muted">{{ t('console.hsImport.note', { note: previewData.tariff_note }) }}</p>
        <p>{{ previewData.filename }}</p>
      </template>
    </section>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { hsImportConfirmApi, hsImportUploadApi } from '@/api'

const { t } = useI18n()
const file = ref(null)
const uploading = ref(false)
const confirming = ref(false)
const previewData = ref(null)

function onFile(event) {
  file.value = event.target.files?.[0] || null
  previewData.value = null
}

async function preview() {
  if (!file.value) return
  uploading.value = true
  try {
    const res = await hsImportUploadApi(file.value)
    previewData.value = res.data
  } catch (error) {
    ElMessage.error(error?.message || t('common.error'))
  } finally {
    uploading.value = false
  }
}

async function confirm() {
  if (!previewData.value?.id) return
  confirming.value = true
  try {
    const res = await hsImportConfirmApi(previewData.value.id)
    ElMessage.success(t('console.hsImport.started', { status: res.data.vector_rebuild }))
    previewData.value = null
    file.value = null
  } catch (error) {
    ElMessage.error(error?.message || t('common.error'))
  } finally {
    confirming.value = false
  }
}
</script>

<style scoped>
.row {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  margin: 12px 0;
}
</style>
