<template>
  <div class="page help-page">
    <h2 class="page-title">{{ t('help.title') }}<small class="page-sub">{{ t('pageSub.help') }}</small></h2>

    <nav class="module-grid" :aria-label="t('help.toc')">
      <button
        v-for="section in sections"
        :key="`toc-${section.key}`"
        type="button"
        class="panel module-card"
        @click="scrollToSection(section.key)"
      >
        <strong>{{ t(`help.${section.key}.title`) }}</strong>
        <span class="muted">{{ sectionSummary(section) }}</span>
      </button>
    </nav>

      <div class="panel help-panel">
        <p class="lead">{{ t('help.intro') }}</p>

        <section
          v-for="section in sections"
          :id="`help-${section.key}`"
          :key="section.key"
          class="help-section"
        >
          <h3>{{ t(`help.${section.key}.title`) }}</h3>
          <p v-if="sectionBody(section.key)">{{ sectionBody(section.key) }}</p>
          <ul v-if="section.bullets">
            <li v-for="(item, idx) in listItems(section.key, 'bullets')" :key="`${section.key}-b-${idx}`">
              {{ item }}
            </li>
          </ul>
          <ol v-if="section.steps">
            <li v-for="(item, idx) in listItems(section.key, 'steps')" :key="`${section.key}-s-${idx}`">
              {{ item }}
            </li>
          </ol>
          <div v-if="section.groups" class="role-groups">
            <div
              v-for="(group, gi) in listItems(section.key, 'groups')"
              :key="`${section.key}-g-${gi}`"
              class="role-group"
            >
              <h4>{{ group.name }}</h4>
              <p class="role-label">{{ t('help.canDo') }}</p>
              <ul>
                <li v-for="(item, idx) in group.can || []" :key="`${section.key}-g-${gi}-c-${idx}`">
                  {{ item }}
                </li>
              </ul>
              <p class="role-label">{{ t('help.cannotDo') }}</p>
              <ul>
                <li v-for="(item, idx) in group.cannot || []" :key="`${section.key}-g-${gi}-n-${idx}`">
                  {{ item }}
                </li>
              </ul>
            </div>
          </div>
          <p v-if="section.tip" class="muted tip">{{ t(`help.${section.key}.tip`) }}</p>
        </section>
      </div>
  </div>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const { t, tm } = useI18n()

const sections = [
  { key: 'about', bullets: true },
  { key: 'login', steps: true },
  { key: 'roles', groups: true, tip: true },
  { key: 'customers', bullets: true, tip: true },
  { key: 'orders', steps: true, tip: true },
  { key: 'schedule', steps: true, tip: true },
  { key: 'inventory', bullets: true },
  { key: 'notifications', steps: true },
  { key: 'users', bullets: true, tip: true },
  { key: 'mobile', steps: true },
]

function listItems(sectionKey, field) {
  const value = tm(`help.${sectionKey}.${field}`)
  return Array.isArray(value) ? value : []
}

function sectionBody(sectionKey) {
  const value = tm(`help.${sectionKey}.body`)
  return typeof value === 'string' && value.trim() ? value : ''
}

// 卡片上的一行摘要：取该节已有内容的第一条
function sectionSummary(section) {
  const body = sectionBody(section.key)
  if (body) return body
  if (section.groups) return listItems(section.key, 'groups').map((group) => group.name).join(' · ')
  return listItems(section.key, section.steps ? 'steps' : 'bullets')[0] || ''
}

function scrollToSection(key) {
  document.getElementById(`help-${key}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<style scoped>
.module-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}

.module-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 16px 18px;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.module-card:hover {
  border-color: var(--erp-accent);
}

.module-card strong {
  font-size: 15px;
  color: var(--erp-ink);
}

.module-card span {
  display: -webkit-box;
  overflow: hidden;
  font-size: 13px;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.help-panel {
  min-width: 0;
}

.lead {
  margin: 0 0 20px;
  font-size: 15px;
  line-height: 1.6;
  color: var(--erp-ink);
}

.help-section {
  margin-bottom: 22px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--erp-border);
  scroll-margin-top: 80px;
}

.help-section:last-child {
  margin-bottom: 0;
  padding-bottom: 0;
  border-bottom: none;
}

.help-section h3 {
  margin: 0 0 8px;
  font-size: 17px;
  font-weight: 600;
}

.help-section p {
  margin: 0 0 8px;
  line-height: 1.65;
}

.help-section ul,
.help-section ol {
  margin: 0 0 8px;
  padding-left: 1.35em;
  line-height: 1.7;
}

.help-section li + li {
  margin-top: 4px;
}

.role-groups {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-bottom: 8px;
}

.role-group h4 {
  margin: 0 0 6px;
  font-size: 15px;
  font-weight: 600;
  color: var(--erp-ink);
}

.role-label {
  margin: 8px 0 4px !important;
  font-size: 13px;
  font-weight: 600;
  color: var(--erp-muted);
}

.role-group ul {
  margin-bottom: 0;
}

.tip {
  margin-top: 6px;
  font-size: 13px;
}
</style>
