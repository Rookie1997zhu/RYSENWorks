<template>
  <input
    v-if="editing"
    ref="input"
    v-model="draft"
    class="cell-input"
    :class="{ money }"
    :inputmode="money ? 'decimal' : 'text'"
    :maxlength="money ? 16 : 2000"
    :placeholder="placeholder"
    :aria-label="label"
    @keydown.enter="onEnter"
    @keydown.esc="editing = false"
    @blur="commit"
  />
  <button v-else type="button" class="cell-btn" :title="label" @click="start"><slot /></button>
</template>

<script setup>
// 表格里点一下就能改的格子：回车或点别处保存，Esc 取消，清空保存为 null。
import { nextTick, ref } from 'vue'

const props = defineProps({
  value: { type: String, default: '' },
  label: { type: String, required: true },
  placeholder: { type: String, default: '' },
  money: { type: Boolean, default: false },
})
const emit = defineEmits(['save'])
const editing = ref(false)
const draft = ref('')
const input = ref(null)
let original = ''

async function start() {
  original = (props.value || '').replace(props.money ? /\.00$/ : /$^/, '')
  draft.value = original
  editing.value = true
  await nextTick()
  input.value?.select()
}

function onEnter(event) {
  // 中韩文输入法里回车是选词，不是保存
  if (!event.isComposing) commit()
}

function commit() {
  if (!editing.value) return
  editing.value = false
  const text = props.money ? draft.value.replace(/[,¥￥\s]/g, '') : draft.value.trim()
  if (text !== original) emit('save', text === '' ? null : text)
}
</script>

<style scoped>
.cell-btn { display: inline-block; min-width: 56px; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; border: 1px dashed transparent; border-radius: 6px; background: none; padding: 2px 6px; font: inherit; color: inherit; text-align: inherit; cursor: text; }
.cell-btn:hover, .cell-btn:focus-visible { border-color: var(--erp-border); background: var(--erp-panel); }
.cell-input { width: 100%; min-width: 110px; box-sizing: border-box; border: 1px solid var(--erp-accent); border-radius: 6px; padding: 2px 6px; font: inherit; }
.cell-input.money { max-width: 130px; text-align: right; }
</style>
