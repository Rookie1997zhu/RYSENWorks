<template>
  <div ref="rootRef">
    <el-upload
      :auto-upload="false"
      :show-file-list="false"
      multiple
      accept="image/*,application/pdf"
      :on-change="onChange"
    >
      <el-button>{{ t('approval.upload') }}</el-button>
    </el-upload>
    <p class="muted hint">{{ t('approval.uploadHint') }}</p>
    <ul v-if="existing.length || files.length" class="file-list">
      <li v-for="item in existing" :key="`old-${item.id}`">
        <a :href="item.url" target="_blank" rel="noopener">{{ item.original_name || item.id }}</a>
        <el-button v-if="editable" link type="danger" @click="emit('remove-existing', item.id)">
          {{ t('common.delete') }}
        </el-button>
      </li>
      <li v-for="(file, index) in files" :key="`new-${index}`">
        <span>{{ file.name }}</span>
        <el-button link type="danger" @click="removeNew(index)">{{ t('common.delete') }}</el-button>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

defineProps({
  existing: { type: Array, default: () => [] },
  editable: { type: Boolean, default: true },
})

const files = defineModel({ type: Array, default: () => [] })
const emit = defineEmits(['remove-existing'])
const { t } = useI18n()
const rootRef = ref(null)

onMounted(() => {
  const input = rootRef.value?.querySelector('input[type="file"]')
  if (input) input.setAttribute('capture', 'environment')
})

function onChange(uploadFile) {
  const raw = uploadFile?.raw
  if (!raw) return
  if (files.value.some((file) => file.name === raw.name && file.size === raw.size)) return
  files.value = [...files.value, raw]
}

function removeNew(index) {
  files.value = files.value.filter((_, i) => i !== index)
}
</script>

<style scoped>
.hint {
  margin: 6px 0 0;
  font-size: 12px;
}
.file-list {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
}
.file-list li {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
}
</style>
