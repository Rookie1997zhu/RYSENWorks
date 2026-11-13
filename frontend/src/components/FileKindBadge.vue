<template>
  <span class="file-kind-badge" :class="`kind-${kind}`" :title="label || badge">
    <span class="file-kind-code">{{ badge }}</span>
    <span v-if="showLabel && label" class="file-kind-label">{{ label }}</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { getFileKindBadge } from '@/utils/filePreview'

const props = defineProps({
  kind: { type: String, default: 'other' },
  label: { type: String, default: '' },
  showLabel: { type: Boolean, default: false },
})

const badge = computed(() => getFileKindBadge(props.kind))
</script>

<style scoped>
.file-kind-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  vertical-align: middle;
}
.file-kind-code {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 34px;
  height: 20px;
  padding: 0 6px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  line-height: 1;
  color: #fff;
  background: #64748b;
}
.file-kind-label {
  font-size: 13px;
  color: var(--erp-muted, #6b7280);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.kind-pdf .file-kind-code {
  background: #dc2626;
}
.kind-excel .file-kind-code {
  background: #15803d;
}
.kind-word .file-kind-code {
  background: #1d4ed8;
}
.kind-ppt .file-kind-code {
  background: #c2410c;
}
.kind-zip .file-kind-code {
  background: #57534e;
}
.kind-image .file-kind-code {
  background: #7c3aed;
}
.kind-other .file-kind-code {
  background: #64748b;
}
</style>
