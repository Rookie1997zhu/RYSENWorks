import { nextTick, onBeforeUnmount, onMounted, reactive, ref, unref, watch } from 'vue'
import { bodyRoot, columnIndex, findSheetCell, sheetCellFromEventTarget } from '@/utils/gridCells'

/**
 * 明细表选中格与框选。高亮直接写在单元格 DOM 上，数据变化后重套。
 */
export function useSheetSelection(options) {
  const { containerRef, columns, onApplied } = options
  const active = reactive({ rowIndex: -1, colKey: '' })
  const anchor = reactive({ rowIndex: -1, colIndex: -1 })
  const end = reactive({ rowIndex: -1, colIndex: -1 })
  const editing = ref(false)
  const dragging = ref(false)

  function resolveContainer() {
    return unref(containerRef)
  }

  function resolveColumns() {
    return unref(columns) || []
  }

  function bounds() {
    if (anchor.rowIndex < 0 || end.rowIndex < 0) return null
    return {
      r1: Math.min(anchor.rowIndex, end.rowIndex),
      r2: Math.max(anchor.rowIndex, end.rowIndex),
      c1: Math.min(anchor.colIndex, end.colIndex),
      c2: Math.max(anchor.colIndex, end.colIndex),
    }
  }

  function cellCount() {
    const box = bounds()
    if (!box) return 0
    return (box.r2 - box.r1 + 1) * (box.c2 - box.c1 + 1)
  }

  function applyClasses() {
    const root = bodyRoot(resolveContainer())
    if (!root) return
    const box = bounds()
    const cols = resolveColumns()
    root.querySelectorAll('.sheet-cell').forEach((el) => {
      el.classList.remove('is-sheet-active', 'is-sheet-selected', 'is-sheet-editing')
      const rowIndex = Number(el.dataset.sheetRow)
      const colKey = el.dataset.sheetCol || ''
      const colIdx = columnIndex(cols, colKey)
      if (box && colIdx >= 0 && rowIndex >= box.r1 && rowIndex <= box.r2 && colIdx >= box.c1 && colIdx <= box.c2) {
        el.classList.add('is-sheet-selected')
      }
      if (rowIndex === active.rowIndex && colKey === active.colKey) {
        el.classList.add('is-sheet-active')
        if (editing.value) el.classList.add('is-sheet-editing')
      }
    })
    if (typeof onApplied === 'function') onApplied()
  }

  function focusCell(rowIndex, colKey) {
    const el = findSheetCell(resolveContainer(), rowIndex, colKey)
    if (!el) return null
    if (document.activeElement !== el && !el.contains(document.activeElement)) {
      el.focus({ preventScroll: true })
    }
    el.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    return el
  }

  function selectOnly(rowIndex, colKey, opts = {}) {
    const colIdx = columnIndex(resolveColumns(), colKey)
    if (colIdx < 0) return
    editing.value = false
    active.rowIndex = rowIndex
    active.colKey = colKey
    anchor.rowIndex = rowIndex
    anchor.colIndex = colIdx
    end.rowIndex = rowIndex
    end.colIndex = colIdx
    nextTick(() => {
      applyClasses()
      if (opts.focus !== false) focusCell(rowIndex, colKey)
    })
  }

  function extendTo(rowIndex, colKey) {
    const colIdx = columnIndex(resolveColumns(), colKey)
    if (colIdx < 0 || anchor.rowIndex < 0) {
      selectOnly(rowIndex, colKey)
      return
    }
    editing.value = false
    active.rowIndex = rowIndex
    active.colKey = colKey
    end.rowIndex = rowIndex
    end.colIndex = colIdx
    nextTick(() => {
      applyClasses()
      focusCell(rowIndex, colKey)
    })
  }

  function clearSelection() {
    active.rowIndex = -1
    active.colKey = ''
    anchor.rowIndex = -1
    anchor.colIndex = -1
    end.rowIndex = -1
    end.colIndex = -1
    editing.value = false
    applyClasses()
  }

  function onMouseDown(event) {
    if (event.button !== 0) return
    if (event.target?.closest?.('.sheet-fill-handle, button, a, .el-upload, input[type="file"]')) return
    const cell = sheetCellFromEventTarget(event.target)
    const container = resolveContainer()
    if (!cell || !container || !bodyRoot(container)?.contains(cell)) return
    if (editing.value && cell.contains(event.target) && event.target.closest?.('input, textarea')) return
    const rowIndex = Number(cell.dataset.sheetRow)
    const colKey = cell.dataset.sheetCol || ''
    if (!Number.isFinite(rowIndex) || !colKey) return
    event.preventDefault()
    dragging.value = true
    if (event.shiftKey) extendTo(rowIndex, colKey)
    else selectOnly(rowIndex, colKey)
  }

  function onMouseMove(event) {
    if (!dragging.value) return
    const hit = document.elementFromPoint(event.clientX, event.clientY)
    const cell = sheetCellFromEventTarget(hit)
    const container = resolveContainer()
    if (!cell || !container || !bodyRoot(container)?.contains(cell)) return
    const rowIndex = Number(cell.dataset.sheetRow)
    const colKey = cell.dataset.sheetCol || ''
    if (!Number.isFinite(rowIndex) || !colKey) return
    if (rowIndex === end.rowIndex && columnIndex(resolveColumns(), colKey) === end.colIndex) return
    extendTo(rowIndex, colKey)
  }

  function onMouseUp() {
    dragging.value = false
  }

  function bind() {
    const el = resolveContainer()
    if (!el) return
    el.addEventListener('mousedown', onMouseDown)
  }

  function unbind() {
    const el = resolveContainer()
    if (!el) return
    el.removeEventListener('mousedown', onMouseDown)
  }

  onMounted(() => nextTick(bind))
  onBeforeUnmount(() => {
    unbind()
    window.removeEventListener('mousemove', onMouseMove)
    window.removeEventListener('mouseup', onMouseUp)
  })

  watch(dragging, (value) => {
    if (value) {
      window.addEventListener('mousemove', onMouseMove)
      window.addEventListener('mouseup', onMouseUp)
      document.body.classList.add('sheet-selecting')
    } else {
      window.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('mouseup', onMouseUp)
      document.body.classList.remove('sheet-selecting')
    }
  })

  watch(
    () => unref(containerRef),
    (next, prev) => {
      if (prev) prev.removeEventListener('mousedown', onMouseDown)
      if (next) next.addEventListener('mousedown', onMouseDown)
    },
  )

  return {
    active,
    anchor,
    end,
    editing,
    dragging,
    bounds,
    cellCount,
    applyClasses,
    focusCell,
    selectOnly,
    extendTo,
    clearSelection,
  }
}
