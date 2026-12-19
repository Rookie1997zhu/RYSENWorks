<template>
  <section class="image-section">
    <div class="section-head">
      <h3>{{ t('order.images') }}</h3>
      <el-button v-if="auth.canEditOrderMeta && !editing" size="small" @click="startEdit">
        {{ t('order.editContent') }}
      </el-button>
      <template v-else-if="auth.canEditOrderMeta && editing">
        <el-button size="small" @click="cancelEdit">{{ t('common.cancel') }}</el-button>
        <el-button size="small" type="primary" :loading="saving" @click="save">
          {{ t('order.saveContent') }}
        </el-button>
      </template>
    </div>
    <div v-if="!editing">
      <div v-if="order.image_html" class="rich-readonly" v-html="order.image_html" />
      <p v-else class="image-empty">{{ t('order.noImages') }}</p>
    </div>
    <RichTextEditor
      v-else
      ref="editorRef"
      v-model="draft"
      :placeholder="t('order.imageEditorPlaceholder')"
      :upload-image="uploadImage"
      :upload-file="uploadFile"
      :image-label="t('order.attachImage')"
      :file-label="t('order.attachFile')"
      :drop-hint="t('order.composerDropHint')"
    />
  </section>
</template>

<script setup>
import { defineAsyncComponent, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { orderImageContentApi, orderRichFileApi, orderRichMediaApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const RichTextEditor = defineAsyncComponent(() => import('@/components/RichTextEditor.vue'))

const props = defineProps({
  order: { type: Object, required: true },
})
const emit = defineEmits(['updated'])

const { t } = useI18n()
const auth = useAuthStore()
const editing = ref(false)
const draft = ref('')
const saving = ref(false)
const editorRef = ref(null)

function startEdit() {
  if (editing.value) return
  draft.value = props.order.image_html || ''
  editing.value = true
}

function cancelEdit() {
  editing.value = false
  draft.value = ''
}

function uploadImage(file) {
  return orderRichMediaApi(props.order.id, file)
}

function uploadFile(file) {
  return orderRichFileApi(props.order.id, file)
}

async function save() {
  saving.value = true
  try {
    const html = editorRef.value?.getHtml?.() ?? draft.value
    const res = await orderImageContentApi(props.order.id, html)
    emit('updated', res.data?.image_html ?? html)
    editing.value = false
    ElMessage.success(t('order.saveContent'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    saving.value = false
  }
}

watch(() => props.order.id, cancelEdit)

defineExpose({ startEdit })
</script>

<style scoped>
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
.image-empty {
  margin: 0;
  padding: 22px 12px;
  border: 1px dashed #c9cfda;
  border-radius: 10px;
  text-align: center;
  font-size: 13px;
  color: var(--erp-muted);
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
</style>
