import { onBeforeUnmount, onMounted, unref, watch } from 'vue'
import { columnIndex, columnWritable } from '@/utils/gridCells'

function caretAtEdge(el, direction) {
  if (!el || (el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA')) return true
  if (el.tagName === 'INPUT' && el.type && el.type !== 'text' && el.type !== 'search' && el.type !== 'tel') {
    return true
  }
  const start = el.selectionStart
  const end = el.selectionEnd
  if (start == null || end == null) return true
  const value = el.value || ''
  const allSelected = start === 0 && end === value.length
  if (allSelected) return true
  if (direction === 'left') return start === 0 && end === 0
  if (direction === 'right') return start === value.length
  if (el.tagName !== 'TEXTAREA') return true
  if (direction === 'up') return !value.slice(0, start).includes('\n')
  if (direction === 'down') return !value.slice(end).includes('\n')
  return true
}

/**
 * 明细表键盘。方向键、F2、清空、复制、填充、撤销都从这里进入。
 * @param {object} api 由 useDocumentSheet 提供的操作集合
 */
export function handleSheetKeydown(event, api) {
  const container = unref(api.containerRef)
  if (!container) return
  const target = event.target
  if (!(target instanceof HTMLElement) || !container.contains(target)) return
  if (target.closest('button, a, .el-upload, input[type="file"]')) return

  const selection = api.selection
  if (!selection || selection.active.rowIndex < 0) return

  const key = event.key
  const ctrl = event.ctrlKey || event.metaKey
  const writable = !!unref(api.canWrite)
  const editing = !!unref(selection.editing)

  if (ctrl && (key === 'z' || key === 'Z') && !event.shiftKey) {
    if (!writable || editing) return
    event.preventDefault()
    api.undo()
    return
  }
  if (ctrl && (key === 'y' || key === 'Y' || (key === 'z' && event.shiftKey) || (key === 'Z' && event.shiftKey))) {
    if (!writable || editing) return
    event.preventDefault()
    api.redo()
    return
  }
  if (ctrl && (key === 'c' || key === 'C')) {
    if (editing) return
    event.preventDefault()
    api.copySelection(event)
    return
  }
  if (ctrl && (key === 'd' || key === 'D')) {
    if (!writable) return
    event.preventDefault()
    api.fillDown()
    return
  }
  if (ctrl && (key === 'Delete' || key === 'Backspace')) {
    if (!writable) return
    event.preventDefault()
    api.deleteSelectedRows()
    return
  }

  if (key === 'Escape' && editing) {
    event.preventDefault()
    event.stopPropagation()
    api.exitEdit(true)
    return
  }

  if (key === 'F2') {
    if (!writable || editing) return
    event.preventDefault()
    api.enterEdit(null)
    return
  }

  if (key === 'Tab') {
    event.preventDefault()
    if (editing) api.exitEdit(false)
    api.moveEditable(0, event.shiftKey ? -1 : 1, false)
    return
  }

  if (key === 'Enter' && !ctrl) {
    event.preventDefault()
    if (editing) api.exitEdit(false)
    const moved = api.moveEditable(1, 0, false)
    if (!moved && writable) api.addRowAndFocus()
    return
  }

  if (!editing && (key === 'Delete' || key === 'Backspace')) {
    if (!writable) return
    event.preventDefault()
    api.clearSelectionContents()
    return
  }

  const arrow = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[key]
  if (arrow) {
    const edgeDir = key === 'ArrowLeft' ? 'left' : key === 'ArrowRight' ? 'right' : key === 'ArrowUp' ? 'up' : 'down'
    if (editing && !caretAtEdge(target, edgeDir)) return
    event.preventDefault()
    if (editing) api.exitEdit(false)
    api.moveBy(arrow[0], arrow[1], event.shiftKey)
    return
  }

  if (!editing && writable && !ctrl && !event.altKey && key.length === 1) {
    const cols = unref(api.columns) || []
    const col = cols[columnIndex(cols, selection.active.colKey)]
    const list = api.resolveItems()
    const row = list[selection.active.rowIndex]
    if (!columnWritable(col, row, api.isGroupRow)) return
    event.preventDefault()
    api.enterEdit(key)
  }
}

export function useTableKeyboardNav(options) {
  const { containerRef } = options

  function onKeydown(event) {
    handleSheetKeydown(event, options)
  }

  function bind() {
    const el = unref(containerRef)
    if (!el) return
    el.addEventListener('keydown', onKeydown)
  }

  function unbind() {
    const el = unref(containerRef)
    if (!el) return
    el.removeEventListener('keydown', onKeydown)
  }

  onMounted(bind)
  onBeforeUnmount(unbind)
  watch(
    () => unref(containerRef),
    (next, prev) => {
      if (prev) prev.removeEventListener('keydown', onKeydown)
      if (next) next.addEventListener('keydown', onKeydown)
    },
  )

  return { bind, unbind }
}
