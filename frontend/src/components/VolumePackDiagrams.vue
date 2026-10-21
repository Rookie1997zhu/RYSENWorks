<template>
  <div class="guide">
    <div class="formula">
      <p class="formula-title">{{ t('volume.formulaTitle') }}</p>
      <p class="formula-text">{{ t('volume.formulaText') }}</p>
    </div>
    <div class="cards">
      <figure class="card">
        <figcaption>
          <span class="tag">{{ t('volume.shape') }}</span>
          <span>{{ t('volume.box') }}</span>
        </figcaption>
        <svg viewBox="0 0 420 280" role="img" :aria-label="t('volume.box')">
          <defs>
            <marker :id="markerId" markerWidth="7" markerHeight="7" refX="3.5" refY="3.5" orient="auto-start-reverse">
              <path d="M0,0 L7,3.5 L0,7 Z" fill="#3d4f63" />
            </marker>
          </defs>
          <polygon points="118,96 196,62 286,96 208,130" fill="#e7c48a" />
          <polygon points="118,96 208,130 208,214 118,180" fill="#d9a45d" />
          <polygon points="208,130 286,96 286,180 208,214" fill="#c48945" />
          <polygon points="176,86 196,76 208,112 188,122" fill="#f4e4c4" />
          <path d="M154,156 v22 M149,163 l5,-9 5,9" fill="none" stroke="#8a5a2b" stroke-width="1.6" />
          <path d="M172,156 v22 M167,163 l5,-9 5,9" fill="none" stroke="#8a5a2b" stroke-width="1.6" />
          <line x1="104" y1="196" x2="188" y2="230" stroke="#3d4f63" stroke-width="1.5" :marker-start="`url(#${markerId})`" :marker-end="`url(#${markerId})`" />
          <line x1="228" y1="230" x2="312" y2="196" stroke="#3d4f63" stroke-width="1.5" :marker-start="`url(#${markerId})`" :marker-end="`url(#${markerId})`" />
          <line x1="312" y1="96" x2="312" y2="180" stroke="#3d4f63" stroke-width="1.5" :marker-start="`url(#${markerId})`" :marker-end="`url(#${markerId})`" />
          <text x="118" y="258" class="dim">{{ t('volume.diagramWidth') }}</text>
          <text x="246" y="258" class="dim">{{ t('volume.diagramLength') }}</text>
          <text x="322" y="146" class="dim">{{ t('volume.diagramHeight') }}</text>
        </svg>
      </figure>
      <figure class="card">
        <figcaption>
          <span class="tag">{{ t('volume.shape') }}</span>
          <span>{{ t('volume.cylinder') }}</span>
        </figcaption>
        <svg viewBox="0 0 420 280" role="img" :aria-label="t('volume.cylinder')">
          <defs>
            <marker :id="cylinderMarkerId" markerWidth="7" markerHeight="7" refX="3.5" refY="3.5" orient="auto-start-reverse">
              <path d="M0,0 L7,3.5 L0,7 Z" fill="#3d4f63" />
            </marker>
          </defs>
          <rect x="132" y="78" width="168" height="104" fill="#e2b56b" />
          <ellipse cx="300" cy="130" rx="34" ry="52" fill="#c9954e" />
          <ellipse cx="132" cy="130" rx="34" ry="52" fill="#d7a25a" />
          <ellipse cx="132" cy="130" rx="20" ry="36" fill="#f3ddb4" />
          <line x1="132" y1="214" x2="300" y2="214" stroke="#3d4f63" stroke-width="1.5" :marker-start="`url(#${cylinderMarkerId})`" :marker-end="`url(#${cylinderMarkerId})`" />
          <line x1="352" y1="78" x2="352" y2="182" stroke="#3d4f63" stroke-width="1.5" :marker-start="`url(#${cylinderMarkerId})`" :marker-end="`url(#${cylinderMarkerId})`" />
          <text x="186" y="248" class="dim">{{ t('volume.diagramLength') }}</text>
          <text x="364" y="136" class="dim">{{ t('volume.diagramDiameter') }}</text>
        </svg>
      </figure>
    </div>
  </div>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const markerId = 'volume-box-arrow'
const cylinderMarkerId = 'volume-cylinder-arrow'
</script>

<style scoped>
.guide {
  margin-bottom: 16px;
}
.formula {
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  padding: 16px 12px;
  text-align: center;
  margin-bottom: 16px;
}
.formula-title,
.formula-text {
  margin: 0;
  color: #1d4f91;
  font-weight: 650;
}
.formula-text {
  margin-top: 6px;
}
.cards {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.card {
  margin: 0;
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  padding: 12px 12px 4px;
}
figcaption {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 650;
}
.tag {
  background: #243246;
  color: #fff;
  border-radius: 2px;
  padding: 2px 8px;
  font-size: 13px;
  font-weight: 650;
}
svg {
  width: 100%;
  height: auto;
  display: block;
}
.dim {
  fill: #3d4f63;
  font-size: 14px;
  font-family: inherit;
}
@media (max-width: 760px) {
  .cards {
    grid-template-columns: 1fr;
  }
}
</style>
