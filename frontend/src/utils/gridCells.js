/**
 * 明细表单元格 DOM 定位工具（无框架依赖）。
 * 限定在 .el-table__body-wrapper 内查询，避免 fixed 列复制 DOM 时重复命中。
 */

export function bodyRoot(containerEl) {
  if (!containerEl) return null
  return (
    containerEl.querySelector('.el-table__body-wrapper') ||
    containerEl.querySelector('.el-table__body') ||
    containerEl
  )
}

/**
 * @param {HTMLElement|null} containerEl
 * @returns {HTMLElement[][]}
 */
export function collectCells(containerEl) {
  const root = bodyRoot(containerEl)
  if (!root) return []
  const rows = root.querySelectorAll('tbody tr')
  const matrix = []
  rows.forEach((tr) => {
    const inputs = Array.from(
      tr.querySelectorAll('input:not([disabled]), textarea:not([disabled])'),
    ).filter((el) => {
      // 跳过隐藏或不可见输入
      if (el.offsetParent === null && el.type !== 'hidden') {
        const style = window.getComputedStyle(el)
        if (style.display === 'none' || style.visibility === 'hidden') return false
      }
      if (el.type === 'hidden' || el.type === 'file') return false
      return true
    })
    matrix.push(inputs)
  })
  return matrix
}

/**
 * @param {HTMLElement[][]} matrix
 * @returns {{ rowIndex: number, colIndex: number } | null}
 */
export function locateActive(matrix) {
  const active = document.activeElement
  if (!active) return null
  for (let r = 0; r < matrix.length; r += 1) {
    const row = matrix[r]
    for (let c = 0; c < row.length; c += 1) {
      if (row[c] === active || row[c].contains?.(active)) {
        return { rowIndex: r, colIndex: c }
      }
    }
  }
  return null
}

/**
 * @param {HTMLElement[][]} matrix
 * @param {number} rowIndex
 * @param {number} colIndex
 */
export function focusCell(matrix, rowIndex, colIndex) {
  const row = matrix[rowIndex]
  if (!row || !row.length) return
  const col = Math.max(0, Math.min(colIndex, row.length - 1))
  const el = row[col]
  if (!el) return
  el.focus()
  try {
    el.select?.()
  } catch {
    /* ignore */
  }
  el.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}

/**
 * 按 data-sheet-col / data-sheet-row 定位单元格。
 * @param {HTMLElement|null} containerEl
 * @returns {HTMLElement[]}
 */
export function collectSheetCells(containerEl) {
  const root = bodyRoot(containerEl)
  if (!root) return []
  return Array.from(root.querySelectorAll('.sheet-cell[data-sheet-col]'))
}

/**
 * @param {HTMLElement|null} el
 * @returns {HTMLElement|null}
 */
export function sheetCellFromEventTarget(el) {
  if (!el || typeof el.closest !== 'function') return null
  return el.closest('.sheet-cell[data-sheet-col]')
}

/**
 * @param {HTMLElement|null} containerEl
 * @returns {{ rowIndex: number, colKey: string, el: HTMLElement } | null}
 */
export function locateSheetCell(containerEl) {
  const active = document.activeElement
  const cell = sheetCellFromEventTarget(active)
  if (!cell) return null
  const root = bodyRoot(containerEl)
  if (root && !root.contains(cell)) return null
  const rowIndex = Number(cell.dataset.sheetRow)
  const colKey = cell.dataset.sheetCol || ''
  if (!Number.isFinite(rowIndex) || !colKey) return null
  return { rowIndex, colKey, el: cell }
}

/**
 * @param {HTMLElement|null} containerEl
 * @param {number} rowIndex
 * @param {string} colKey
 */
export function findSheetCell(containerEl, rowIndex, colKey) {
  const root = bodyRoot(containerEl)
  if (!root) return null
  return root.querySelector(
    `.sheet-cell[data-sheet-row="${rowIndex}"][data-sheet-col="${cssEscape(colKey)}"]`,
  )
}

function cssEscape(value) {
  if (typeof CSS !== 'undefined' && CSS.escape) return CSS.escape(value)
  return String(value).replace(/["\\]/g, '\\$&')
}

/**
 * @param {Array<{key: string, type?: string, groupEditable?: boolean}>} columns
 * @param {string} key
 */
export function columnIndex(columns, key) {
  return columns.findIndex((col) => col.key === key)
}

/**
 * 该列在这一行是否允许写入。
 */
export function columnWritable(col, row, skipRow) {
  if (!col) return false
  if (col.type === 'computed' || col.type === 'image') return false
  if (row && typeof skipRow === 'function' && skipRow(row, 0) && !col.groupEditable) return false
  return col.type === 'text' || col.type === 'number'
}

/**
 * 在矩阵中相对当前格移动，返回新坐标或 null。
 */
export function moveInMatrix(matrix, rowIndex, colIndex, dRow, dCol) {
  if (!matrix.length) return null
  let r = rowIndex
  let c = colIndex

  if (dCol !== 0) {
    c += dCol
    while (r >= 0 && r < matrix.length) {
      const row = matrix[r]
      if (c >= 0 && c < row.length) return { rowIndex: r, colIndex: c }
      if (dCol > 0) {
        r += 1
        c = 0
      } else {
        r -= 1
        if (r >= 0) c = (matrix[r]?.length || 1) - 1
      }
    }
    return null
  }

  if (dRow !== 0) {
    r += dRow
    while (r >= 0 && r < matrix.length) {
      const row = matrix[r]
      if (row.length) {
        const nextCol = Math.min(c, row.length - 1)
        return { rowIndex: r, colIndex: nextCol }
      }
      r += dRow
    }
    return null
  }

  return { rowIndex: r, colIndex: c }
}
