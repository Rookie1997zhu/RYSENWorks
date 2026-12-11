<template>
  <el-dialog
    :model-value="modelValue"
    append-to-body
    destroy-on-close
    align-center
    :show-close="false"
    :close-on-press-escape="false"
    :close-on-click-modal="false"
    class="doc-editor-dialog doc-editor-a4"
    @update:model-value="onVisible"
    @opened="measure"
    @closed="emit('closed')"
  >
    <template #header>
      <div class="doc-editor-bar">
        <div class="doc-editor-title">
          <h3>{{ title }}</h3>
          <slot name="status" />
        </div>
        <div class="doc-editor-actions">
          <slot name="actions" />
          <el-button @click="close">{{ t('common.close') }}</el-button>
        </div>
      </div>
    </template>

    <div class="doc-editor-body">
      <el-collapse v-model="openNames" class="doc-editor-info">
        <slot name="info" />
      </el-collapse>
      <div v-if="$slots.toolbar" class="doc-editor-toolbar">
        <slot name="toolbar" />
      </div>
      <div ref="measureRef" class="doc-editor-table">
        <slot name="table" :table-height="tableHeight" />
      </div>
      <div v-if="$slots.extra" class="doc-editor-extra">
        <slot name="extra" />
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  defaultOpen: { type: Array, default: () => [] },
})

const emit = defineEmits(['update:modelValue', 'resized', 'closed'])
const { t } = useI18n()
const openNames = ref([])
const measureRef = ref(null)
const tableHeight = ref(320)
let observer = null

function applyOpen() {
  openNames.value = [...props.defaultOpen]
}

function measure() {
  const el = measureRef.value
  if (!el) return
  const next = Math.floor(el.clientHeight)
  if (next > 80 && next !== tableHeight.value) tableHeight.value = next
  emit('resized')
}

function close() {
  emit('update:modelValue', false)
}

function onVisible(value) {
  emit('update:modelValue', value)
}

watch(() => props.modelValue, (visible) => {
  if (visible) applyOpen()
})

watch(() => props.defaultOpen.join('\n'), () => {
  if (props.modelValue) applyOpen()
})

watch(measureRef, (el, prev) => {
  if (!observer) observer = new ResizeObserver(() => measure())
  if (prev) observer.unobserve(prev)
  if (el) {
    observer.observe(el)
    nextTick(measure)
  }
})

onBeforeUnmount(() => observer?.disconnect())
</script>

<style>
.el-dialog.doc-editor-a4 {
  width: min(1680px, 96vw) !important;
  height: min(860px, 92vh);
  max-width: 96vw;
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  margin: 0 auto;
  border-radius: 6px;
  box-shadow: 0 12px 36px rgba(15, 23, 42, 0.18);
  overflow: hidden;
}
.el-dialog.doc-editor-a4 .el-dialog__header {
  margin: 0;
  padding: 10px 16px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.el-dialog.doc-editor-a4 .el-dialog__body {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding: 8px 16px 12px;
}
.doc-editor-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.doc-editor-title {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.doc-editor-title h3 {
  margin: 0;
  font-size: 16px;
  white-space: nowrap;
}
.doc-editor-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.doc-editor-body {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.doc-editor-info {
  flex: 0 0 auto;
  border-bottom: 0;
}
.doc-editor-info .el-collapse-item__header {
  font-weight: 600;
}
.doc-editor-summary {
  margin-left: 12px;
  font-weight: 400;
  color: var(--el-text-color-secondary);
}
.doc-editor-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  padding: 8px 0 6px;
}
.doc-editor-table {
  flex: 1;
  min-height: 0;
}
.doc-editor-extra {
  flex: 0 0 auto;
  padding-top: 8px;
}
.doc-editor-fields {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 8px 12px;
}
.doc-editor-fields .span-2 {
  grid-column: span 2;
}
@media (max-width: 768px) {
  .doc-editor-bar {
    align-items: flex-start;
    flex-direction: column;
  }
  .doc-editor-fields .span-2 {
    grid-column: span 1;
  }
}
</style>
