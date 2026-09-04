<template>
  <div class="pdf-viewer">
    <div class="pdf-toolbar">
      <el-button size="small" :disabled="page <= 1 || loading" @click="goPage(page - 1)">
        {{ t('order.pdfPrevPage') }}
      </el-button>
      <span class="pdf-page-label">
        {{ t('order.pdfPageOf', { page, total: pageCount || '—' }) }}
      </span>
      <el-button size="small" :disabled="page >= pageCount || loading" @click="goPage(page + 1)">
        {{ t('order.pdfNextPage') }}
      </el-button>
      <el-button size="small" :disabled="zoom <= 0.5 || loading" @click="changeScale(-0.25)">
        {{ t('order.pdfZoomOut') }}
      </el-button>
      <span class="pdf-zoom-label">{{ Math.round(zoom * 100) }}%</span>
      <el-button size="small" :disabled="zoom >= 2.5 || loading" @click="changeScale(0.25)">
        {{ t('order.pdfZoomIn') }}
      </el-button>
    </div>

    <div v-if="loading || progressVisible" class="pdf-progress">
      <el-progress :percentage="progressPercent" :stroke-width="6" />
      <p class="muted">{{ t('order.pdfLoading', { percent: progressPercent }) }}</p>
    </div>

    <div ref="scrollRef" class="pdf-scroll" @scroll="onScroll">
      <canvas ref="canvasRef" class="pdf-canvas" />
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  url: { type: String, required: true },
})

const emit = defineEmits(['ready', 'error', 'progress'])

const { t } = useI18n()
const canvasRef = ref(null)
const scrollRef = ref(null)
const loading = ref(true)
const page = ref(1)
const pageCount = ref(0)
/** 用户缩放倍率，相对「适应宽度」基准 */
const zoom = ref(1)
/** 让页面宽度贴合容器的基准缩放；singlePageSheets 的整表单页会远小于 1 */
const fitScale = ref(1)
const loadedBytes = ref(0)
const totalBytes = ref(0)

// 浏览器 canvas 有边长与总像素上限，超出会渲染空白
const MAX_CANVAS_SIDE = 16384
const MAX_CANVAS_PIXELS = 64 * 1024 * 1024
const DEFAULT_SCALE = 1.2
const MAX_FIT_SCALE = 1.5

let pdfDoc = null
let renderTask = null
let destroyed = false

const progressPercent = computed(() => {
  if (!totalBytes.value) return loading.value ? 10 : 100
  return Math.min(99, Math.round((loadedBytes.value / totalBytes.value) * 100))
})
const progressVisible = computed(() => loading.value && progressPercent.value < 100)

async function loadPdfJs() {
  const pdfjs = await import('pdfjs-dist/build/pdf.mjs')
  const workerSrc = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
  pdfjs.GlobalWorkerOptions.workerSrc = workerSrc
  return pdfjs
}

function computeFitScale(pdfPage) {
  const base = pdfPage.getViewport({ scale: 1 })
  const available = (scrollRef.value?.clientWidth || 0) - 16
  if (available <= 0 || !base.width) return DEFAULT_SCALE
  return Math.min(available / base.width, MAX_FIT_SCALE)
}

function clampScale(base, desired) {
  const sideLimit = Math.min(MAX_CANVAS_SIDE / base.width, MAX_CANVAS_SIDE / base.height)
  const areaLimit = Math.sqrt(MAX_CANVAS_PIXELS / (base.width * base.height))
  return Math.max(0.05, Math.min(desired, sideLimit, areaLimit))
}

async function renderPage(num) {
  if (!pdfDoc || destroyed) return
  const canvas = canvasRef.value
  if (!canvas) return

  if (renderTask) {
    try {
      renderTask.cancel()
    } catch {
      /* ignore */
    }
    renderTask = null
  }

  const pdfPage = await pdfDoc.getPage(num)
  const base = pdfPage.getViewport({ scale: 1 })
  const viewport = pdfPage.getViewport({
    scale: clampScale(base, fitScale.value * zoom.value),
  })
  const context = canvas.getContext('2d')
  canvas.height = viewport.height
  canvas.width = viewport.width
  renderTask = pdfPage.render({ canvasContext: context, viewport })
  try {
    await renderTask.promise
  } catch (err) {
    if (err?.name !== 'RenderingCancelledException') throw err
  } finally {
    renderTask = null
  }
}

async function openDocument() {
  loading.value = true
  loadedBytes.value = 0
  totalBytes.value = 0
  page.value = 1
  pageCount.value = 0
  zoom.value = 1
  fitScale.value = DEFAULT_SCALE
  pdfDoc = null

  try {
    const pdfjs = await loadPdfJs()
    // 鉴权靠 URL 中的签名 token；勿带 credentials，以免 302 到 OSS 时 CORS 失败
    const task = pdfjs.getDocument({
      url: props.url,
      withCredentials: false,
      disableAutoFetch: true,
      disableStream: false,
      rangeChunkSize: 256 * 1024,
    })
    task.onProgress = ({ loaded, total }) => {
      loadedBytes.value = loaded || 0
      totalBytes.value = total || 0
      emit('progress', { loaded: loadedBytes.value, total: totalBytes.value })
    }
    pdfDoc = await task.promise
    if (destroyed) return
    pageCount.value = pdfDoc.numPages || 1
    await nextTick()
    fitScale.value = computeFitScale(await pdfDoc.getPage(1))
    await renderPage(1)
    loading.value = false
    emit('ready')
  } catch (err) {
    if (destroyed) return
    loading.value = false
    emit('error', err)
  }
}

function goPage(num) {
  if (!pdfDoc || num < 1 || num > pageCount.value) return
  page.value = num
  renderPage(num).then(() => {
    if (scrollRef.value) scrollRef.value.scrollTop = 0
  })
}

function changeScale(delta) {
  const next = Math.min(2.5, Math.max(0.5, Math.round((zoom.value + delta) * 100) / 100))
  if (next === zoom.value) return
  zoom.value = next
  renderPage(page.value)
}

function onScroll() {
  /* reserved for multi-page virtualization; single-page mode for now */
}

watch(
  () => props.url,
  () => {
    if (props.url) openDocument()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  destroyed = true
  if (renderTask) {
    try {
      renderTask.cancel()
    } catch {
      /* ignore */
    }
  }
  if (pdfDoc) {
    try {
      pdfDoc.destroy()
    } catch {
      /* ignore */
    }
  }
})
</script>

<style scoped>
.pdf-viewer {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 200px;
}
.pdf-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.pdf-page-label,
.pdf-zoom-label {
  font-size: 13px;
  color: var(--erp-muted, #64748b);
}
.pdf-progress {
  padding: 4px 0 8px;
}
.pdf-scroll {
  max-height: calc(92vh - 140px);
  overflow: auto;
  border: 1px solid var(--erp-border, #e2e8f0);
  border-radius: 8px;
  background: #f1f5f9;
  text-align: center;
}
.pdf-canvas {
  display: block;
  /* 放大或整表单页时靠容器横向滚动；限制宽度会压扁画面 */
  max-width: none;
  margin: 0 auto;
  background: #fff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}
.muted {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--erp-muted, #64748b);
}
</style>
