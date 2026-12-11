<template>
  <div class="page">
    <h2 class="page-title">{{ t('pallet.title') }}<small class="page-sub">{{ t('pageSub.pallet') }}</small></h2>
    <p class="muted disclaimer">{{ t('pallet.disclaimer') }}</p>

    <div class="workspace">
      <section class="inputs">
        <section class="panel">
          <h3 class="section-title">{{ t('pallet.modeTitle') }}</h3>
          <el-radio-group v-model="mode">
            <el-radio-button value="single">{{ t('pallet.single') }}</el-radio-button>
            <el-radio-button value="mixed">{{ t('pallet.mixed') }}</el-radio-button>
          </el-radio-group>
          <p class="muted hint">{{ mode === 'single' ? t('pallet.singleHint') : t('pallet.mixedHint') }}</p>
        </section>

        <section class="panel">
          <h3 class="section-title">{{ t('pallet.palletTitle') }}</h3>
          <div class="field-row three">
            <label>{{ t('pallet.length') }}<el-input-number v-model="config.l" :min="1" :step="10" controls-position="right" /></label>
            <label>{{ t('pallet.width') }}<el-input-number v-model="config.w" :min="1" :step="10" controls-position="right" /></label>
            <label>{{ t('pallet.boardHeight') }}<el-input-number v-model="config.h" :min="0" :step="10" controls-position="right" /></label>
          </div>
          <div class="field-row">
            <label>{{ t('pallet.maxHeight') }}<el-input-number v-model="config.maxHeight" :min="1" :step="10" controls-position="right" /></label>
            <label>{{ t('pallet.maxWeight') }}<el-input-number v-model="config.maxWeight" :min="1" :step="10" controls-position="right" /></label>
          </div>
          <div class="field-row">
            <label>{{ t('pallet.palletKg') }}<el-input-number v-model="config.palletKg" :min="0" :step="1" controls-position="right" /></label>
            <p class="muted hint">{{ t('pallet.limitNote') }}</p>
          </div>
        </section>

        <section class="panel">
          <div class="section-row">
            <h3 class="section-title">{{ t('pallet.cartonsTitle') }}</h3>
            <el-button v-if="mode === 'mixed'" text type="primary" @click="addCarton">{{ t('pallet.addCarton') }}</el-button>
          </div>
          <article v-for="(carton, index) in visibleCartons" :key="carton.id" class="carton">
            <div class="carton-top">
              <span class="swatch" :style="{ background: carton.color }" />
              <el-input v-model="carton.name" />
              <el-button v-if="mode === 'mixed' && cartons.length > 1" text type="danger" @click="removeCarton(index)">
                {{ t('pallet.remove') }}
              </el-button>
            </div>
            <div class="field-row three">
              <label>{{ t('pallet.cartonLength') }}<el-input-number v-model="carton.l" :min="1" controls-position="right" /></label>
              <label>{{ t('pallet.cartonWidth') }}<el-input-number v-model="carton.w" :min="1" controls-position="right" /></label>
              <label>{{ t('pallet.cartonHeight') }}<el-input-number v-model="carton.h" :min="1" controls-position="right" /></label>
            </div>
            <div class="field-row">
              <label>{{ t('pallet.qty') }}<el-input-number v-model="carton.qty" :min="0" controls-position="right" /></label>
              <label>{{ t('pallet.kg') }}<el-input-number v-model="carton.kg" :min="0" :step="0.1" controls-position="right" /></label>
            </div>
            <el-checkbox v-model="carton.stackable">{{ t('pallet.stackable') }}</el-checkbox>
          </article>
        </section>

        <div class="actions">
          <el-button @click="reset">{{ t('pallet.reset') }}</el-button>
          <el-button @click="download">{{ t('pallet.export') }}</el-button>
          <el-button type="primary" @click="calculate">
            {{ t('pallet.calculate') }}
            <span v-if="hasChanged">{{ t('pallet.dirty') }}</span>
          </el-button>
        </div>
      </section>

      <section class="results">
        <div class="stats">
          <div class="stat">
            <span>{{ t('pallet.palletCount') }}</span>
            <strong>{{ result.pallets.length }} <small>PLT</small></strong>
          </div>
          <div class="stat">
            <span>{{ t('pallet.packed') }}</span>
            <strong>{{ result.packedBoxes }} <small>/ {{ result.totalBoxes }} CTN</small></strong>
            <p>{{ result.unplaced.length ? t('pallet.hasUnplaced') : t('pallet.allPacked') }}</p>
          </div>
          <div class="stat">
            <span>{{ t('pallet.utilization') }}</span>
            <strong>{{ spaceUse.toFixed(1) }}<small>%</small></strong>
          </div>
          <div class="stat">
            <span>{{ t('pallet.volume') }}</span>
            <strong>{{ result.volume.toFixed(3) }} <small>m³</small></strong>
          </div>
        </div>

        <section class="panel">
          <div class="section-row">
            <h3 class="section-title">{{ t('pallet.previewTitle') }}</h3>
            <el-radio-group v-model="viewMode" size="small">
              <el-radio-button value="2d">{{ t('pallet.view2d') }}</el-radio-button>
              <el-radio-button value="3d" :disabled="webglBlocked">{{ t('pallet.view3d') }}</el-radio-button>
            </el-radio-group>
          </div>
          <div class="toolbar">
            <el-button :disabled="active === 0" @click="shiftPallet(-1)">{{ t('pallet.prev') }}</el-button>
            <b>{{ t('pallet.palletIndex', { current: result.pallets.length ? active + 1 : 0, total: result.pallets.length }) }}</b>
            <el-button :disabled="active >= result.pallets.length - 1" @click="shiftPallet(1)">{{ t('pallet.next') }}</el-button>
            <el-select v-model="level" class="level">
              <el-option :label="t('pallet.allLayers')" :value="-1" />
              <el-option
                v-for="(height, index) in layers"
                :key="height"
                :label="t('pallet.layer', { index: index + 1, height })"
                :value="height"
              />
            </el-select>
          </div>

          <el-empty v-if="!selected" :description="t('pallet.empty')" />
          <div v-else-if="viewMode === '2d'" class="board-wrap">
            <div class="board" :style="{ aspectRatio: `${config.l} / ${config.w}` }">
              <div
                v-for="(box, index) in shown"
                :key="`${box.id}-${index}`"
                class="box"
                :style="boxStyle(box)"
                :title="t('pallet.boxTitle', box)"
              >
                <span>{{ box.name }}</span>
              </div>
            </div>
            <p class="muted">{{ t('pallet.dimension', { l: config.l, w: config.w, view: t('pallet.view2d') }) }}</p>
          </div>
          <PalletScene3D
            v-else
            :boxes="selected.boxes"
            :config="config"
            :selected-level="level"
            @webgl-unavailable="onWebglUnavailable"
          />

          <div v-if="selected" class="details">
            <h3>{{ t('pallet.detailTitle') }}</h3>
            <p><span>{{ t('pallet.boxCount') }}</span><b>{{ selected.boxes.length }}</b></p>
            <p><span>{{ t('pallet.weight') }}</span><b>{{ selected.weight.toFixed(1) }} kg</b></p>
            <p><span>{{ t('pallet.usedHeight') }}</span><b>{{ selected.usedHeight }} mm</b></p>
            <p><span>{{ t('pallet.layerCount') }}</span><b>{{ layers.length }}</b></p>
            <h3>{{ t('pallet.legend') }}</h3>
            <p v-for="carton in cartons" :key="carton.id" class="legend">
              <i :style="{ background: carton.color }" />
              <span>{{ carton.name }}</span>
              <b>{{ selected.boxes.filter((box) => box.id === carton.id).length }}</b>
            </p>
          </div>
        </section>

        <el-alert
          v-for="code in result.warnings"
          :key="code"
          :title="t(`pallet.warnings.${code}`)"
          :type="code === 'reviewRequired' ? 'info' : 'warning'"
          show-icon
          :closable="false"
        />
        <el-alert
          v-if="result.unplaced.length"
          :title="t('pallet.unplaced', { items: result.unplaced.map((item) => `${item.name} ${item.qty}`).join('、') })"
          type="error"
          show-icon
          :closable="false"
        />
        <el-alert v-if="hasChanged" :title="t('pallet.pending')" type="warning" show-icon :closable="false" />
        <el-alert v-if="webglNotice" :title="t('pallet.webglFallback')" type="warning" show-icon :closable="false" />
        <p v-if="computedAt" class="muted computed-meta">
          <span v-if="result.attempts">{{ t('pallet.searchSummary', { attempts: result.attempts, strategy: t(`pallet.strategies.${result.strategy}`) }) }}</span>
          <span>{{ t('pallet.computedAt', { time: computedAt }) }}</span>
        </p>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import PalletScene3D from '@/components/PalletScene3D.vue'
import { layerHeights, pack, utilization } from '@/utils/palletPacking'

const { t } = useI18n()
const palette = ['#5385dc', '#33ad99', '#eead61', '#ad85e9', '#e9778e', '#6ba7bd']

function sampleCartons() {
  return [
    { id: 1, name: t('pallet.samples.a'), l: 400, w: 300, h: 250, qty: 30, kg: 8, color: palette[0], stackable: true },
    { id: 2, name: t('pallet.samples.b'), l: 300, w: 250, h: 200, qty: 40, kg: 5, color: palette[1], stackable: true },
    { id: 3, name: t('pallet.samples.c'), l: 500, w: 400, h: 300, qty: 15, kg: 12, color: palette[2], stackable: true },
  ]
}

function sampleConfig() {
  return { l: 1200, w: 1000, h: 150, maxHeight: 1600, maxWeight: 1000, palletKg: 20 }
}

const config = reactive(sampleConfig())
const cartons = ref(sampleCartons())
const mode = ref('mixed')
const viewMode = ref('3d')
const result = ref(pack({ ...config }, cartons.value.map((item) => ({ ...item }))))
const active = ref(0)
const level = ref(-1)
const hasChanged = ref(false)
const computedAt = ref('')
const webglBlocked = ref(false)
const webglNotice = ref(false)

const visibleCartons = computed(() => (mode.value === 'single' ? cartons.value.slice(0, 1) : cartons.value))
const selected = computed(() => result.value.pallets[active.value])
const layers = computed(() => layerHeights(selected.value))
const shown = computed(() => selected.value?.boxes.filter((box) => level.value === -1 || box.z === level.value) || [])
const spaceUse = computed(() => utilization(config, result.value.pallets))

watch([config, cartons, mode], () => {
  hasChanged.value = true
}, { deep: true })

function calculate() {
  const inputs = mode.value === 'single' ? cartons.value.slice(0, 1) : cartons.value
  result.value = pack({ ...config }, inputs.map((item) => ({ ...item })))
  active.value = 0
  level.value = -1
  hasChanged.value = false
  computedAt.value = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  // 输入变更的侦听在渲染前才执行，重置和计算都要在那之后再清掉「有修改」。
  nextTick(() => {
    hasChanged.value = false
  })
}

function addCarton() {
  cartons.value.push({
    id: Date.now(),
    name: t('pallet.newCarton', { index: cartons.value.length + 1 }),
    l: 400,
    w: 300,
    h: 200,
    qty: 10,
    kg: 5,
    color: palette[cartons.value.length % palette.length],
    stackable: true,
  })
}

function removeCarton(index) {
  cartons.value.splice(index, 1)
}

function reset() {
  Object.assign(config, sampleConfig())
  cartons.value = sampleCartons()
  mode.value = 'mixed'
  calculate()
}

function download() {
  const payload = { version: '1.0', config: { ...config }, cartons: cartons.value, result: result.value }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = 'rysen-pallet-plan.json'
  link.click()
  URL.revokeObjectURL(link.href)
}

function shiftPallet(step) {
  active.value = Math.min(result.value.pallets.length - 1, Math.max(0, active.value + step))
  level.value = -1
}

function boxStyle(box) {
  return {
    left: `${(box.x / config.l) * 100}%`,
    top: `${(box.y / config.w) * 100}%`,
    width: `${(box.l / config.l) * 100}%`,
    height: `${(box.w / config.w) * 100}%`,
    background: box.color,
  }
}

function onWebglUnavailable() {
  webglBlocked.value = true
  webglNotice.value = true
  viewMode.value = '2d'
}

calculate()
</script>

<style scoped>
.disclaimer {
  margin: -8px 0 16px;
}
.workspace {
  display: grid;
  grid-template-columns: minmax(320px, 0.9fr) minmax(0, 1.3fr);
  gap: 16px;
  align-items: start;
}
.panel {
  margin-bottom: 16px;
}
.section-title {
  margin: 0;
  font-size: 16px;
  font-weight: 650;
}
.section-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.hint {
  margin: 8px 0 0;
}
.field-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 12px;
}
.field-row.three {
  grid-template-columns: 1fr 1fr 1fr;
}
.field-row label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  color: var(--erp-muted);
}
.field-row :deep(.el-input-number) {
  width: 100%;
}
.carton {
  border-top: 1px solid var(--erp-border, #e5e7eb);
  margin-top: 12px;
  padding-top: 12px;
}
.carton-top,
.legend,
.toolbar,
.actions,
.details p {
  display: flex;
  align-items: center;
  gap: 8px;
}
.swatch,
.legend i {
  width: 14px;
  height: 14px;
  border-radius: 4px;
  flex: none;
}
.carton-top .el-input {
  flex: 1;
}
.actions {
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.stats {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-bottom: 16px;
}
.stat {
  background: var(--erp-level-soon-bg, #eff6ff);
  border-radius: 10px;
  padding: 14px;
}
.stat span,
.details span {
  color: var(--erp-muted);
  font-size: 13px;
}
.stat strong {
  display: block;
  margin-top: 4px;
  font-size: 24px;
}
.stat p,
.details p {
  margin: 6px 0 0;
}
.toolbar {
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.level {
  width: 220px;
}
.board-wrap {
  background: #f3f7fd;
  border-radius: 10px;
  padding: 16px;
}
.board {
  position: relative;
  width: 100%;
  background:
    linear-gradient(#d7e3f4 1px, transparent 1px),
    linear-gradient(90deg, #d7e3f4 1px, transparent 1px),
    #efe4d2;
  background-size: 10% 10%, 10% 10%, auto;
  border: 8px solid #c89c6a;
}
.box {
  position: absolute;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.7);
  color: #fff;
  font-size: 12px;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
}
.box span {
  padding: 2px;
  text-align: center;
}
.details {
  margin-top: 16px;
}
.details h3 {
  margin: 12px 0 8px;
  font-size: 15px;
}
.details p {
  justify-content: space-between;
}
.legend {
  justify-content: flex-start;
  margin-top: 6px;
}
.legend span {
  flex: 1;
}
.el-alert {
  margin-top: 10px;
}
.computed-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
@media (max-width: 980px) {
  .workspace,
  .stats,
  .field-row,
  .field-row.three {
    grid-template-columns: 1fr;
  }
}
</style>
