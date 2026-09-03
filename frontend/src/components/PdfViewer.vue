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
      <el-button size="small" :disabled="scale <= 0.5 || loading" @click="changeScale(-0.25)">
        {{ t('order.pdfZoomOut') }}
      </el-button>
      <span class="pdf-zoom-label">{{ Math.round(scale * 100) }}%</span>
      <el-button size="small" :disabled="scale >= 2.5 || loading" @click="changeScale(0.25)">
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
const scale = ref(1.2)
const loadedBytes = ref(0)
const totalBytes = ref(0)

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
  const viewport = pdfPage.getViewport({ scale: scale.value })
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
  const next = Math.min(2.5, Math.max(0.5, Math.round((scale.value + delta) * 100) / 100))
  if (next === scale.value) return
  scale.value = next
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
  display: inline-block;
  max-width: 100%;
  vertical-align: top;
  background: #fff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}
.muted {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--erp-muted, #64748b);
}
</style>
