<template>
  <button type="button" class="wx-history-btn" @click="open">
    <el-icon><Calendar /></el-icon>{{ t('dashboard.wxHistory') }}
  </button>

  <el-dialog v-model="visible" :title="t('dashboard.wxHistoryTitle')" width="380px" append-to-body>
    <div class="wx-picker-row">
      <el-date-picker
        v-model="picked"
        type="date"
        value-format="YYYY-MM-DD"
        :clearable="false"
        :disabled-date="disabledDate"
        class="wx-picker"
        @change="load"
      />
    </div>

    <div v-loading="loading" class="wx-card">
      <template v-if="day">
        <div class="wx-top">
          <WeatherIcon :code="day.weather_code" :label="day.weather_label || ''" :size="44" />
          <div>
            <div class="wx-label">{{ day.weather_label || '—' }}</div>
            <div class="muted wx-date">{{ day.date }}</div>
          </div>
        </div>
        <dl class="wx-grid">
          <div v-for="item in items" :key="item.key">
            <dt class="muted">{{ item.label }}</dt>
            <dd>{{ item.value }}</dd>
          </div>
        </dl>
      </template>
      <p v-else-if="!loading" class="muted wx-empty">{{ failed ? t('dashboard.wxLoadFailed') : t('dashboard.wxNoData') }}</p>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Calendar } from '@element-plus/icons-vue'
import { workspaceWeatherHistoryApi } from '@/api'
import WeatherIcon from './WeatherIcon.vue'

const { t } = useI18n()

const visible = ref(false)
const loading = ref(false)
const failed = ref(false)
const day = ref(null)
const firstDate = ref('')
const picked = ref('')

function iso(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function disabledDate(date) {
  const key = iso(date)
  return key > iso(new Date()) || (firstDate.value && key < firstDate.value)
}

const fmt = (v, unit, digits = 1) => (v == null ? '—' : `${Number(v).toFixed(digits)}${unit}`)

const items = computed(() => {
  const d = day.value || {}
  return [
    { key: 'max', label: t('dashboard.wxMax'), value: fmt(d.temp_max_c, '°C') },
    { key: 'min', label: t('dashboard.wxMin'), value: fmt(d.temp_min_c, '°C') },
    { key: 'mean', label: t('dashboard.wxMean'), value: fmt(d.temp_mean_c, '°C') },
    { key: 'rh', label: t('dashboard.wxHumidity'), value: fmt(d.humidity_mean_pct, '%', 0) },
    { key: 'rain', label: t('dashboard.wxRain'), value: fmt(d.precipitation_mm, ' mm') },
    { key: 'wind', label: t('dashboard.wxWind'), value: fmt(d.wind_max_kmh, ' km/h') },
    { key: 'gust', label: t('dashboard.wxGust'), value: fmt(d.wind_gust_max_kmh, ' km/h') },
  ]
})

async function load() {
  if (!picked.value) return
  loading.value = true
  failed.value = false
  try {
    const res = await workspaceWeatherHistoryApi({ date: picked.value })
    const data = res.data || {}
    firstDate.value = data.first_date || ''
    day.value = data.available ? data.day : null
  } catch {
    day.value = null
    failed.value = true
  } finally {
    loading.value = false
  }
}

function open() {
  visible.value = true
  if (!picked.value) {
    const yesterday = new Date()
    yesterday.setDate(yesterday.getDate() - 1)
    picked.value = iso(yesterday)
  }
  load()
}
</script>

<style scoped>
.wx-history-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px dashed #b9d8d0;
  background: #f3faf8;
  color: #0f5e54;
  font: inherit;
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
}
.wx-history-btn:hover {
  background: #e6f4f0;
}
.wx-picker-row {
  margin-bottom: 14px;
}
.wx-picker {
  width: 100%;
}
.wx-card {
  min-height: 150px;
}
.wx-top {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 14px;
}
.wx-label {
  font-size: 20px;
  font-weight: 800;
}
.wx-date {
  font-size: 12px;
  margin-top: 2px;
}
.wx-grid {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.wx-grid > div {
  border: 1px solid #e2e8e9;
  border-radius: 10px;
  padding: 9px 12px;
}
.wx-grid dt {
  font-size: 12px;
}
.wx-grid dd {
  margin: 4px 0 0;
  font-size: 17px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.wx-empty {
  margin: 30px 0;
  text-align: center;
  font-size: 13px;
}
</style>
