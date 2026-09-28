import { onBeforeUnmount, onMounted, unref, watch } from 'vue'
import { columnIndex, columnWritable, sheetCellFromEventTarget } from '@/utils/gridCells'

const MAX_PASTE_ROWS = 200

/**
 * 清洗数字：去千分位、货币符、百分号、空白。
 * @returns {{ ok: boolean, value: string, raw: string }}
 */
export function cleanNumber(raw) {
  const text = String(raw ?? '').trim()
  if (!text) return { ok: true, value: '', raw: text }
  let s = text.replace(/[%％]/g, '').replace(/,/g, '')
  s = s.replace(/[^\d.\-]/g, '')
  if (!s || s === '-' || s === '.' || s === '-.') {
    return { ok: false, value: '', raw: text }
  }
  const num = Number(s)
  if (Number.isNaN(num)) return { ok: false, value: '', raw: text }
  return { ok: true, value: String(num), raw: text }
}

/**
 * 解析剪贴板 text/plain 为 TSV 二维数组。
 */
export function parseTsv(text) {
  const normalized = String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n')
  if (!normalized.trim()) return []
  const lines = normalized.replace(/\n+$/, '').split('\n')
  return lines.map((line) => line.split('\t'))
}

export function clipboardImageFiles(event) {
  const items = event.clipboardData?.items
  if (!items) return []
  const files = []
  for (const item of items) {
    if (item.kind === 'file' && String(item.type || '').startsWith('image/')) {
      const file = item.getAsFile()
      if (file) files.push(file)
    }
  }
  return files
}

function isSkippedType(field) {
  return field?.type === 'computed' || field?.type === 'image'
}

/**
 * 按屏幕上的可见列对位。计算列和照片列占位但不写入。
 */
export function useTablePaste(options) {
  const {
    containerRef,
    canWrite,
    items,
    blankItem,
    recalcRow,
    columns,
    skipRow,
    isGroupRow,
    selection,
    onPreview,
    onImageFiles,
    onApplyNow,
  } = options

  function resolveContainer() {
    return unref(containerRef)
  }

  function resolveItems() {
    const value = typeof items === 'function' ? items() : unref(items)
    return Array.isArray(value) ? value : []
  }

  function resolveColumns() {
    return unref(columns) || []
  }

  function isWritable() {
    return !!unref(canWrite)
  }

  function alignedFields(startCol, width) {
    const cols = resolveColumns()
    const fields = []
    let ignoredCols = 0
    for (let c = 0; c < width; c += 1) {
      const field = cols[startCol + c]
      if (!field) {
        ignoredCols += 1
        fields.push(null)
      } else {
        fields.push(field)
      }
    }
    return { fields, ignoredCols }
  }

  function buildPreview(grid, startRow, startCol) {
    const truncated = grid.length > MAX_PASTE_ROWS
    const rows = truncated ? grid.slice(0, MAX_PASTE_ROWS) : grid
    const maxCols = Math.max(0, ...rows.map((row) => row.length))
    const { fields, ignoredCols } = alignedFields(startCol, maxCols)
    const skippedCols = []
    const targetFields = []
    fields.forEach((field) => {
      if (!field) return
      if (isSkippedType(field)) {
        if (!skippedCols.some((item) => item.key === field.key)) skippedCols.push(field)
        return
      }
      targetFields.push(field)
    })

    const list = resolveItems()
    const cells = []
    const writes = []
    let skippedGroups = 0
    let dataRowCursor = startRow

    for (let r = 0; r < rows.length; r += 1) {
      while (dataRowCursor < list.length && skipRow?.(list[dataRowCursor], dataRowCursor)) {
        skippedGroups += 1
        dataRowCursor += 1
      }
      const targetIndex = dataRowCursor
      const isNew = targetIndex >= list.length
      const rowCells = []
      const writeMap = {}
      fields.forEach((field, c) => {
        if (!field || isSkippedType(field)) return
        const raw = rows[r][c] ?? ''
        let value = raw
        let invalid = false
        if (field.type === 'number') {
          const cleaned = cleanNumber(raw)
          value = cleaned.value
          invalid = !cleaned.ok && String(raw).trim() !== ''
        }
        rowCells.push({ field: field.key, label: field.label, raw, value, invalid })
        if (!invalid) writeMap[field.key] = value
      })
      cells.push({ targetIndex, isNew, cells: rowCells })
      writes.push({ targetIndex, isNew, values: writeMap })
      dataRowCursor += 1
    }

    return {
      rowCount: rows.length,
      colCount: targetFields.length,
      truncated,
      maxRows: MAX_PASTE_ROWS,
      ignoredCols,
      skippedGroups,
      skippedCols,
      targetFields,
      cells,
      writes,
      startRow,
      startCol,
      fillSelection: false,
    }
  }

  function buildSelectionFill(raw, box) {
    const cols = resolveColumns()
    const list = resolveItems()
    const targetFields = []
    for (let c = box.c1; c <= box.c2; c += 1) {
      const field = cols[c]
      if (field && !isSkippedType(field)) targetFields.push(field)
    }
    const cells = []
    const writes = []
    for (let r = box.r1; r <= box.r2; r += 1) {
      const row = list[r]
      const writeMap = {}
      const rowCells = []
      for (let c = box.c1; c <= box.c2; c += 1) {
        const field = cols[c]
        if (!columnWritable(field, row, isGroupRow)) continue
        let value = raw
        let invalid = false
        if (field.type === 'number') {
          const cleaned = cleanNumber(raw)
          value = cleaned.value
          invalid = !cleaned.ok && String(raw).trim() !== ''
        }
        rowCells.push({ field: field.key, label: field.label, raw, value, invalid })
        if (!invalid) writeMap[field.key] = value
      }
      cells.push({ targetIndex: r, isNew: false, cells: rowCells })
      writes.push({ targetIndex: r, isNew: false, values: writeMap })
    }
    return {
      rowCount: box.r2 - box.r1 + 1,
      colCount: targetFields.length,
      truncated: false,
      maxRows: MAX_PASTE_ROWS,
      ignoredCols: 0,
      skippedGroups: 0,
      skippedCols: [],
      targetFields,
      cells,
      writes,
      fillSelection: true,
    }
  }

  function applyPaste(preview) {
    if (!preview?.writes) return
    const list = resolveItems()
    for (const write of preview.writes) {
      if (!write.isNew && skipRow?.(list[write.targetIndex], write.targetIndex) && !preview.fillSelection) {
        continue
      }
      while (list.length <= write.targetIndex) list.push(blankItem())
      let idx = write.targetIndex
      if (!preview.fillSelection) {
        while (skipRow?.(list[idx], idx)) {
          idx += 1
          while (list.length <= idx) list.push(blankItem())
        }
      }
      const row = list[idx]
      if (!row) continue
      Object.assign(row, write.values)
      if (typeof recalcRow === 'function') recalcRow(row)
    }
  }

  function onPaste(event) {
    if (!isWritable()) return
    const container = resolveContainer()
    const cell = sheetCellFromEventTarget(event.target)
    if (!cell || !container || !container.contains(cell)) return
    const cols = resolveColumns()
    const rowIndex = Number(cell.dataset.sheetRow)
    const colKey = cell.dataset.sheetCol || ''
    const colIdx = columnIndex(cols, colKey)
    const field = colIdx >= 0 ? cols[colIdx] : null

    const images = clipboardImageFiles(event)
    if (images.length && field?.type === 'image') {
      event.preventDefault()
      if (typeof onImageFiles === 'function') onImageFiles(rowIndex, images)
      return
    }

    if (unref(selection?.editing)) return

    const text = event.clipboardData?.getData('text/plain')
    const grid = parseTsv(text)
    if (!grid.length || colIdx < 0) return
    const box = selection?.bounds?.()
    const single = grid.length === 1 && (grid[0]?.length || 0) <= 1
    if (single && box && selection.cellCount() > 1) {
      event.preventDefault()
      const preview = buildSelectionFill(grid[0][0] ?? '', box)
      if (typeof onApplyNow === 'function') onApplyNow(preview)
      return
    }
    if (single) {
      event.preventDefault()
      const preview = buildPreview(grid, rowIndex, colIdx)
      if (typeof onApplyNow === 'function') onApplyNow(preview)
      return
    }
    event.preventDefault()
    const preview = buildPreview(grid, rowIndex, colIdx)
    if (typeof onPreview === 'function') onPreview(preview)
  }

  function bind() {
    const el = resolveContainer()
    if (!el) return
    el.addEventListener('paste', onPaste)
  }

  function unbind() {
    const el = resolveContainer()
    if (!el) return
    el.removeEventListener('paste', onPaste)
  }

  onMounted(bind)
  onBeforeUnmount(unbind)
  watch(
    () => unref(containerRef),
    (next, prev) => {
      if (prev) prev.removeEventListener('paste', onPaste)
      if (next) next.addEventListener('paste', onPaste)
    },
  )

  return { applyPaste, buildPreview, parseTsv, cleanNumber, MAX_PASTE_ROWS }
}
