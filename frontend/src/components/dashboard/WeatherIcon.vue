<template>
  <svg
    role="img"
    :aria-label="label"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    class="weather-icon"
  >
    <template v-if="kind === 'sun'">
      <circle cx="12" cy="12" r="4.2" fill="#f6c453" stroke="#e0a23a" />
      <path
        d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4M5.3 5.3l1.7 1.7M17 17l1.7 1.7M5.3 18.7L7 17M17 7l1.7-1.7"
        stroke="#e0a23a"
      />
    </template>
    <template v-else>
      <path
        :d="kind === 'cloud' ? 'M7 18h10a4 4 0 0 0 .6-7.95A5.5 5.5 0 0 0 7 9.2 4.4 4.4 0 0 0 7 18z' : 'M7 15h10a4 4 0 0 0 .6-7.95A5.5 5.5 0 0 0 7 6.2 4.4 4.4 0 0 0 7 15z'"
        fill="#dfe7ea"
        stroke="#7d9299"
      />
      <path v-if="kind === 'rain'" d="M9 18l-1 3M13 18l-1 3M17 18l-1 3" stroke="#2a6fa8" />
      <path v-else-if="kind === 'snow'" d="M9 19h.01M13 19h.01M17 19h.01M11 21h.01M15 21h.01" stroke="#2a6fa8" />
      <path v-else-if="kind === 'storm'" d="M12 15l-2 3h3l-2 3" stroke="#e0a23a" />
    </template>
  </svg>
</template>

<script setup>
import { computed } from 'vue'

// WMO 天气码 → 图标种类（对应 backend/apps/workspace/weather.py 的码表）
const props = defineProps({
  code: { type: Number, default: null },
  label: { type: String, default: '' },
  size: { type: Number, default: 20 },
})

const kind = computed(() => {
  const c = props.code
  if (c === 0 || c === 1) return 'sun'
  if (c == null) return 'cloud'
  if (c >= 95) return 'storm'
  if (c >= 71 && c <= 77) return 'snow'
  if ((c >= 51 && c <= 67) || (c >= 80 && c <= 82)) return 'rain'
  return 'cloud'
})
</script>

<style scoped>
.weather-icon {
  flex: none;
}
</style>
