<template>
  <div class="logistics page">
    <h2 class="page-title">
      {{ t('nav.logistics') }}<small class="page-sub">{{ t(`${section}.disclaimer`) }}</small>
    </h2>
    <nav class="panel tabs" :aria-label="t('nav.logistics')">
      <router-link to="/logistics/pallet">{{ t('nav.pallet') }}</router-link>
      <router-link to="/logistics/volume">{{ t('nav.volume') }}</router-link>
    </nav>
    <router-view />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

const { t } = useI18n()
const route = useRoute()
const section = computed(() => (route.path.endsWith('/volume') ? 'volume' : 'pallet'))
</script>

<style scoped>
.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: 16px;
  padding: 10px 12px;
}
.tabs a {
  padding: 8px 14px;
  border-radius: 7px;
  color: var(--erp-muted);
  font-weight: 700;
}
.tabs a.router-link-active {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
}
</style>
