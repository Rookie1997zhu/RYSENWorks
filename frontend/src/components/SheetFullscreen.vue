<template>
  <Teleport to="body" :disabled="!fullscreen">
    <div class="sheet-frame" :class="{ 'is-fullscreen': fullscreen }">
      <div class="sheet-frame-bar">
        <div class="sheet-frame-tools">
          <slot name="toolbar" />
        </div>
        <el-button size="small" @click="toggle">
          {{ fullscreen ? t('sheet.exitFullscreen') : t('sheet.fullscreen') }}
        </el-button>
      </div>
      <slot :table-max-height="tableMaxHeight" />
    </div>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  fullscreen: { type: Boolean, default: false },
  editing: { type: Boolean, default: false },
  normalMaxHeight: { type: Number, default: 380 },
})

const emit = defineEmits(['update:fullscreen', 'resized'])
const { t } = useI18n()
const viewport = ref(typeof window === 'undefined' ? 800 : window.innerHeight)

const tableMaxHeight = computed(() => {
  if (!props.fullscreen) return props.normalMaxHeight
  return Math.max(240, viewport.value - 88)
})

function toggle() {
  emit('update:fullscreen', !props.fullscreen)
}

function onResize() {
  viewport.value = window.innerHeight
  emit('resized')
}

function onKeydown(event) {
  if (event.key !== 'Escape' || !props.fullscreen || props.editing) return
  event.preventDefault()
  event.stopPropagation()
  emit('update:fullscreen', false)
}

watch(() => props.fullscreen, () => {
  viewport.value = window.innerHeight
  emit('resized')
})

onMounted(() => {
  window.addEventListener('resize', onResize)
  window.addEventListener('keydown', onKeydown, true)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('keydown', onKeydown, true)
})
</script>

<style>
.sheet-frame.is-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 5000;
  display: flex;
  flex-direction: column;
  background: #fff;
  padding: 12px 16px 16px;
}
.sheet-frame-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.sheet-frame-tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}
.sheet-frame.is-fullscreen .items-table-host {
  flex: 1;
  min-height: 0;
}
</style>
