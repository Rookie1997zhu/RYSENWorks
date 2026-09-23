<template>
  <form class="search-capsule" @submit.prevent="submitSearch">
    <el-icon class="search-icon"><Search /></el-icon>
    <input
      :value="modelValue"
      type="search"
      class="search-input"
      :placeholder="placeholder"
      @input="onInput"
    />
    <button type="submit" class="search-btn">{{ buttonLabel }}</button>
  </form>
</template>

<script setup>
import { Search } from '@element-plus/icons-vue'
import { trackSearch } from '@/utils/tracker'

const props = defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '' },
  buttonLabel: { type: String, default: '搜索' },
})

const emit = defineEmits(['update:modelValue', 'search'])

function onInput(event) {
  const value = event.target.value
  emit('update:modelValue', value)
  if (!value.trim()) {
    emit('search', '')
  }
}

function submitSearch() {
  const keyword = (props.modelValue || '').trim()
  trackSearch(keyword)
  emit('search', keyword)
}
</script>

<style scoped>
.search-capsule {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
  max-width: 360px;
  padding: 0 6px 0 14px;
  height: 36px;
  background: #fff;
  border: 1px solid var(--erp-border, #e5e7eb);
  border-radius: 999px;
}
.search-icon {
  color: #9ca3af;
  font-size: 16px;
  flex-shrink: 0;
}
.search-input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-size: 14px;
  color: var(--erp-ink, #1f2933);
}
.search-input::placeholder {
  color: #9ca3af;
}
.search-btn {
  flex-shrink: 0;
  height: 28px;
  padding: 0 12px;
  border: none;
  border-radius: 999px;
  background: var(--erp-accent, #0f766e);
  color: #fff;
  font-size: 13px;
  cursor: pointer;
}
.search-btn:hover {
  opacity: 0.92;
}
</style>
