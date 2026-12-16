import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { orderDocumentExportApi, orderDocumentsOverviewApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { saveBlob } from '@/utils/fileDownload'

const PERMISSION = { ordersheet: 'ordersheet', proforma: 'pi', bom: 'bom', shipment: 'shipment' }

/**
 * 四张单据的总览、统一新建和编辑窗口切换。
 * 面板仍由 StageWorkbench 渲染；这里通过 workbench.documentPanel(kind) 取到面板再操作。
 */
export function useOrderDocuments({ orderId, workbench }) {
  const { t } = useI18n()
  const auth = useAuthStore()
  const loadedRows = ref([])
  // 同一种单据有多张时，用户在卡片上选中的那张；没选就显示最新的
  const selectedIds = reactive({})
  const rows = computed(() =>
    loadedRows.value.map((row) => ({
      ...row,
      current: row.documents.find((doc) => doc.id === selectedIds[row.kind]) || row.documents[0] || null,
    })),
  )
  const loading = ref(false)
  const loadError = ref(false)
  const busyKind = ref('')
  const exportingKind = ref('')
  const createDialog = reactive({ visible: false, kind: '', submitting: false })
  const previewDialog = reactive({ visible: false, kind: '', id: null, url: '', failed: false })
  let loadSeq = 0
  let previewSeq = 0
  let currentEditor = null

  const ready = computed(() => Boolean(workbench.value))
  const createSources = computed(() => rowOf(createDialog.kind)?.sources || [])
  const tabs = computed(() =>
    rows.value.map((row) => ({
      kind: row.kind,
      exists: Boolean(row.current),
      enabled: row.current ? canOpen(row.kind) : canCreate(row.kind),
    })),
  )

  function rowOf(kind) {
    return rows.value.find((row) => row.kind === kind) || null
  }

  function canCreate(kind) {
    return auth.can(`${PERMISSION[kind]}.create`)
  }

  function canEdit(kind) {
    return canCreate(kind) || auth.can(`${PERMISSION[kind]}.edit`)
  }

  // 编辑窗口里有成本和利润，只读用户只能预览、下载；出货单一直允许只读查看
  function canOpen(kind) {
    return kind === 'shipment' || canEdit(kind)
  }

  // 每个订单只用一张出货单，已经有了就不再导入新的
  function canImport(kind) {
    return canCreate(kind) && !(kind === 'shipment' && rowOf(kind)?.current)
  }

  function canDelete(kind) {
    return auth.can(`${PERMISSION[kind]}.delete`)
  }

  function select(kind, id) {
    selectedIds[kind] = id
  }

  async function refresh() {
    const seq = ++loadSeq
    loading.value = true
    try {
      const res = await orderDocumentsOverviewApi(orderId())
      if (seq !== loadSeq) return
      loadedRows.value = res.data || []
      loadError.value = false
    } catch {
      if (seq === loadSeq) loadError.value = true
    } finally {
      if (seq === loadSeq) loading.value = false
    }
  }

  async function withPanel(kind, action) {
    if (busyKind.value) return undefined
    busyKind.value = kind
    try {
      const panel = await workbench.value?.documentPanel(kind)
      return panel ? await action(panel) : undefined
    } finally {
      busyKind.value = ''
    }
  }

  async function open(kind, id = rowOf(kind)?.current?.id) {
    if (!id) return requestCreate(kind)
    select(kind, id)
    return withPanel(kind, (panel) => panel.openEditById(id))
  }

  async function requestCreate(kind) {
    if (!canCreate(kind)) return
    await refresh()
    // 每个订单只用一张出货单：已经有了就直接打开
    const existing = kind === 'shipment' ? rowOf(kind)?.current : null
    if (existing) {
      await open(kind, existing.id)
      return
    }
    createDialog.kind = kind
    createDialog.visible = true
  }

  async function createFrom(source) {
    createDialog.submitting = true
    try {
      const kind = createDialog.kind
      const created = await withPanel(kind, (panel) => panel.createFrom(source))
      if (!created) return
      select(kind, null)
      createDialog.visible = false
    } finally {
      createDialog.submitting = false
    }
  }

  async function importFile(kind = createDialog.kind) {
    createDialog.visible = false
    await withPanel(kind, (panel) => panel.openImport())
  }

  async function exportFile(kind, id) {
    if (exportingKind.value) return
    exportingKind.value = kind
    try {
      const { blob, filename } = await orderDocumentExportApi(orderId(), kind, id)
      saveBlob(blob, filename || `${kind}.xlsx`)
    } catch (e) {
      if (!e?._authHandled) ElMessage.error(e?.message || t('orderDocs.exportFailed'))
    } finally {
      exportingKind.value = ''
    }
  }

  // 预览按当前内容临时生成，要等几秒；期间关掉窗口就丢弃结果
  async function preview(kind, id) {
    closePreview()
    const seq = previewSeq
    Object.assign(previewDialog, { visible: true, kind, id, failed: false })
    try {
      const { blob } = await orderDocumentExportApi(orderId(), kind, id, { pdf: true })
      if (seq === previewSeq) previewDialog.url = URL.createObjectURL(blob)
    } catch (e) {
      if (seq !== previewSeq) return
      if (e?.code === 'DOCUMENT_NO_ITEMS') {
        closePreview()
        ElMessage.warning(e.message)
      } else {
        previewDialog.failed = true
      }
    }
  }

  function closePreview() {
    previewSeq += 1
    if (previewDialog.url) URL.revokeObjectURL(previewDialog.url)
    Object.assign(previewDialog, { visible: false, url: '', failed: false })
  }

  const remove = (kind, id) => withPanel(kind, (panel) => panel.removeById(id))

  // 同一时间只保留一个编辑窗口：新窗口打开后关掉上一个
  function editorOpened(kind, close) {
    const previous = currentEditor
    currentEditor = { kind, close }
    if (previous && previous.kind !== kind) previous.close()
  }

  function editorClosed(kind) {
    if (currentEditor?.kind === kind) currentEditor = null
  }

  watch(
    orderId,
    (id) => {
      loadSeq += 1
      loadedRows.value = []
      Object.keys(selectedIds).forEach((kind) => delete selectedIds[kind])
      createDialog.visible = false
      closePreview()
      if (id) refresh()
    },
    { immediate: true },
  )

  return reactive({
    rows,
    tabs,
    loading,
    loadError,
    ready,
    busyKind,
    exportingKind,
    createDialog,
    previewDialog,
    createSources,
    canCreate,
    canEdit,
    canOpen,
    canImport,
    canDelete,
    select,
    refresh,
    open,
    requestCreate,
    createFrom,
    importFile,
    preview,
    closePreview,
    exportFile,
    remove,
    editorOpened,
    editorClosed,
  })
}
