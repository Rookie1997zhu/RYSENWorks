<template>
  <div>
    <div class="panel tools">
      <el-button type="primary" @click="openEdit(null)">{{ t('announcement.create') }}</el-button>
    </div>
    <div class="panel" v-loading="loading">
      <el-table :data="items" :empty-text="t('announcement.empty')">
        <el-table-column :label="t('announcement.fields.title')" prop="title" min-width="200" />
        <el-table-column :label="t('announcement.fields.period')" min-width="190">
          <template #default="{ row }">{{ row.starts_on }} ~ {{ row.ends_on || t('announcement.noEnd') }}</template>
        </el-table-column>
        <el-table-column :label="t('announcement.fields.popup')" width="90">
          <template #default="{ row }">{{ row.popup ? '✓' : '—' }}</template>
        </el-table-column>
        <el-table-column :label="t('announcement.fields.state')" width="100">
          <template #default="{ row }">{{ t(`announcement.state.${row.state}`) }}</template>
        </el-table-column>
        <el-table-column width="150">
          <template #default="{ row }">
            <el-button size="small" @click="openEdit(row)">{{ t('common.edit') }}</el-button>
            <el-button size="small" type="danger" plain @click="remove(row)">{{ t('common.delete') }}</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="editing" :title="form.id ? t('announcement.edit') : t('announcement.create')" width="min(820px, calc(100vw - 16px))" destroy-on-close>
      <el-form label-position="top" @submit.prevent>
        <el-form-item :label="t('announcement.fields.title')" required>
          <el-input v-model="form.title" maxlength="100" show-word-limit />
        </el-form-item>
        <el-form-item :label="t('announcement.fields.body')" required>
          <RichTextEditor
            ref="editorRef"
            v-model="form.body_html"
            class="editor"
            :attachable="false"
            :upload-image="announcementImageApi"
            :upload-file="rejectFile"
            :image-label="t('announcement.insertImage')"
            :drop-hint="t('announcement.dropHint')"
          />
        </el-form-item>
        <div class="row">
          <el-form-item :label="t('announcement.fields.startsOn')" required>
            <el-date-picker v-model="form.starts_on" type="date" value-format="YYYY-MM-DD" :clearable="false" />
          </el-form-item>
          <el-form-item :label="t('announcement.fields.endsOn')">
            <el-date-picker v-model="form.ends_on" type="date" value-format="YYYY-MM-DD" :placeholder="t('announcement.noEnd')" />
          </el-form-item>
          <el-form-item :label="t('announcement.fields.popup')">
            <el-switch v-model="form.popup" />
          </el-form-item>
        </div>
        <el-form-item :label="t('announcement.fields.link')">
          <el-input v-model="form.link_url" maxlength="500" placeholder="https://" clearable />
        </el-form-item>
        <el-form-item :label="t('announcement.fields.attachments')">
          <div class="files">
            <span v-for="file in form.attachments" :key="file.id" class="file">
              {{ file.original_name }}
              <button type="button" :aria-label="t('common.delete')" @click="removeAttachment(file)">×</button>
            </span>
            <span v-for="(file, i) in queued" :key="`new-${i}`" class="file new">
              {{ file.name }}
              <button type="button" :aria-label="t('common.delete')" @click="queued.splice(i, 1)">×</button>
            </span>
            <el-upload :show-file-list="false" :auto-upload="false" multiple accept=".jpg,.jpeg,.png,.gif,.webp,.pdf,.xlsx,.xls,.csv,.doc,.docx" :on-change="queueFile">
              <el-button size="small">{{ t('announcement.addFile') }}</el-button>
            </el-upload>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editing = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="save">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { defineAsyncComponent, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  announcementAttachmentApi,
  announcementAttachmentDeleteApi,
  announcementCreateApi,
  announcementDeleteApi,
  announcementImageApi,
  announcementManageListApi,
  announcementUpdateApi,
} from '@/api/announcements'
import { errorText } from '@/views/accounting/money'

const RichTextEditor = defineAsyncComponent(() => import('@/components/RichTextEditor.vue'))

const { t } = useI18n()
const items = ref([])
const loading = ref(false)
const editing = ref(false)
const saving = ref(false)
const editorRef = ref(null)
const queued = ref([])
const form = reactive({})

async function load() {
  loading.value = true
  try {
    items.value = (await announcementManageListApi()).data.items
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    loading.value = false
  }
}
onMounted(load)

function today() {
  const now = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

function openEdit(row) {
  Object.assign(form, {
    id: row?.id || null,
    title: row?.title || '',
    body_html: row?.body_html || '',
    starts_on: row?.starts_on || today(),
    ends_on: row?.ends_on || null,
    popup: row ? row.popup : true,
    link_url: row?.link_url || '',
    attachments: [...(row?.attachments || [])],
  })
  queued.value = []
  editing.value = true
}

function rejectFile() {
  return Promise.reject(new Error(t('announcement.useAttachments')))
}
function queueFile(file) {
  queued.value.push(file.raw)
}

async function save() {
  saving.value = true
  const payload = {
    title: form.title.trim(),
    body_html: editorRef.value?.getHtml?.() ?? form.body_html,
    starts_on: form.starts_on,
    ends_on: form.ends_on || null,
    popup: form.popup,
    link_url: form.link_url.trim(),
  }
  try {
    const res = form.id ? await announcementUpdateApi(form.id, payload) : await announcementCreateApi(payload)
    // 公告已经存下了：附件传失败时留在弹窗里重试，不能再新建一条
    form.id = res.data.id
    while (queued.value.length) {
      const uploaded = await announcementAttachmentApi(form.id, queued.value[0])
      form.attachments.push(uploaded.data)
      queued.value.shift()
    }
    editing.value = false
    ElMessage.success(t('announcement.saved'))
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    saving.value = false
    await load()
  }
}

async function confirmDelete(name) {
  try {
    await ElMessageBox.confirm(t('announcement.deleteConfirm'), name, { type: 'warning' })
    return true
  } catch {
    return false
  }
}

async function remove(row) {
  if (!(await confirmDelete(row.title))) return
  try {
    await announcementDeleteApi(row.id)
    await load()
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
}

async function removeAttachment(file) {
  if (!(await confirmDelete(file.original_name))) return
  try {
    await announcementAttachmentDeleteApi(file.id)
    form.attachments = form.attachments.filter((row) => row.id !== file.id)
    await load()
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  }
}
</script>

<style scoped>
.tools { margin-bottom: 12px; }
.row { display: flex; flex-wrap: wrap; gap: 0 18px; }
.editor { width: 100%; }
.files { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.file { display: inline-flex; align-items: center; gap: 4px; max-width: 280px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; border: 1px solid var(--erp-border); border-radius: 6px; padding: 0 8px; font-size: 12px; }
.file.new { border-style: dashed; }
.file button { border: 0; background: none; cursor: pointer; color: var(--erp-muted); }
</style>
