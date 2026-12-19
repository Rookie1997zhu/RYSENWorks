<template>
  <el-dialog
    v-model="docs.createDialog.visible"
    :title="kind ? t(`orderDocs.createTitle.${kind}`) : ''"
    width="520px"
    append-to-body
    destroy-on-close
    class="responsive-dialog"
    :close-on-click-modal="!docs.createDialog.submitting"
  >
    <div class="source-list" role="radiogroup" :aria-label="t('orderDocs.chooseSource')">
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        role="radio"
        class="source-option"
        :class="{ active: choice === option.value }"
        :aria-checked="choice === option.value"
        :disabled="docs.createDialog.submitting"
        @click="choice = option.value"
      >
        <span class="source-dot" />
        <span class="source-text">
          <strong>{{ option.title }}</strong>
          <span>{{ option.detail }}</span>
          <span v-if="option.note" class="source-note">{{ option.note }}</span>
        </span>
      </button>
    </div>
    <template #footer>
      <div class="create-footer">
        <span class="muted">{{ t('orderDocs.draftHint') }}</span>
        <el-button type="primary" :loading="docs.createDialog.submitting" @click="submit">
          {{ choice === 'import' ? t('orderDocs.chooseFile') : t('orderDocs.createAndOpen') }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  docs: { type: Object, required: true },
})

const { t } = useI18n()
const choice = ref('import')
const kind = computed(() => props.docs.createDialog.kind)

const options = computed(() => [
  ...props.docs.createSources.map((source) => ({
    value: source.kind,
    title: t('orderDocs.fromDocument', { name: t(`orderDocs.kind.${source.kind}`) }),
    detail: [
      source.number,
      t(`orderDocs.status.${source.status}`),
      t('orderDocs.rows', { count: source.item_count }),
    ].join(' · '),
    note: t(`orderDocs.brings.${kind.value}.${source.kind}`),
  })),
  { value: 'import', title: t('orderDocs.importFile'), detail: t('orderDocs.importFileHint') },
  { value: 'none', title: t('orderDocs.blank'), detail: t(`orderDocs.blankHint.${kind.value || 'bom'}`) },
])

// 后端已把最合适的来源（已确认优先）排在第一个
watch(
  () => props.docs.createDialog.visible,
  (visible) => {
    if (!visible) return
    choice.value = props.docs.createSources[0]?.kind || 'import'
  },
)

function submit() {
  if (choice.value === 'import') props.docs.importFile()
  else props.docs.createFrom(choice.value)
}
</script>

<style scoped>
.source-list {
  display: grid;
  gap: 10px;
}
.source-option {
  display: flex;
  gap: 12px;
  width: 100%;
  padding: 12px 14px;
  border: 1px solid var(--erp-border);
  border-radius: 10px;
  background: var(--erp-panel);
  color: var(--erp-ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.source-option:hover {
  border-color: var(--erp-accent);
}
.source-option:focus-visible {
  outline: 2px solid var(--erp-accent);
  outline-offset: 2px;
}
.source-option.active {
  border-color: var(--erp-accent);
  background: var(--erp-accent-softer);
}
.source-dot {
  flex: 0 0 16px;
  height: 16px;
  margin-top: 2px;
  border: 1px solid #b7c4c6;
  border-radius: 50%;
  background: #fff;
}
.source-option.active .source-dot {
  border: 5px solid var(--erp-accent);
}
.source-text {
  display: grid;
  gap: 2px;
  min-width: 0;
  font-size: 13px;
  overflow-wrap: anywhere;
}
.source-text strong {
  font-size: 14px;
}
.source-text span {
  color: var(--erp-muted);
}
.create-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
}
</style>
