/**
 * 明细行与 Univer 工作表之间的转换。
 * 工作表只负责显示和编辑；业务字段仍回到各面板的 items。
 * 最左列是隐藏的行标识，用来在插入、删除、复制后对回 id、图片和库存引用。
 */

const MAX_IMAGE_BYTES = 20 * 1024 * 1024

let tokenSerial = 0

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

export function imageFieldKey(column) {
  return column?.imageKey || 'image'
}

export function isGroupItem(row, isGroupRow) {
  if (typeof isGroupRow === 'function') return Boolean(isGroupRow(row))
  return row?.row_type === 'group'
}

/**
 * 这一格是否禁止用户改。计算列、图片列、分组行里未放开的列都锁住。
 * 图片列禁止打字，不等于禁止上传/清除；上传走 imageActionAllowed。
 */
export function columnLocked(column, row, canWrite, isGroupRow) {
  if (!canWrite) return true
  if (!column) return true
  if (column.type === 'computed' || column.type === 'image') return true
  if (row && isGroupItem(row, isGroupRow) && !column.groupEditable) return true
  return column.type !== 'text' && column.type !== 'number'
}

/** 图片列是否允许上传或清除。有写权限、非分组行即可。 */
export function imageActionAllowed(column, row, canWrite, isGroupRow) {
  if (!canWrite) return false
  if (!column || column.type !== 'image') return false
  if (row && isGroupItem(row, isGroupRow)) return false
  return true
}

export function createToken(item = {}) {
  tokenSerial += 1
  const idPart = item.id ? `id:${item.id}` : `tmp:${tokenSerial}-${Math.random().toString(36).slice(2, 8)}`
  const typePart = item.row_type || 'item'
  return `${idPart}|${typePart}`
}

export function parseToken(token) {
  const text = String(token || '')
  const splitAt = text.indexOf('|')
  const idPart = splitAt === -1 ? text : text.slice(0, splitAt)
  const typePart = splitAt === -1 ? '' : text.slice(splitAt + 1)
  let id = null
  if (idPart.startsWith('id:')) {
    const raw = idPart.slice(3)
    const numeric = Number(raw)
    id = raw !== '' && Number.isFinite(numeric) ? numeric : raw
  }
  return {
    id,
    row_type: typePart || 'item',
    temporary: !idPart.startsWith('id:'),
  }
}

export function ensureToken(item) {
  if (item?._sheetToken) return item._sheetToken
  return createToken(item)
}

/** 不在列定义里的字段留在行上，不写进可见格子。 */
export function hiddenFields(item, columns) {
  const visible = new Set((columns || []).map((column) => column.key))
  const hidden = {}
  for (const [key, value] of Object.entries(item || {})) {
    if (key.startsWith('_')) continue
    if (visible.has(key)) continue
    hidden[key] = value
  }
  return hidden
}

/** 整行复制带出重复标识时，后出现的行当新行，不带走图片，也不复用 id。 */
export function stripCopiedIdentity(hidden, columns) {
  const next = { ...hidden, id: null }
  for (const column of columns || []) {
    if (column.type !== 'image') continue
    const key = imageFieldKey(column)
    next[`${key}_id`] = null
    next[`${key}_url`] = ''
  }
  return next
}

export function displayText(column, row, index) {
  if (typeof column.display === 'function') {
    const shown = column.display(row, index)
    return shown == null ? '' : String(shown)
  }
  const value = row?.[column.key]
  return value == null ? '' : String(value)
}

export function columnWidth(column) {
  const width = Number(column.width || column.minWidth || 120)
  return Number.isFinite(width) && width > 0 ? width : 120
}

/**
 * 把工作表数据区读回 items。rows 不含表头，第 0 列是行标识。
 * meta 是标识到隐藏字段的映射，来自当前 items。
 */
export function readSheetItems({ rows, columns, meta, blankItem, recalcRow, isGroupRow }) {
  const seen = new Set()
  const items = []
  const tokenEdits = []
  const imageClears = []
  const list = Array.isArray(rows) ? rows : []

  list.forEach((cells, index) => {
    const rawToken = String(cells?.[0] ?? '').trim()
    const duplicated = Boolean(rawToken) && seen.has(rawToken)
    if (rawToken) seen.add(rawToken)

    const parsed = parseToken(rawToken)
    const sourceHidden = rawToken ? meta?.get(rawToken) || {} : {}
    const hidden = duplicated ? stripCopiedIdentity(sourceHidden, columns) : { ...sourceHidden }
    const token = !rawToken || duplicated ? createToken({ row_type: parsed.row_type || hidden.row_type || 'item' }) : rawToken
    if (!rawToken || duplicated || token !== rawToken) {
      tokenEdits.push({ rowIndex: index, token })
    }
    if (duplicated) {
      for (let columnIndex = 0; columnIndex < columns.length; columnIndex += 1) {
        if (columns[columnIndex].type === 'image') imageClears.push({ rowIndex: index, columnIndex })
      }
    }

    const row = typeof blankItem === 'function' ? blankItem() : {}
    Object.assign(row, hidden)
    row._sheetToken = token
    row.row_type = parsed.row_type || row.row_type || 'item'
    if (duplicated || parsed.temporary) row.id = null
    else if (parsed.id != null) row.id = parsed.id

    columns.forEach((column, columnIndex) => {
      if (columnLocked(column, row, true, isGroupRow)) return
      const raw = cells?.[columnIndex + 1]
      if (column.type === 'number') {
        const cleaned = cleanNumber(raw)
        row[column.key] = cleaned.ok ? cleaned.value : ''
        return
      }
      row[column.key] = raw == null ? '' : String(raw)
    })

    if (typeof recalcRow === 'function') recalcRow(row)
    items.push(row)
  })

  return { items, tokenEdits, imageClears }
}

export function itemsSnapshot(items) {
  return JSON.stringify(
    (items || []).map((row) => {
      const copy = {}
      for (const [key, value] of Object.entries(row || {})) {
        if (key.startsWith('_')) continue
        copy[key] = value
      }
      return copy
    }),
  )
}

export function metaFromItems(items, columns) {
  const meta = new Map()
  for (const item of items || []) {
    if (!item?._sheetToken) continue
    meta.set(item._sheetToken, hiddenFields(item, columns))
  }
  return meta
}

export function plainCellValue(cell) {
  if (!cell) return ''
  if (cell.p && (cell.v == null || cell.v === '')) return ''
  const value = cell.f ? cell.v : cell.v
  if (value == null) return ''
  if (typeof value === 'object') return ''
  return value
}

export function imageBytesOk(file) {
  if (!file) return { ok: false, reason: 'type' }
  const type = String(file.type || '')
  if (type && !type.startsWith('image/')) return { ok: false, reason: 'type' }
  if (file.size > MAX_IMAGE_BYTES) return { ok: false, reason: 'size' }
  return { ok: true, reason: '' }
}

export const IMAGE_MAX_BYTES = MAX_IMAGE_BYTES
