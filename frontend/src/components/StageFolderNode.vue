<template>
  <div class="folder-node">
    <div class="folder-row" :class="{ selected: selectedFolderId === folder.id }">
      <button type="button" class="toggle" @click="$emit('toggle', folder.id)">
        {{ expandedIds.includes(folder.id) ? '▼' : '▶' }}
      </button>
      <button type="button" class="name" @click="$emit('select', folder.id)">{{ folder.name }}</button>
      <div v-if="canManage" class="actions">
        <el-button size="small" text @click="$emit('create-child', folder.id)">
          {{ t('order.newSubfolder') }}
        </el-button>
        <el-button size="small" text @click="$emit('rename', folder)">
          {{ t('order.renameFolder') }}
        </el-button>
        <el-button size="small" text type="danger" @click="$emit('remove', folder)">
          {{ t('order.deleteFolder') }}
        </el-button>
      </div>
    </div>

    <div v-if="expandedIds.includes(folder.id)" class="children">
      <StageFolderNode
        v-for="child in childFolders"
        :key="child.id"
        :folder="child"
        :folders="folders"
        :files-by-folder="filesByFolder"
        :expanded-ids="expandedIds"
        :selected-folder-id="selectedFolderId"
        :can-manage="canManage"
        :can-review="canReview"
        :can-upload="canUpload"
        @toggle="$emit('toggle', $event)"
        @select="$emit('select', $event)"
        @create-child="$emit('create-child', $event)"
        @rename="$emit('rename', $event)"
        @remove="$emit('remove', $event)"
        @review="(id, action) => $emit('review', id, action)"
        @reject="$emit('reject', $event)"
        @delete-file="$emit('delete-file', $event)"
        @move-file="$emit('move-file', $event)"
      />
      <AttachmentFileRow
        v-for="f in folderFiles"
        :key="f.id"
        :file-url="f.file_url"
        :preview-pdf-url="f.preview_pdf_url"
        :filename="f.original_name"
        :is-image="!!f.is_image"
        :show-thumb="!!f.is_image"
        :conversion-status="f.conversion_status"
        :review-status="f.review_status"
        :meta-text="metaOf(f)"
        :reject-reason="f.review_status === 'rejected' ? f.reject_reason : ''"
      >
        <template #actions>
          <template v-if="canReview && f.review_status === 'pending'">
            <el-button size="small" type="success" @click="$emit('review', f.id, 'approve')">
              {{ t('order.approve') }}
            </el-button>
            <el-button size="small" type="danger" @click="$emit('reject', f)">
              {{ t('order.reject') }}
            </el-button>
          </template>
          <el-button v-if="canUpload" size="small" plain @click="$emit('move-file', f)">
            {{ t('order.moveFile') }}
          </el-button>
          <el-button
            v-if="auth.canDeleteAttachment(f)"
            size="small"
            type="danger"
            plain
            @click="$emit('delete-file', f)"
          >
            {{ t('order.deleteFile') }}
          </el-button>
        </template>
      </AttachmentFileRow>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuthStore } from '@/stores/auth'
import AttachmentFileRow from '@/components/AttachmentFileRow.vue'
import StageFolderNode from '@/components/StageFolderNode.vue'
import { formatDateTime } from '@/utils/formatDateTime'

const props = defineProps({
  folder: { type: Object, required: true },
  folders: { type: Array, default: () => [] },
  filesByFolder: { type: Object, required: true },
  expandedIds: { type: Array, default: () => [] },
  selectedFolderId: { type: [Number, String], default: null },
  canManage: { type: Boolean, default: false },
  canReview: { type: Boolean, default: false },
  canUpload: { type: Boolean, default: false },
})

defineEmits([
  'toggle',
  'select',
  'create-child',
  'rename',
  'remove',
  'review',
  'reject',
  'delete-file',
  'move-file',
])

const { t, locale } = useI18n()
const auth = useAuthStore()

const childFolders = computed(() =>
  props.folders
    .filter((f) => f.parent_id === props.folder.id)
    .slice()
    .sort((a, b) => String(a.name).localeCompare(String(b.name))),
)

const folderFiles = computed(() => props.filesByFolder[props.folder.id] || [])

function metaOf(f) {
  const time = f.created_at ? formatDateTime(f.created_at, locale.value) : ''
  return `${f.uploaded_by_name || ''} · ${time}`
}
</script>

<style scoped>
.folder-node { margin-left: 12px; }
.folder-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  padding: 4px 6px;
  border-radius: 8px;
}
.folder-row.selected { background: var(--erp-accent-soft, #ccfbf1); }
.toggle, .name {
  border: 0;
  background: transparent;
  cursor: pointer;
  color: var(--erp-ink);
  padding: 2px 4px;
}
.name { font-weight: 600; font-size: 14px; }
.actions { display: flex; flex-wrap: wrap; gap: 2px; margin-left: auto; }
.children { display: flex; flex-direction: column; gap: 4px; margin-top: 4px; }
</style>
