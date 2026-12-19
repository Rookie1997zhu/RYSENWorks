<template>
  <el-dialog
    :model-value="dialog.visible"
    :title="dialog.kind ? t('orderDocs.previewTitle', { name: t(`orderDocs.kind.${dialog.kind}`) }) : ''"
    class="responsive-dialog preview-dialog"
    width="80%"
    destroy-on-close
    append-to-body
    @update:model-value="docs.closePreview()"
  >
    <div v-if="dialog.failed" class="preview-failed">
      <p>{{ t('orderDocs.previewFailed') }}</p>
      <el-button
        type="primary"
        :loading="Boolean(docs.exportingKind)"
        @click="docs.exportFile(dialog.kind, dialog.id)"
      >
        {{ t('orderDocs.exportExcel') }}
      </el-button>
    </div>
    <PdfViewer v-else-if="dialog.url" :url="dialog.url" @error="dialog.failed = true" />
    <div v-else v-loading="true" class="preview-wait" :element-loading-text="t('orderDocs.previewing')" />
  </el-dialog>
</template>

<script setup>
import { computed, defineAsyncComponent } from 'vue'
import { useI18n } from 'vue-i18n'

const PdfViewer = defineAsyncComponent(() => import('@/components/PdfViewer.vue'))

const props = defineProps({
  docs: { type: Object, required: true },
})

const { t } = useI18n()
const dialog = computed(() => props.docs.previewDialog)
</script>

<style scoped>
.preview-wait {
  min-height: 240px;
}
.preview-failed {
  padding: 48px 16px;
  text-align: center;
}
</style>
