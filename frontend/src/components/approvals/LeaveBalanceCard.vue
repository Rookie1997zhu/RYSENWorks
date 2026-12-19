<template>
  <div v-if="balance" class="balance panel">
    <div class="stats">
      <span class="year">{{ t('approval.balanceYear', { year: balance.year }) }}</span>
      <div class="stat">
        <span class="stat-label">{{ t('approval.balanceTotal') }}</span>
        <b class="stat-value">{{ balance.total }}</b>
      </div>
      <div class="stat">
        <span class="stat-label">{{ t('approval.balanceUsed') }}</span>
        <b class="stat-value">{{ balance.used }}</b>
      </div>
      <div class="stat is-main">
        <span class="stat-label">{{ t('approval.balanceRemaining') }}</span>
        <b class="stat-value">{{ balance.remaining }}</b>
      </div>
    </div>
    <p v-if="!balance.hire_date" class="hint">{{ t('approval.missingHireDate') }}</p>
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
  margin-bottom: 16px;
  padding: 16px 20px;
}
.stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 32px;
}
.year {
  font-size: 15px;
  font-weight: 700;
  margin-right: 8px;
}
.stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.stat-label {
  font-size: 12px;
  color: var(--erp-muted);
}
.stat-value {
  font-size: 20px;
  font-weight: 700;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}
.stat.is-main .stat-value {
  color: var(--erp-accent);
}
.hint {
  margin: 12px 0 0;
  padding: 8px 12px;
  border-radius: 8px;
  background: #fff6ea;
  color: #9a3412;
  font-size: 13px;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid var(--erp-border);
}
.actions :deep(.el-button + .el-button) {
  margin-left: 0;
}
</style>
