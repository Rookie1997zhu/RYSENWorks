<template>
  <div v-if="balance" class="balance panel">
    <span>{{ t('approval.balanceYear', { year: balance.year }) }}</span>
    <span>{{ t('approval.balanceTotal') }} {{ balance.total }}</span>
    <span>{{ t('approval.balanceUsed') }} {{ balance.used }}</span>
    <strong>{{ t('approval.balanceRemaining') }} {{ balance.remaining }}</strong>
    <p v-if="!balance.hire_date" class="muted hint">{{ t('approval.missingHireDate') }}</p>
    <div v-if="$slots.default" class="actions">
      <slot />
    </div>
  </div>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

defineProps({
  balance: { type: Object, default: null },
})
const { t } = useI18n()
</script>

<style scoped>
.balance {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 20px;
  margin-bottom: 12px;
  padding: 12px 16px;
  align-items: baseline;
}
.hint {
  flex-basis: 100%;
  margin: 0;
}
.actions {
  flex-basis: 100%;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
