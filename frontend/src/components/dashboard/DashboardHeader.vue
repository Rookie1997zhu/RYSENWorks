<template>
  <div class="dash-head">
    <div class="dash-head-main">
      <h1 class="dash-title">{{ t('dashboard.title') }}</h1>
      <p v-if="!minimal" class="dash-sub muted">
        <span class="dash-sub-line" v-loading="weatherLoading">
          <span>{{ dateLabel }}</span>
          <span v-if="cityLabel"> · {{ cityLabel }}</span>
          <template v-if="weather.available">
            <span class="wx-now">
              <WeatherIcon :code="weather.weather_code" :label="weather.weather_label || ''" />
              {{ weather.weather_label }}
              <template v-if="weather.temperature_c != null">{{ Math.round(weather.temperature_c) }}°C</template>
            </span>
            <span v-if="rangeLabel" class="wx-range">{{ rangeLabel }}</span>
            <span v-for="(day, i) in weather.forecast || []" :key="day.date" class="wx-chip">
              {{ i === 0 ? t('dashboard.tomorrow') : t('dashboard.dayAfter') }}
              <WeatherIcon :code="day.weather_code" :label="day.weather_label || ''" />
              <b v-if="day.temperature_max_c != null">{{ Math.round(day.temperature_max_c) }}°C</b>
            </span>
          </template>
          <span v-else-if="!weatherLoading" class="wx-range">{{ t('dashboard.weatherUnavailable') }}</span>
          <WeatherHistoryDialog />
        </span>
      </p>
    </div>

    <div class="dash-head-side">
      <div v-if="!minimal" class="fx-card" v-loading="exchangeLoading">
        <template v-if="exchange.available">
          <div>
            <div class="fx-title">{{ t('dashboard.fxTitle') }}</div>
            <div class="fx-rate">
              <span>{{ t('dashboard.fxOne') }}</span>
              <b>{{ formatNumber(exchange.cny_to_krw) }}</b>
              <span>{{ t('dashboard.fxKrw') }}</span>
              <span v-if="exchange.change" class="fx-change" :class="exchange.change > 0 ? 'up' : 'down'">
                {{ exchange.change > 0 ? '▲' : '▼' }} {{ Math.abs(exchange.change).toFixed(2) }}
              </span>
            </div>
          </div>
          <div class="fx-side">
            <div>{{ t('dashboard.fxReverse', { v: formatNumber(exchange.krw1000_to_cny) }) }}</div>
            <div class="muted">
              {{ t('dashboard.fxDate', { date: shortDate(exchange.rate_date) }) }}
              <template v-if="exchange.stale">{{ t('dashboard.fxStale') }}</template>
            </div>
          </div>
        </template>
        <div v-else class="fx-empty">
          <div class="fx-title">{{ t('dashboard.fxTitle') }}</div>
          <div class="muted">{{ t('dashboard.fxUnavailable') }}</div>
        </div>
      </div>
      <el-button v-if="canCreate" type="primary" @click="emit('create')">
        <el-icon><Plus /></el-icon>
        {{ t('dashboard.newOrder') }}
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Plus } from '@element-plus/icons-vue'
import WeatherHistoryDialog from './WeatherHistoryDialog.vue'
import WeatherIcon from './WeatherIcon.vue'

const props = defineProps({
  weather: { type: Object, required: true },
  exchange: { type: Object, required: true },
  asOf: { type: String, default: '' },
  canCreate: { type: Boolean, default: false },
  // 客户账号：不显示天气和汇率（接口也不对客户开放）
  minimal: { type: Boolean, default: false },
  weatherLoading: { type: Boolean, default: false },
  exchangeLoading: { type: Boolean, default: false },
})
const emit = defineEmits(['create'])
const { t, locale } = useI18n()

const dateLabel = computed(() => {
  const iso = props.weather.as_of || props.asOf
  const day = iso ? new Date(`${iso}T00:00:00`) : new Date()
  return new Intl.DateTimeFormat(locale.value, {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    weekday: 'long',
  }).format(day)
})

const cityLabel = computed(() => {
  const city = props.weather.city
  if (!city) return ''
  return city === '东莞' ? t('dashboard.cityDongguan') : city
})

const rangeLabel = computed(() => {
  const { temp_min_c: lo, temp_max_c: hi, humidity_pct: rh } = props.weather
  const parts = []
  if (lo != null && hi != null) parts.push(`${Math.round(lo)}°C ~ ${Math.round(hi)}°C`)
  if (rh != null) parts.push(t('dashboard.humidity', { n: Math.round(rh) }))
  return parts.join(' · ')
})

function formatNumber(value) {
  return Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function shortDate(iso) {
  return iso ? String(iso).slice(5).replace('-', '/') : ''
}
</script>

<style scoped>
.dash-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 18px;
}
.dash-head-main {
  min-width: 0;
}
.dash-title {
  margin: 0 0 7px;
  font-size: 27px;
  font-weight: 820;
  letter-spacing: -0.6px;
}
.dash-sub {
  margin: 0;
  font-size: 14px;
}
.dash-sub-line {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.wx-now {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #1b2b32;
  font-weight: 700;
}
.wx-range {
  font-size: 12px;
}
.wx-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid #e2e8e9;
  font-size: 12px;
}
.wx-chip b {
  color: #1b2b32;
}
.dash-head-side {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.fx-card {
  display: flex;
  align-items: center;
  gap: 14px;
  min-height: 56px;
  padding: 9px 14px;
  border: 1px solid #d5e3e0;
  border-radius: 12px;
  background: #fff;
}
.fx-title {
  font-size: 12px;
  font-weight: 650;
  color: #5f7178;
}
.fx-rate {
  margin-top: 4px;
  display: flex;
  align-items: baseline;
  gap: 8px;
  white-space: nowrap;
  font-size: 13px;
}
.fx-rate b {
  font-size: 20px;
  color: #0f5e54;
  font-variant-numeric: tabular-nums;
}
.fx-change {
  font-size: 12px;
  font-weight: 700;
}
.fx-change.up {
  color: #a52e41;
}
.fx-change.down {
  color: #136a52;
}
.fx-side {
  border-left: 1px solid #e2e8e9;
  padding-left: 14px;
  font-size: 12px;
  line-height: 1.7;
  white-space: nowrap;
}
.fx-empty {
  font-size: 13px;
}
</style>
