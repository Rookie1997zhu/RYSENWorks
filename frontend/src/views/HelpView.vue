<template>
  <div class="page help-page">
    <h2 class="page-title">{{ t('help.title') }}<small class="page-sub">{{ t('pageSub.help') }}</small></h2>

    <div class="help-layout">
      <aside class="help-toc panel" aria-label="toc">
        <p class="toc-title">{{ t('help.toc') }}</p>
        <nav class="toc-nav">
          <button
            v-for="section in sections"
            :key="`toc-${section.key}`"
            type="button"
            class="toc-link"
            :class="{ active: activeKey === section.key }"
            @click="scrollToSection(section.key)"
          >
            {{ t(`help.${section.key}.title`) }}
          </button>
        </nav>
      </aside>

      <div class="panel help-panel">
        <p class="lead">{{ t('help.intro') }}</p>

        <section
          v-for="section in sections"
          :id="`help-${section.key}`"
          :key="section.key"
          :ref="(el) => setSectionRef(section.key, el)"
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
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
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

const activeKey = ref(sections[0].key)
const sectionEls = new Map()
let observer = null

function setSectionRef(key, el) {
  if (el) sectionEls.set(key, el)
  else sectionEls.delete(key)
}

function listItems(sectionKey, field) {
  const value = tm(`help.${sectionKey}.${field}`)
  return Array.isArray(value) ? value : []
}

function sectionBody(sectionKey) {
  const value = tm(`help.${sectionKey}.body`)
  return typeof value === 'string' && value.trim() ? value : ''
}

function scrollToSection(key) {
  activeKey.value = key
  const el = sectionEls.get(key) || document.getElementById(`help-${key}`)
  if (!el) return
  el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function setupObserver() {
  observer?.disconnect()
  observer = new IntersectionObserver(
    (entries) => {
      const visible = entries
        .filter((e) => e.isIntersecting)
        .sort((a, b) => b.intersectionRatio - a.intersectionRatio)
      if (visible[0]?.target?.id) {
        activeKey.value = visible[0].target.id.replace(/^help-/, '')
      }
    },
    { rootMargin: '-20% 0px -55% 0px', threshold: [0.1, 0.35, 0.6] },
  )
  sectionEls.forEach((el) => observer.observe(el))
}

onMounted(async () => {
  await nextTick()
  setupObserver()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
})
</script>

<style scoped>
.help-layout {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.help-toc {
  position: sticky;
  top: 72px;
  padding: 14px 12px;
  max-height: calc(100vh - 96px);
  overflow-y: auto;
}

.toc-title {
  margin: 0 0 10px;
  padding: 0 8px;
  font-size: 13px;
  font-weight: 650;
  color: var(--erp-muted);
  letter-spacing: 0.02em;
}

.toc-nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.toc-link {
  display: block;
  width: 100%;
  border: 0;
  background: transparent;
  text-align: left;
  padding: 8px 10px;
  border-radius: 8px;
  font: inherit;
  font-size: 13px;
  line-height: 1.4;
  color: var(--erp-ink);
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}

.toc-link:hover {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
}

.toc-link.active {
  background: var(--erp-accent-soft);
  color: var(--erp-accent);
  font-weight: 600;
}

.help-panel {
  min-width: 0;
  max-width: 820px;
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

@media (max-width: 900px) {
  .help-layout {
    grid-template-columns: 1fr;
  }

  .help-toc {
    position: sticky;
    top: 56px;
    z-index: 5;
    max-height: none;
    overflow: visible;
    padding: 12px;
  }

  .toc-title {
    margin-bottom: 8px;
  }

  .toc-nav {
    flex-direction: row;
    flex-wrap: nowrap;
    gap: 6px;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    padding-bottom: 2px;
  }

  .toc-link {
    flex: 0 0 auto;
    white-space: nowrap;
    padding: 7px 12px;
    background: var(--erp-bg, #f3f5f7);
    border: 1px solid var(--erp-border);
  }

  .toc-link.active {
    border-color: transparent;
  }
}
</style>
