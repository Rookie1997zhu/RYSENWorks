<template>
  <div class="rich-editor-wrap" :class="{ 'is-dragover': dragOver }">
    <div class="rich-toolbar-extra">
      <button type="button" class="tool-btn" @click="pickImage">{{ imageLabel }}</button>
      <button type="button" class="tool-btn" @click="pickFile">{{ fileLabel }}</button>
      <span class="tool-hint">{{ dropHint }}</span>
    </div>
    <QuillEditor
      ref="editorRef"
      v-model:content="innerHtml"
      content-type="html"
      theme="snow"
      :toolbar="toolbar"
      :placeholder="placeholder"
      @ready="onReady"
    />
    <input ref="fileInputRef" type="file" class="hidden-file" @change="onFilePicked" />
    <input ref="imageInputRef" type="file" accept="image/*" class="hidden-file" @change="onImagePicked" />
  </div>
</template>

<script setup>
import Quill from 'quill'
import { QuillEditor } from '@vueup/vue-quill'
import '@vueup/vue-quill/dist/vue-quill.snow.css'
import { onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

const icons = Quill.import('ui/icons')
icons.attach =
  '<svg viewbox="0 0 18 18"><path class="ql-stroke" d="M7.5 11.5L10.5 8.5M11.5 7.5L8.5 10.5M12.5 3.5L6 10c-.8.8-.8 2.1 0 2.9s2.1.8 2.9 0l6.6-6.6c1.4-1.4 1.4-3.7 0-5.1s-3.7-1.4-5.1 0L3.6 8.6c-2 2-2 5.2 0 7.2s5.2 2 7.2 0l6.5-6.5" fill="none" stroke-width="1.2"></path></svg>'

const props = defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '' },
  uploadImage: { type: Function, required: true },
  uploadFile: { type: Function, required: true },
  imageLabel: { type: String, default: '图片' },
  fileLabel: { type: String, default: '附件' },
  dropHint: { type: String, default: '支持拖拽或粘贴文件/图片' },
})

const emit = defineEmits(['update:modelValue'])

const editorRef = ref(null)
const fileInputRef = ref(null)
const imageInputRef = ref(null)
const innerHtml = ref(props.modelValue || '')
const dragOver = ref(false)
let quillInstance = null
let dragDepth = 0
let boundRoot = null
let onRootPaste = null
let onRootDrop = null
let onRootDragOver = null
let onRootDragEnter = null
let onRootDragLeave = null

const toolbar = [
  ['bold', 'italic', 'underline'],
  [{ list: 'ordered' }, { list: 'bullet' }],
  ['link', 'image', 'attach'],
]

watch(
  () => props.modelValue,
  (val) => {
    if (val !== innerHtml.value) innerHtml.value = val || ''
  },
)

watch(innerHtml, (val) => {
  emit('update:modelValue', val || '')
})

function onReady(quill) {
  quillInstance = quill
  boundRoot = quill.root

  const toolbarModule = quill.getModule('toolbar')
  if (toolbarModule) {
    toolbarModule.addHandler('image', pickImage)
    toolbarModule.addHandler('attach', pickFile)
  }

  onRootPaste = (event) => handlePaste(event)
  onRootDrop = (event) => handleDrop(event)
  onRootDragOver = (event) => {
    event.preventDefault()
    dragOver.value = true
  }
  onRootDragEnter = (event) => {
    event.preventDefault()
    dragDepth += 1
    dragOver.value = true
  }
  onRootDragLeave = () => {
    dragDepth = Math.max(0, dragDepth - 1)
    if (dragDepth === 0) dragOver.value = false
  }

  boundRoot.addEventListener('paste', onRootPaste, true)
  boundRoot.addEventListener('drop', onRootDrop, true)
  boundRoot.addEventListener('dragover', onRootDragOver, true)
  boundRoot.addEventListener('dragenter', onRootDragEnter, true)
  boundRoot.addEventListener('dragleave', onRootDragLeave, true)
}

onBeforeUnmount(() => {
  if (!boundRoot) return
  boundRoot.removeEventListener('paste', onRootPaste, true)
  boundRoot.removeEventListener('drop', onRootDrop, true)
  boundRoot.removeEventListener('dragover', onRootDragOver, true)
  boundRoot.removeEventListener('dragenter', onRootDragEnter, true)
  boundRoot.removeEventListener('dragleave', onRootDragLeave, true)
})

function pickImage() {
  imageInputRef.value?.click()
}

function pickFile() {
  fileInputRef.value?.click()
}

function onImagePicked(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (file) insertFile(file)
}

function onFilePicked(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (file) insertFile(file)
}

function isImageFile(file) {
  if (file.type?.startsWith('image/')) return true
  return /\.(png|jpe?g|gif|webp|bmp|svg)$/i.test(file.name || '')
}

async function insertFile(file) {
  if (!quillInstance || !file) return
  try {
    const isImage = isImageFile(file)
    const res = isImage ? await props.uploadImage(file) : await props.uploadFile(file)
    const url = res?.data?.url
    if (!url) throw new Error(res?.message || 'upload failed')
    const range = quillInstance.getSelection(true)
    const index = range?.index ?? quillInstance.getLength()
    if (isImage) {
      quillInstance.insertEmbed(index, 'image', url, 'user')
      quillInstance.setSelection(index + 1)
    } else {
      const name = res?.data?.name || file.name || '附件'
      insertFileLink(index, name, url)
    }
  } catch (e) {
    ElMessage.error(e?.message || 'upload failed')
  }
}

function insertFileLink(index, name, url) {
  quillInstance.insertText(index, name, 'user')
  quillInstance.formatText(index, name.length, { link: url })
  quillInstance.insertText(index + name.length, ' ', 'user')
  quillInstance.setSelection(index + name.length + 1)
}

async function handleDrop(event) {
  event.preventDefault()
  event.stopPropagation()
  dragDepth = 0
  dragOver.value = false
  const files = Array.from(event.dataTransfer?.files || [])
  for (const file of files) {
    await insertFile(file)
  }
}

async function handlePaste(event) {
  const dt = event.clipboardData
  if (!dt) return

  const files = []
  if (dt.files?.length) {
    files.push(...Array.from(dt.files))
  } else {
    for (const item of Array.from(dt.items || [])) {
      if (item.kind === 'file') {
        const file = item.getAsFile()
        if (file) files.push(file)
      }
    }
  }
  if (!files.length) return

  event.preventDefault()
  event.stopPropagation()
  for (const file of files) {
    await insertFile(file)
  }
}

function getHtml() {
  if (quillInstance) return quillInstance.root.innerHTML
  return innerHtml.value || ''
}

function hasContent() {
  const quill = quillInstance || editorRef.value?.getQuill?.()
  if (quill) {
    const text = quill.getText().replace(/\n/g, '').trim()
    if (text) return true
    return /<(img|a)\b/i.test(quill.root.innerHTML)
  }
  const html = getHtml()
  const text = html.replace(/<[^>]+>/g, '').trim()
  return Boolean(text) || /<(img|a)\b/i.test(html)
}

function clear() {
  innerHtml.value = ''
  if (quillInstance) quillInstance.setText('')
}

defineExpose({ getHtml, hasContent, clear })
</script>

<style scoped>
.rich-editor-wrap {
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 10px;
  overflow: hidden;
  background: #fff;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.rich-editor-wrap.is-dragover {
  border-color: var(--erp-accent, #2563eb);
  background: var(--erp-accent-soft, #eff6ff);
}
.rich-toolbar-extra {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--erp-border, #e5e7eb);
  background: #fafafa;
}
.tool-btn {
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 6px;
  background: #fff;
  font-size: 13px;
  cursor: pointer;
}
.tool-btn:hover {
  border-color: var(--erp-accent, #2563eb);
  color: var(--erp-accent, #2563eb);
}
.tool-hint {
  font-size: 12px;
  color: var(--erp-muted, #6b7280);
}
.rich-editor-wrap :deep(.ql-toolbar) {
  border: none;
  border-bottom: 1px solid var(--erp-border, #e5e7eb);
}
.rich-editor-wrap :deep(.ql-container) {
  border: none;
  min-height: 120px;
  font-size: 14px;
}
.rich-editor-wrap :deep(.ql-editor) {
  min-height: 120px;
}
.hidden-file {
  display: none;
}
</style>

<style>
.ql-snow .ql-toolbar button.ql-attach::before {
  content: '📎';
  font-size: 14px;
}
</style>
