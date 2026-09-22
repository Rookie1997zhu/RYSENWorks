<template>
  <div class="empty-state" :class="[`is-${size}`]">
    <span class="empty-state-icon" aria-hidden="true">
      <slot name="icon">
        <svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M4 7.5h16v11a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5v-11Z" />
          <path d="M8 7.5V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v1.5" />
          <path d="M4 11h16" />
        </svg>
      </slot>
    </span>
    <p class="empty-state-text">{{ text }}</p>
    <div v-if="$slots.default" class="empty-state-action">
      <slot />
    </div>
  </div>
</template>

<script setup>
defineProps({
  text: { type: String, required: true },
  size: { type: String, default: 'block' }, // block | inline
})
</script>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: var(--erp-muted, #6b7280);
  text-align: center;
}
.empty-state.is-block {
  padding: 20px 12px;
}
.empty-state.is-inline {
  flex-direction: row;
  justify-content: flex-start;
  gap: 6px;
  padding: 4px 0;
  text-align: left;
}
.empty-state-icon {
  display: inline-flex;
  color: var(--erp-muted, #6b7280);
  opacity: 0.75;
}
.empty-state.is-block .empty-state-icon {
  font-size: 28px;
}
.empty-state.is-inline .empty-state-icon {
  font-size: 14px;
  flex-shrink: 0;
}
.empty-state-text {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--erp-muted, #6b7280);
}
.empty-state-action {
  margin-top: 4px;
}
</style>
