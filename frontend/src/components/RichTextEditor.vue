<template>
  <div ref="wrapRef" class="rich-editor-wrap" :class="{ 'is-dragover': dragOver }">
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
    <div
      v-if="selectedImg"
      class="img-resize-overlay"
      :style="overlayStyle"
      @mousedown.stop
    >
      <div class="img-resize-presets">
        <button
          v-for="pct in widthPresets"
          :key="pct"
          type="button"
          class="preset-btn"
          :class="{ active: Math.round(currentPercent) === pct }"
          @click="applyPreset(pct)"
        >
          {{ pct }}%
        </button>
      </div>
      <span
        class="img-resize-handle"
        title="resize"
        @mousedown.prevent="startDrag"
        @touchstart.prevent="startDrag"
      />
    </div>
    <input ref="fileInputRef" type="file" class="hidden-file" @change="onFilePicked" />
    <input ref="imageInputRef" type="file" accept="image/*" class="hidden-file" @change="onImagePicked" />
  </div>
</template>

<script setup>
import Quill from 'quill'
import { QuillEditor } from '@vueup/vue-quill'
import '@vueup/vue-quill/dist/vue-quill.snow.css'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  DEFAULT_WIDTH,
  IMAGE_WIDTH_PRESETS,
  getImageWidthPercent,
  registerResizableImage,
  setImageWidthPercent,
} from '@/utils/quillResizableImage'

// 在编辑器创建前注册；与 onReady 二次注册互为兜底（版本对齐后应为同一 Quill）
registerResizableImage(Quill)
try {
  const icons = Quill.import('ui/icons')
  icons.attach =
    '<svg viewbox="0 0 18 18"><path class="ql-stroke" d="M7.5 11.5L10.5 8.5M11.5 7.5L8.5 10.5M12.5 3.5L6 10c-.8.8-.8 2.1 0 2.9s2.1.8 2.9 0l6.6-6.6c1.4-1.4 1.4-3.7 0-5.1s-3.7-1.4-5.1 0L3.6 8.6c-2 2-2 5.2 0 7.2s5.2 2 7.2 0l6.5-6.5" fill="none" stroke-width="1.2"></path></svg>'
} catch {
  /* ignore */
}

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

const wrapRef = ref(null)
const editorRef = ref(null)
const fileInputRef = ref(null)
const imageInputRef = ref(null)
const innerHtml = ref(props.modelValue || '')
const dragOver = ref(false)
const selectedImg = ref(null)
const currentPercent = ref(100)
const overlayBox = ref({ top: 0, left: 0, width: 0, height: 0 })
const widthPresets = IMAGE_WIDTH_PRESETS

let quillInstance = null
let QuillCtor = null
let dragDepth = 0
let boundRoot = null
let onRootPaste = null
let onRootDrop = null
let onRootDragOver = null
let onRootDragEnter = null
let onRootDragLeave = null
let onRootClick = null
let onRootScroll = null
let resizing = false
let resizeStartX = 0
let resizeStartPct = 100
let onDocMove = null
let onDocUp = null

const toolbar = [
  ['bold', 'italic', 'underline'],
  [{ list: 'ordered' }, { list: 'bullet' }],
  ['link', 'image', 'attach'],
]

const overlayStyle = computed(() => ({
  top: `${overlayBox.value.top}px`,
  left: `${overlayBox.value.left}px`,
  width: `${overlayBox.value.width}px`,
  height: `${overlayBox.value.height}px`,
}))

watch(
  () => props.modelValue,
  (val) => {
    if (val !== innerHtml.value) innerHtml.value = val || ''
  },
)

watch(innerHtml, (val) => {
  emit('update:modelValue', val || '')
})

function editorContentWidth() {
  const editor = quillInstance?.root
  if (!editor) return 1
  const style = window.getComputedStyle(editor)
  const padL = Number.parseFloat(style.paddingLeft) || 0
  const padR = Number.parseFloat(style.paddingRight) || 0
  return Math.max(1, editor.clientWidth - padL - padR)
}

function syncOverlay() {
  const img = selectedImg.value
  const wrap = wrapRef.value
  if (!img || !wrap || !img.isConnected) {
    clearSelection()
    return
  }
  const wrapRect = wrap.getBoundingClientRect()
  const imgRect = img.getBoundingClientRect()
  overlayBox.value = {
    top: imgRect.top - wrapRect.top + wrap.scrollTop,
    left: imgRect.left - wrapRect.left + wrap.scrollLeft,
    width: imgRect.width,
    height: imgRect.height,
  }
  currentPercent.value = getImageWidthPercent(img, editorContentWidth())
}

function clearSelection() {
  selectedImg.value = null
  if (quillInstance?.root) {
    quillInstance.root.querySelectorAll('img.is-resizable-selected').forEach((el) => {
      el.classList.remove('is-resizable-selected')
    })
  }
}

function selectImage(img) {
  if (!img || !quillInstance?.root.contains(img)) {
    clearSelection()
    return
  }
  clearSelection()
  selectedImg.value = img
  img.classList.add('is-resizable-selected')
  nextTick(() => syncOverlay())
}

function commitHtmlFromDom() {
  if (!quillInstance) return
  innerHtml.value = quillInstance.root.innerHTML
  quillInstance.update('user')
}

function applyPreset(pct) {
  const img = selectedImg.value
  if (!img) return
  setImageWidthPercent(img, pct)
  currentPercent.value = pct
  commitHtmlFromDom()
  nextTick(() => syncOverlay())
}

function startDrag(event) {
  const img = selectedImg.value
  if (!img) return
  resizing = true
  const point = event.touches?.[0] || event
  resizeStartX = point.clientX
  resizeStartPct = getImageWidthPercent(img, editorContentWidth())

  onDocMove = (ev) => {
    if (!resizing || !selectedImg.value) return
    const p = ev.touches?.[0] || ev
    const delta = p.clientX - resizeStartX
    const editorW = editorContentWidth()
    const deltaPct = (delta / editorW) * 100
    setImageWidthPercent(selectedImg.value, resizeStartPct + deltaPct)
    currentPercent.value = getImageWidthPercent(selectedImg.value, editorW)
    syncOverlay()
  }
  onDocUp = () => {
    resizing = false
    document.removeEventListener('mousemove', onDocMove)
    document.removeEventListener('mouseup', onDocUp)
    document.removeEventListener('touchmove', onDocMove)
    document.removeEventListener('touchend', onDocUp)
    onDocMove = null
    onDocUp = null
    commitHtmlFromDom()
    nextTick(() => syncOverlay())
  }

  document.addEventListener('mousemove', onDocMove)
  document.addEventListener('mouseup', onDocUp)
  document.addEventListener('touchmove', onDocMove, { passive: false })
  document.addEventListener('touchend', onDocUp)
}

function onReady(quill) {
  quillInstance = quill
  QuillCtor = quill.constructor
  boundRoot = quill.root

  // 必须用编辑器自身的 Quill 注册，避免双副本 Registry 不一致
  registerResizableImage(QuillCtor)
  try {
    const icons = QuillCtor.import('ui/icons')
    icons.attach =
      '<svg viewbox="0 0 18 18"><path class="ql-stroke" d="M7.5 11.5L10.5 8.5M11.5 7.5L8.5 10.5M12.5 3.5L6 10c-.8.8-.8 2.1 0 2.9s2.1.8 2.9 0l6.6-6.6c1.4-1.4 1.4-3.7 0-5.1s-3.7-1.4-5.1 0L3.6 8.6c-2 2-2 5.2 0 7.2s5.2 2 7.2 0l6.5-6.5" fill="none" stroke-width="1.2"></path></svg>'
  } catch {
    /* ignore icon patch failures */
  }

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
  onRootClick = (event) => {
    const img = event.target?.closest?.('img')
    if (img && boundRoot.contains(img)) {
      selectImage(img)
      return
    }
    clearSelection()
  }
  onRootScroll = () => {
    if (selectedImg.value) syncOverlay()
  }

  const Delta = QuillCtor.import('delta')
  quill.clipboard.addMatcher('IMG', (node) => {
    const src = node.getAttribute('src') || ''
    const width = node.style?.width || DEFAULT_WIDTH
    return new Delta().insert({ image: { src, width } })
  })

  boundRoot.addEventListener('paste', onRootPaste, true)
  boundRoot.addEventListener('drop', onRootDrop, true)
  boundRoot.addEventListener('dragover', onRootDragOver, true)
  boundRoot.addEventListener('dragenter', onRootDragEnter, true)
  boundRoot.addEventListener('dragleave', onRootDragLeave, true)
  boundRoot.addEventListener('click', onRootClick, true)
  boundRoot.addEventListener('scroll', onRootScroll, true)
  window.addEventListener('resize', syncOverlay)
}

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncOverlay)
  if (onDocMove) {
    document.removeEventListener('mousemove', onDocMove)
    document.removeEventListener('touchmove', onDocMove)
  }
  if (onDocUp) {
    document.removeEventListener('mouseup', onDocUp)
    document.removeEventListener('touchend', onDocUp)
  }
  if (!boundRoot) return
  boundRoot.removeEventListener('paste', onRootPaste, true)
  boundRoot.removeEventListener('drop', onRootDrop, true)
  boundRoot.removeEventListener('dragover', onRootDragOver, true)
  boundRoot.removeEventListener('dragenter', onRootDragEnter, true)
  boundRoot.removeEventListener('dragleave', onRootDragLeave, true)
  boundRoot.removeEventListener('click', onRootClick, true)
  boundRoot.removeEventListener('scroll', onRootScroll, true)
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
      // 先插入字符串 src（兼容默认 Image blot），再写宽度，避免双副本时对象 value 丢 src
      quillInstance.insertEmbed(index, 'image', url, 'user')
      quillInstance.setSelection(index + 1)
      nextTick(() => {
        const imgs = quillInstance.root.querySelectorAll('img')
        let target = null
        for (let i = imgs.length - 1; i >= 0; i -= 1) {
          if (imgs[i].getAttribute('src') === url) {
            target = imgs[i]
            break
          }
        }
        if (target) {
          setImageWidthPercent(target, 100)
          commitHtmlFromDom()
          selectImage(target)
        }
      })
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
  clearSelection()
  innerHtml.value = ''
  if (quillInstance) quillInstance.setText('')
}

defineExpose({ getHtml, hasContent, clear })
</script>

<style scoped>
.rich-editor-wrap {
  position: relative;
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
.rich-editor-wrap :deep(.ql-editor img) {
  max-width: 100%;
  height: auto;
  cursor: pointer;
  border-radius: 6px;
}
.rich-editor-wrap :deep(.ql-editor img.is-resizable-selected) {
  outline: 2px solid var(--erp-accent, #2563eb);
  outline-offset: 2px;
}
.img-resize-overlay {
  position: absolute;
  z-index: 5;
  pointer-events: none;
  box-sizing: border-box;
  border: 2px solid var(--erp-accent, #2563eb);
  border-radius: 6px;
}
.img-resize-presets {
  position: absolute;
  top: -34px;
  left: 0;
  display: flex;
  gap: 4px;
  pointer-events: auto;
}
.preset-btn {
  height: 26px;
  padding: 0 8px;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 6px;
  background: #fff;
  font-size: 12px;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}
.preset-btn:hover,
.preset-btn.active {
  border-color: var(--erp-accent, #2563eb);
  color: var(--erp-accent, #2563eb);
}
.img-resize-handle {
  position: absolute;
  right: -7px;
  bottom: -7px;
  width: 14px;
  height: 14px;
  border-radius: 3px;
  background: var(--erp-accent, #2563eb);
  border: 2px solid #fff;
  cursor: nwse-resize;
  pointer-events: auto;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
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
