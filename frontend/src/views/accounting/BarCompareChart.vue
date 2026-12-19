<template>
  <figure class="chart">
    <figcaption>
      <strong>{{ title }}</strong>
      <span class="legend"><i class="now" />{{ currentLabel }} <i class="prev" />{{ previousLabel }}</span>
    </figcaption>
    <div class="scroll">
      <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" role="img" :aria-label="title">
        <g v-for="(label, i) in labels" :key="label">
          <path v-for="bar in barsOf(i)" :key="bar.kind" :d="bar.d" :class="bar.kind" />
          <text :x="SLOT * i + SLOT / 2" :y="HEIGHT - 4" text-anchor="middle">{{ label }}</text>
          <rect :x="SLOT * i" y="0" :width="SLOT" :height="HEIGHT" class="hit">
            <title>{{ label }} · {{ currentLabel }} {{ formatMoney(current[i]) }} · {{ previousLabel }} {{ formatMoney(previous[i]) }}</title>
          </rect>
        </g>
        <line x1="0" :x2="WIDTH" :y1="scale.zero" :y2="scale.zero" />
      </svg>
    </div>
  </figure>
</template>

<script setup>
import { computed } from 'vue'
import { formatMoney } from './money'

const props = defineProps({
  title: { type: String, required: true },
  labels: { type: Array, required: true },
  current: { type: Array, required: true },
  previous: { type: Array, required: true },
  currentLabel: { type: String, required: true },
  previousLabel: { type: String, required: true },
})

const SLOT = 44
const WIDTH = SLOT * 12
const HEIGHT = 200
const TOP = 6
const PLOT = 170
const BAR = 14

const scale = computed(() => {
  const values = [...props.current, ...props.previous].map(Number)
  const max = Math.max(0, ...values)
  const min = Math.min(0, ...values)
  const unit = PLOT / (max - min || 1)
  return { unit, zero: TOP + max * unit }
})

// 柱子从零线出发，只有数据端是圆角
function path(x, value) {
  const height = Math.abs(value) * scale.value.unit
  if (!height) return ''
  const r = Math.min(4, height, BAR / 2)
  const dir = value >= 0 ? -1 : 1
  const zero = scale.value.zero
  const end = zero + dir * height
  return `M${x} ${zero} V${end - dir * r} Q${x} ${end} ${x + r} ${end} H${x + BAR - r} Q${x + BAR} ${end} ${x + BAR} ${end - dir * r} V${zero} Z`
}

function barsOf(i) {
  const x = SLOT * i + (SLOT - BAR * 2 - 2) / 2
  return [
    { kind: 'prev', d: path(x, Number(props.previous[i])) },
    { kind: 'now', d: path(x + BAR + 2, Number(props.current[i])) },
  ]
}
</script>

<style scoped>
.chart { margin: 0; }
figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; margin-bottom: 10px; font-size: 14px; }
.legend { font-size: 12px; color: var(--erp-muted); }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin: 0 4px 0 10px; }
.legend i.now { background: var(--erp-accent); }
.legend i.prev { background: #c3ced2; }
.scroll { overflow-x: auto; }
svg { display: block; width: 100%; min-width: 480px; }
path.now { fill: var(--erp-accent); }
path.prev { fill: #c3ced2; }
line { stroke: #cfd8db; }
text { font-size: 11px; fill: var(--erp-muted); }
.hit { fill: transparent; }
.hit:hover { fill: rgba(27, 43, 50, 0.04); }
</style>
