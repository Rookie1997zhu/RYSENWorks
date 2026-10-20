import { nextTick, onBeforeUnmount, onMounted, reactive, ref, unref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { useSheetHistory } from '@/composables/useSheetHistory'
import { useSheetSelection } from '@/composables/useSheetSelection'
import { useTableKeyboardNav } from '@/composables/useTableKeyboardNav'
import { useTablePaste } from '@/composables/useTablePaste'
import { columnIndex, columnWritable, findSheetCell, sheetCellFromEventTarget } from '@/utils/gridCells'
import '@/styles/sheet-grid.css'

const MAX_IMAGE_BYTES = 20 * 1024 * 1024

/**
 * 把选区、键盘、粘贴、撤销、填充和右键接到一张明细表上。
 */
export function useDocumentSheet(options) {
  const { t } = useI18n()
  const {
    containerRef,
    canWrite,
    items,
    columns,
    blankItem,
    recalcRow,
    skipRow,
    isGroupRow,
    uploadImage,
    clearImage,
  } = options

  const history = useSheetHistory({ items, recalcRow })
  let positionHandle = () => {}
  const selection = useSheetSelection({
    containerRef,
    columns,
    onApplied: () => positionHandle(),
  })
  const editOrigin = ref(undefined)
  const menu = reactive({ open: false, x: 0, y: 0 })
  let handleEl = null
  let fillDragging = false
  let fillTargetRow = -1

  function resolveItems() {
    const value = typeof items === 'function' ? items() : unref(items)
    return Array.isArray(value) ? value : []
  }

  function resolveColumns() {
    return unref(columns) || []
  }

  function writableNow() {
    return !!unref(canWrite)
  }

  function activeColumn() {
    return resolveColumns()[columnIndex(resolveColumns(), selection.active.colKey)] || null
  }

  function activeRow() {
    return resolveItems()[selection.active.rowIndex] || null
  }

  function closeMenu() {
    menu.open = false
  }

  function displayValue(row, col, rowIndex) {
    if (!row || !col || col.type === 'image') return ''
    if (typeof col.display === 'function') {
      const shown = col.display(row, rowIndex)
      return shown == null || shown === '—' ? '' : String(shown)
    }
    const value = row[col.key]
    return value == null ? '' : String(value)
  }

  function enterEdit(char) {
    if (!writableNow()) return
    const col = activeColumn()
    const row = activeRow()
    if (!columnWritable(col, row, isGroupRow)) return
    editOrigin.value = row[col.key]
    if (char != null) {
      row[col.key] = char
      if (typeof recalcRow === 'function') recalcRow(row)
    }
    selection.editing.value = true
    nextTick(() => {
      nextTick(() => {
        selection.applyClasses()
        const el = findSheetCell(unref(containerRef), selection.active.rowIndex, selection.active.colKey)
        const input = el?.querySelector('input, textarea')
        if (!input) return
        input.focus()
        const len = String(input.value || '').length
        if (char != null) input.setSelectionRange(len, len)
        else input.select?.()
      })
    })
  }

  function isCellEditing(rowIndex, colKey) {
    return selection.editing.value
      && selection.active.rowIndex === rowIndex
      && selection.active.colKey === colKey
  }

  function exitEdit(revert) {
    const col = activeColumn()
    const row = activeRow()
    if (revert && row && col && editOrigin.value !== undefined) {
      row[col.key] = editOrigin.value
      if (typeof recalcRow === 'function') recalcRow(row)
    }
    editOrigin.value = undefined
    selection.editing.value = false
    nextTick(() => {
      selection.applyClasses()
      selection.focusCell(selection.active.rowIndex, selection.active.colKey)
    })
  }

  function moveBy(dRow, dCol, extend) {
    const cols = resolveColumns()
    const list = resolveItems()
    if (!cols.length || !list.length || selection.active.rowIndex < 0) return false
    let rowIndex = selection.active.rowIndex
    let colIdx = columnIndex(cols, selection.active.colKey)
    if (colIdx < 0) return false
    if (dCol) {
      colIdx += dCol
      while (colIdx >= cols.length) {
        colIdx = 0
        rowIndex += 1
      }
      while (colIdx < 0) {
        rowIndex -= 1
        colIdx = cols.length - 1
      }
    }
    if (dRow) rowIndex += dRow
    if (rowIndex < 0 || rowIndex >= list.length || colIdx < 0 || colIdx >= cols.length) return false
    const key = cols[colIdx].key
    if (extend) selection.extendTo(rowIndex, key)
    else selection.selectOnly(rowIndex, key)
    return true
  }

  function moveEditable(dRow, dCol) {
    const cols = resolveColumns()
    const list = resolveItems()
    const rowIndex = selection.active.rowIndex
    const colIdx = columnIndex(cols, selection.active.colKey)
    if (rowIndex < 0 || colIdx < 0) return false
    if (dRow && !dCol) {
      const next = rowIndex + dRow
      if (next < 0 || next >= list.length) return false
      selection.selectOnly(next, cols[colIdx].key)
      return true
    }
    const step = dCol >= 0 ? 1 : -1
    let r = rowIndex
    let c = colIdx
    const guardMax = Math.max(cols.length * Math.max(list.length, 1), 1)
    for (let guard = 0; guard < guardMax; guard += 1) {
      c += step
      if (c >= cols.length) {
        c = 0
        r += 1
      }
      if (c < 0) {
        r -= 1
        c = cols.length - 1
      }
      if (r < 0 || r >= list.length) return false
      if (columnWritable(cols[c], list[r], isGroupRow)) {
        selection.selectOnly(r, cols[c].key)
        return true
      }
    }
    return false
  }

  function addRowAndFocus() {
    if (!writableNow()) return
    history.push()
    const list = resolveItems()
    list.push(blankItem())
    const cols = resolveColumns()
    const first = cols.find((col) => col.type === 'text' || col.type === 'number')
    const key = first?.key || cols[0]?.key
    if (!key) return
    nextTick(() => selection.selectOnly(list.length - 1, key))
  }

  function deleteSelectedRows() {
    if (!writableNow()) return
    const box = selection.bounds()
    if (!box) return
    history.push()
    const list = resolveItems()
    for (let row = box.r2; row >= box.r1; row -= 1) list.splice(row, 1)
    closeMenu()
    nextTick(() => {
      if (!list.length) {
        selection.clearSelection()
        return
      }
      const cols = resolveColumns()
      const rowIndex = Math.min(box.r1, list.length - 1)
      const key = cols[box.c1]?.key || cols[0]?.key
      if (key) selection.selectOnly(rowIndex, key)
    })
  }

  function clearSelectionContents() {
    if (!writableNow()) return
    const box = selection.bounds()
    if (!box) return
    const list = resolveItems()
    const cols = resolveColumns()
    history.push()
    let changed = false
    for (let r = box.r1; r <= box.r2; r += 1) {
      const row = list[r]
      if (!row) continue
      for (let c = box.c1; c <= box.c2; c += 1) {
        const field = cols[c]
        if (!field) continue
        if (field.type === 'image') {
          if (isGroupRow?.(row)) continue
          if (typeof clearImage === 'function') clearImage(row)
          changed = true
          continue
        }
        if (!columnWritable(field, row, isGroupRow)) continue
        row[field.key] = ''
        if (typeof recalcRow === 'function') recalcRow(row)
        changed = true
      }
    }
    if (!changed) history.discard()
    closeMenu()
    nextTick(() => selection.applyClasses())
  }

  function copySelection(event) {
    const box = selection.bounds()
    if (!box) return
    const list = resolveItems()
    const cols = resolveColumns()
    const lines = []
    for (let r = box.r1; r <= box.r2; r += 1) {
      const cells = []
      for (let c = box.c1; c <= box.c2; c += 1) {
        cells.push(displayValue(list[r], cols[c], r))
      }
      lines.push(cells.join('\t'))
    }
    const text = lines.join('\n')
    if (event?.clipboardData) event.clipboardData.setData('text/plain', text)
    navigator.clipboard?.writeText(text).catch(() => {})
  }

  function applyFill(sourceRow, targetRow, c1, c2) {
    const list = resolveItems()
    const cols = resolveColumns()
    const source = list[sourceRow]
    if (!source) return
    const last = Math.min(targetRow, list.length - 1)
    for (let r = sourceRow + 1; r <= last; r += 1) {
      const row = list[r]
      if (!row) continue
      for (let c = c1; c <= c2; c += 1) {
        const field = cols[c]
        if (!columnWritable(field, row, isGroupRow)) continue
        if (!columnWritable(field, source, isGroupRow)) continue
        row[field.key] = source[field.key]
      }
      if (typeof recalcRow === 'function') recalcRow(row)
    }
  }

  function fillDown() {
    if (!writableNow()) return
    const box = selection.bounds()
    if (!box || box.r2 <= box.r1) return
    history.push()
    applyFill(box.r1, box.r2, box.c1, box.c2)
    nextTick(() => selection.applyClasses())
  }

  function undo() {
    if (!history.undo()) return
    selection.editing.value = false
    nextTick(() => selection.applyClasses())
  }

  function redo() {
    if (!history.redo()) return
    selection.editing.value = false
    nextTick(() => selection.applyClasses())
  }

  function insertAt(index) {
    if (!writableNow()) return
    const list = resolveItems()
    const at = Math.max(0, Math.min(index, list.length))
    history.push()
    list.splice(at, 0, blankItem())
    closeMenu()
    const cols = resolveColumns()
    const key = cols.find((col) => col.type === 'text' || col.type === 'number')?.key || cols[0]?.key
    if (key) nextTick(() => selection.selectOnly(at, key))
  }

  function clearImageTracked(row, column) {
    if (!writableNow() || typeof clearImage !== 'function' || !row) return
    history.push()
    clearImage(row, column)
  }

  function insertAbove() {
    if (selection.active.rowIndex < 0) return
    insertAt(selection.active.rowIndex)
  }

  function insertBelow() {
    if (selection.active.rowIndex < 0) return
    insertAt(selection.active.rowIndex + 1)
  }

  function isImageFile(file) {
    const type = String(file?.type || '')
    if (type.startsWith('image/')) return true
    return /\.(png|jpe?g|gif|webp|bmp|heic)$/i.test(file?.name || '')
  }

  function rejectImages(files) {
    const images = files.filter((file) => isImageFile(file))
    if (!images.length) {
      ElMessage.error(t('sheet.imageType'))
      return null
    }
    if (images.some((file) => file.size > MAX_IMAGE_BYTES)) {
      ElMessage.error(t('sheet.imageTooLarge'))
      return null
    }
    return images
  }

  async function placeImages(startRow, files, column) {
    if (!writableNow() || typeof uploadImage !== 'function') return
    const images = rejectImages(files)
    if (!images) return
    history.push()
    let rowIndex = Math.max(0, startRow)
    let placed = 0
    try {
      for (const file of images) {
        let list = resolveItems()
        while (rowIndex < list.length && isGroupRow?.(list[rowIndex])) rowIndex += 1
        if (rowIndex >= list.length) list.push(blankItem())
        list = resolveItems()
        while (isGroupRow?.(list[rowIndex])) {
          rowIndex += 1
          if (rowIndex >= list.length) list.push(blankItem())
          list = resolveItems()
        }
        await uploadImage(list[rowIndex], file, column)
        placed += 1
        rowIndex += 1
      }
    } catch (error) {
      if (!placed) history.discard()
      ElMessage.error(error?.message || t('common.uploadFailed'))
    }
    nextTick(() => selection.applyClasses())
  }

  function onContextMenu(event) {
    if (!writableNow()) return
    const cell = sheetCellFromEventTarget(event.target)
    const container = unref(containerRef)
    if (!cell || !container?.contains(cell)) return
    event.preventDefault()
    const rowIndex = Number(cell.dataset.sheetRow)
    const colKey = cell.dataset.sheetCol || ''
    const box = selection.bounds()
    const colIdx = columnIndex(resolveColumns(), colKey)
    const inside = box && rowIndex >= box.r1 && rowIndex <= box.r2 && colIdx >= box.c1 && colIdx <= box.c2
    if (!inside) selection.selectOnly(rowIndex, colKey)
    menu.x = event.clientX
    menu.y = event.clientY
    menu.open = true
  }

  function onDblClick(event) {
    if (!writableNow()) return
    const cell = sheetCellFromEventTarget(event.target)
    const container = unref(containerRef)
    if (!cell || !container?.contains(cell)) return
    if (event.target?.closest?.('button, a, .el-upload, .el-image')) return
    const rowIndex = Number(cell.dataset.sheetRow)
    const colKey = cell.dataset.sheetCol || ''
    selection.selectOnly(rowIndex, colKey, { focus: false })
    enterEdit(null)
  }

  function onFillStart(event) {
    if (!writableNow()) return
    event.preventDefault()
    event.stopPropagation()
    fillDragging = true
    fillTargetRow = selection.bounds()?.r2 ?? -1
    window.addEventListener('mousemove', onFillMove)
    window.addEventListener('mouseup', onFillEnd)
  }

  function onFillMove(event) {
    if (!fillDragging) return
    const hit = document.elementFromPoint(event.clientX, event.clientY)
    const cell = sheetCellFromEventTarget(hit)
    if (!cell) return
    const rowIndex = Number(cell.dataset.sheetRow)
    if (Number.isFinite(rowIndex)) fillTargetRow = rowIndex
  }

  function onFillEnd() {
    window.removeEventListener('mousemove', onFillMove)
    window.removeEventListener('mouseup', onFillEnd)
    if (!fillDragging) return
    fillDragging = false
    const box = selection.bounds()
    if (!box || fillTargetRow <= box.r1) return
    history.push()
    applyFill(box.r1, fillTargetRow, box.c1, box.c2)
    const cols = resolveColumns()
    const key = cols[box.c2]?.key
    if (key) selection.extendTo(fillTargetRow, key)
    else nextTick(() => selection.applyClasses())
  }

  function ensureHandle() {
    const host = unref(containerRef)
    if (!host || handleEl) return
    host.classList.add('sheet-host')
    handleEl = document.createElement('div')
    handleEl.className = 'sheet-fill-handle'
    handleEl.title = t('sheet.fill')
    handleEl.addEventListener('mousedown', onFillStart)
    host.appendChild(handleEl)
  }

  positionHandle = () => {
    ensureHandle()
    if (!handleEl) return
    const box = selection.bounds()
    const host = unref(containerRef)
    if (!writableNow() || !box || !host || selection.active.rowIndex < 0) {
      handleEl.style.display = 'none'
      return
    }
    const key = resolveColumns()[box.c2]?.key
    const el = key ? findSheetCell(host, box.r2, key) : null
    if (!el) {
      handleEl.style.display = 'none'
      return
    }
    const body = host.querySelector('.el-table__body-wrapper')
    const rect = el.getBoundingClientRect()
    if (body) {
      const bodyRect = body.getBoundingClientRect()
      const visible = rect.bottom > bodyRect.top && rect.top < bodyRect.bottom && rect.right > bodyRect.left && rect.left < bodyRect.right
      if (!visible) {
        handleEl.style.display = 'none'
        return
      }
    }
    const hostRect = host.getBoundingClientRect()
    handleEl.title = t('sheet.fill')
    handleEl.style.display = 'block'
    handleEl.style.left = `${rect.right - hostRect.left - 5}px`
    handleEl.style.top = `${rect.bottom - hostRect.top - 5}px`
  }

  function onScroll() {
    positionHandle()
  }

  function bindHost(el) {
    if (!el) return
    el.addEventListener('contextmenu', onContextMenu)
    el.addEventListener('dblclick', onDblClick)
    el.querySelector('.el-table__body-wrapper')?.addEventListener('scroll', onScroll)
    ensureHandle()
  }

  function unbindHost(el) {
    if (!el) return
    el.removeEventListener('contextmenu', onContextMenu)
    el.removeEventListener('dblclick', onDblClick)
    el.querySelector('.el-table__body-wrapper')?.removeEventListener('scroll', onScroll)
  }

  useTableKeyboardNav({
    containerRef,
    canWrite,
    columns,
    selection,
    isGroupRow,
    resolveItems,
    undo,
    redo,
    copySelection,
    fillDown,
    deleteSelectedRows,
    clearSelectionContents,
    enterEdit,
    exitEdit,
    moveBy,
    moveEditable,
    addRowAndFocus,
  })

  const paste = useTablePaste({
    containerRef,
    canWrite,
    items,
    blankItem,
    recalcRow,
    columns,
    skipRow,
    isGroupRow,
    selection,
    onImageFiles: placeImages,
    onApplyNow: (preview) => {
      history.push()
      paste.applyPaste(preview)
      notifyPaste(preview)
      nextTick(() => selection.applyClasses())
    },
  })

  function notifyPaste(preview) {
    if (!preview) return
    const parts = [t('paste.applied', { rows: preview.rowCount || 0 })]
    const names = (preview.skippedCols || []).map((col) => col.label).filter(Boolean)
    if (names.length) parts.push(t('paste.appliedSkipped', { names: names.join(t('paste.listSep')) }))
    const invalid = (preview.cells || []).reduce(
      (sum, row) => sum + (row.cells || []).filter((cell) => cell.invalid).length,
      0,
    )
    if (invalid) parts.push(t('paste.appliedInvalid', { count: invalid }))
    if (preview.truncated) parts.push(t('paste.appliedTruncated', { max: preview.maxRows }))
    if (preview.ignoredCols) parts.push(t('paste.appliedIgnored', { count: preview.ignoredCols }))
    if (preview.skippedGroups) parts.push(t('paste.appliedGroups', { count: preview.skippedGroups }))
    ElMessage({
      type: invalid ? 'warning' : 'success',
      message: parts.join(' '),
      duration: 4500,
    })
  }

  onMounted(() => nextTick(() => bindHost(unref(containerRef))))
  onBeforeUnmount(() => {
    unbindHost(unref(containerRef))
    window.removeEventListener('resize', onScroll)
    window.removeEventListener('scroll', onScroll, true)
    window.removeEventListener('mousemove', onFillMove)
    window.removeEventListener('mouseup', onFillEnd)
    handleEl?.remove()
  })
  window.addEventListener('resize', onScroll)
  window.addEventListener('scroll', onScroll, true)

  watch(
    () => unref(containerRef),
    (next, prev) => {
      unbindHost(prev)
      if (handleEl && next && handleEl.parentElement !== next) next.appendChild(handleEl)
      nextTick(() => bindHost(next))
    },
  )

  watch(resolveItems, () => nextTick(() => selection.applyClasses()), { deep: true })
  watch(resolveColumns, () => nextTick(() => selection.applyClasses()))

  return {
    isCellEditing,
    menu,
    closeMenu,
    insertAbove,
    insertBelow,
    deleteSelectedRows,
    clearSelectionContents,
    clearHistory: history.clear,
    pushHistory: history.push,
    placeImages,
    clearImageTracked,
    cellEditing: selection.editing,
    repositionHandle: () => positionHandle(),
  }
}
