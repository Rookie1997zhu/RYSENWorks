<template>
  <Teleport to="body">
  <ul
    v-if="open"
    class="sheet-menu"
    :style="{ left: `${x}px`, top: `${y}px` }"
    @mousedown.stop
    @contextmenu.prevent
  >
    <li><button type="button" @click="pick('insert-above')">{{ t('sheet.insertAbove') }}</button></li>
    <li><button type="button" @click="pick('insert-below')">{{ t('sheet.insertBelow') }}</button></li>
    <li><button type="button" @click="pick('delete-rows')">{{ t('sheet.deleteRows') }}</button></li>
    <li><button type="button" @click="pick('clear')">{{ t('sheet.clear') }}</button></li>
  </ul>
  </Teleport>
</template>

<script setup>
import { onBeforeUnmount, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'

defineProps({
  open: { type: Boolean, default: false },
  x: { type: Number, default: 0 },
  y: { type: Number, default: 0 },
})

const emit = defineEmits(['close', 'insert-above', 'insert-below', 'delete-rows', 'clear'])
const { t } = useI18n()

function pick(name) {
  emit(name)
  emit('close')
}

function onPointerDown() {
  emit('close')
}

onMounted(() => window.addEventListener('mousedown', onPointerDown))
onBeforeUnmount(() => window.removeEventListener('mousedown', onPointerDown))
</script>
