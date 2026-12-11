<template>
  <div class="page">
    <h2 class="page-title">{{ t('volume.title') }}<small class="page-sub">{{ t('pageSub.volume') }}</small></h2>
    <p class="muted disclaimer">{{ t('volume.disclaimer') }}</p>

    <section class="panel">
      <h3 class="section-title">{{ t('volume.guideTitle') }}</h3>
      <VolumePackDiagrams />
    </section>

    <section class="panel">
      <h3 class="section-title">{{ t('volume.weightTitle') }}</h3>
      <div class="calc-grid">
        <el-form label-position="top">
          <div class="field-row">
            <el-form-item :label="t('volume.shape')">
              <el-select v-model="weightForm.shape">
                <el-option :label="t('volume.box')" value="box" />
                <el-option :label="t('volume.cylinder')" value="cylinder" />
              </el-select>
            </el-form-item>
            <el-form-item :label="t('volume.unit')">
              <el-select v-model="weightForm.unit">
                <el-option :label="t('volume.cm')" value="cm" />
                <el-option :label="t('volume.inch')" value="inch" />
              </el-select>
            </el-form-item>
          </div>
          <div class="field-row three">
            <el-form-item :label="t('volume.length')">
              <el-input v-model="weightForm.length" inputmode="decimal" />
            </el-form-item>
            <el-form-item :label="t('volume.width')">
              <el-input v-model="weightForm.width" inputmode="decimal" />
            </el-form-item>
            <el-form-item :label="t('volume.height')">
              <el-input v-model="weightForm.height" inputmode="decimal" :disabled="weightForm.shape === 'cylinder'" />
            </el-form-item>
          </div>
          <el-form-item :label="t('volume.actualWeight')">
            <el-input v-model="weightForm.actualWeight" inputmode="decimal" />
          </el-form-item>
        </el-form>
        <div class="result-pane">
          <el-alert v-if="!weightResult.ok" :title="t(`volume.errors.${weightResult.code}`)" type="warning" show-icon :closable="false" />
          <template v-else>
            <div class="result-label">{{ t('volume.volumeWeight') }}</div>
            <div class="result-value">{{ weightResult.volumeWeightText }}</div>
            <div class="result-label">{{ t('volume.chargeable') }}</div>
            <div class="result-value">{{ weightResult.chargeableText || t('volume.actualEmpty') }}</div>
            <p v-if="weightResult.cylinder" class="muted">{{ t('volume.cylinderNote') }}</p>
          </template>
        </div>
      </div>
    </section>

    <section class="panel">
      <h3 class="section-title">{{ t('volume.cbmTitle') }}</h3>
      <div class="calc-grid">
        <el-form label-position="top">
          <div class="field-row">
            <el-form-item :label="t('volume.shape')">
              <el-select v-model="cbmForm.shape">
                <el-option :label="t('volume.box')" value="box" />
                <el-option :label="t('volume.cylinder')" value="cylinder" />
              </el-select>
            </el-form-item>
            <el-form-item :label="t('volume.unit')">
              <el-select v-model="cbmForm.unit">
                <el-option :label="t('volume.cm')" value="cm" />
                <el-option :label="t('volume.inch')" value="inch" />
              </el-select>
            </el-form-item>
          </div>
          <div class="field-row three">
            <el-form-item :label="t('volume.length')">
              <el-input v-model="cbmForm.length" inputmode="decimal" />
            </el-form-item>
            <el-form-item :label="t('volume.width')">
              <el-input v-model="cbmForm.width" inputmode="decimal" />
            </el-form-item>
            <el-form-item :label="t('volume.height')">
              <el-input v-model="cbmForm.height" inputmode="decimal" :disabled="cbmForm.shape === 'cylinder'" />
            </el-form-item>
          </div>
          <el-form-item :label="t('volume.quantity')">
            <el-input v-model="cbmForm.quantity" inputmode="numeric" />
          </el-form-item>
        </el-form>
        <div class="result-pane">
          <el-alert v-if="!cbmResult.ok" :title="t(`volume.errors.${cbmResult.code}`)" type="warning" show-icon :closable="false" />
          <template v-else>
            <div class="result-label">{{ t('volume.totalCbm') }}</div>
            <div class="result-value">{{ cbmResult.totalText }}</div>
            <div class="result-label">{{ t('volume.singleCbm') }}</div>
            <div class="result-value">{{ cbmResult.singleText }}</div>
            <p v-if="cbmResult.cylinder" class="muted">{{ t('volume.cylinderNote') }}</p>
          </template>
        </div>
      </div>
    </section>

    <section class="panel">
      <h3 class="section-title">{{ t('volume.containerTitle') }}</h3>
      <el-table :data="containers" class="container-table">
        <el-table-column prop="type" :label="t('volume.containerType')" min-width="120" />
        <el-table-column prop="size" :label="t('volume.containerSize')" min-width="180" />
        <el-table-column prop="cbm" :label="t('volume.containerVolume')" min-width="140" />
        <el-table-column prop="note" :label="t('volume.containerUsage')" min-width="240" />
      </el-table>
    </section>
  </div>
</template>

<script setup>
import { computed, reactive } from 'vue'
import { useI18n } from 'vue-i18n'
import VolumePackDiagrams from '@/components/VolumePackDiagrams.vue'
import { calcCbm, calcVolumeWeight } from '@/utils/volumeCalculator'

const { t } = useI18n()

const weightForm = reactive({
  shape: 'box',
  unit: 'cm',
  length: '60',
  width: '40',
  height: '50',
  actualWeight: '12',
})

const cbmForm = reactive({
  shape: 'box',
  unit: 'cm',
  length: '50',
  width: '40',
  height: '30',
  quantity: '100',
})

const weightResult = computed(() => calcVolumeWeight(weightForm))
const cbmResult = computed(() => calcCbm(cbmForm))

const containers = computed(() => [
  {
    type: t('volume.container20'),
    size: '5.8 × 2.3 × 2.3 m',
    cbm: '30.682 CBM',
    note: t('volume.containerNote'),
  },
  {
    type: t('volume.container40'),
    size: '12 × 2.3 × 2.3 m',
    cbm: '63.480 CBM',
    note: t('volume.containerNote'),
  },
])
</script>

<style scoped>
.disclaimer {
  margin: -8px 0 16px;
}
.panel {
  margin-bottom: 16px;
}
.section-title {
  margin: 0 0 12px;
  font-size: 16px;
  font-weight: 650;
}
.calc-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(220px, 0.8fr);
  gap: 20px;
  align-items: start;
}
.field-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.field-row :deep(.el-select) {
  width: 100%;
}
.field-row.three {
  grid-template-columns: 1fr 1fr 1fr;
}
.result-pane {
  background: var(--erp-level-soon-bg, #eff6ff);
  border-radius: 10px;
  padding: 16px;
}
.result-label {
  color: var(--erp-muted);
  font-size: 13px;
}
.result-value {
  margin: 4px 0 14px;
  font-size: 26px;
  font-weight: 650;
}
.container-table {
  width: 100%;
}
@media (max-width: 760px) {
  .calc-grid,
  .field-row,
  .field-row.three {
    grid-template-columns: 1fr;
  }
}
</style>
