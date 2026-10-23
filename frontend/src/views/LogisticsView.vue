<template>
  <div class="logistics">
    <nav class="rail" :aria-label="t('nav.logistics')">
      <router-link to="/logistics/pallet">{{ t('nav.pallet') }}</router-link>
      <router-link to="/logistics/volume">{{ t('nav.volume') }}</router-link>
    </nav>
    <div class="work">
      <router-view />
    </div>
  </div>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<style scoped>
.logistics {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  align-items: start;
}
.rail {
  position: sticky;
  top: 61px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: calc(100vh - 61px);
  padding: 20px 16px;
  border-right: 1px solid var(--erp-border);
  background: var(--erp-panel);
}
.rail a {
  padding: 10px 12px;
  border-radius: 8px;
  color: var(--erp-muted);
}
.rail a.router-link-active {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  font-weight: 600;
}
.work {
  min-width: 0;
}
@media (max-width: 980px) {
  .logistics {
    grid-template-columns: 1fr;
  }
  .rail {
    position: static;
    min-height: 0;
    flex-direction: row;
    padding: 12px;
    border-right: 0;
    border-bottom: 1px solid var(--erp-border);
  }
  .rail a {
    flex: 1;
    text-align: center;
  }
}
</style>
