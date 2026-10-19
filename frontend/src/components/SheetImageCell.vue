<template>
  <div
    class="sheet-cell sheet-image-cell"
    :class="{ 'is-sheet-drop': dropping }"
    :data-sheet-row="rowIndex"
    :data-sheet-col="column.key"
    tabindex="-1"
    :title="locked ? undefined : t('sheet.dropImage')"
    @dragenter.prevent="onDragEnter"
    @dragover.prevent="onDragOver"
    @dragleave="onDragLeave"
    @drop.prevent="onDrop"
  >
    <div v-if="!group" class="img-cell">
      <el-image
        v-if="row[urlKey]"
        :src="row[urlKey]"
        fit="cover"
        class="row-thumb"
        :preview-src-list="[row[urlKey]]"
        preview-teleported
      />
      <span v-if="uploading" class="sheet-image-status">{{ t('sheet.uploading') }}</span>
      <el-upload
        v-if="!locked"
        :show-file-list="false"
        accept="image/*"
        :http-request="onPick"
      >
        <el-button size="small" link type="primary">{{ uploadLabel }}</el-button>
      </el-upload>
      <el-button
        v-if="!locked && row[idKey]"
        size="small"
        link
        type="danger"
        @click="onClear"
      >
        {{ removeLabel }}
      </el-button>
      <span v-if="!row[urlKey] && locked" class="muted">—</span>
    </div>
    <span v-else class="muted">—</span>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  row: { type: Object, required: true },
  rowIndex: { type: Number, required: true },
  column: { type: Object, required: true },
  locked: { type: Boolean, default: false },
  group: { type: Boolean, default: false },
  uploadLabel: { type: String, default: '' },
  removeLabel: { type: String, default: '' },
  place: { type: Function, default: null },
  clear: { type: Function, default: null },
  imageKey: { type: String, default: 'image' },
})

const idKey = computed(() => `${props.imageKey}_id`)
const urlKey = computed(() => `${props.imageKey}_url`)

const { t } = useI18n()
const dropping = ref(false)
const uploading = ref(false)

function onDragEnter() {
  if (props.locked) return
  dropping.value = true
}

function onDragOver() {
  if (props.locked) return
  dropping.value = true
}

function onDragLeave(event) {
  if (event.currentTarget?.contains?.(event.relatedTarget)) return
  dropping.value = false
}

async function runPlace(files) {
  if (props.locked || typeof props.place !== 'function') return
  uploading.value = true
  try {
    await props.place(files)
  } finally {
    uploading.value = false
    dropping.value = false
  }
}

function onDrop(event) {
  dropping.value = false
  const files = Array.from(event.dataTransfer?.files || [])
  runPlace(files)
}

function onPick(option) {
  if (option?.file) runPlace([option.file])
}

function onClear() {
  if (typeof props.clear === 'function') props.clear()
}
</script>
