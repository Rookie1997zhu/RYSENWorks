<template>
  <div class="univer-sheet-wrap" :style="{ height: heightCss }">
    <div
      ref="hostRef"
      class="univer-sheet-host"
      @paste.capture="onPaste"
      @dragover.capture="onDragOver"
      @drop.capture="onDrop"
    />
    <div v-if="!ready" class="univer-sheet-loading" aria-live="polite">
      {{ t('sheet.loading') }}
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { loadUniverModules } from '@/composables/prefetchUniver'
import {
  columnLocked,
  columnWidth,
  createToken,
  displayText,
  ensureToken,
  imageActionAllowed,
  imageBytesOk,
  imageFieldKey,
  isGroupItem,
  itemsSnapshot,
  metaFromItems,
  plainCellValue,
  readSheetItems,
} from '@/composables/useUniverItems'

const props = defineProps({
  columns: { type: Array, default: () => [] },
  items: { type: Array, default: () => [] },
  height: { type: [Number, String], default: 360 },
  canWrite: { type: Boolean, default: false },
  blankItem: { type: Function, required: true },
  recalcRow: { type: Function, required: true },
  isGroupRow: { type: Function, default: null },
  uploadImage: { type: Function, default: null },
  clearImage: { type: Function, default: null },
})

const emit = defineEmits(['items-change'])

const { t, locale } = useI18n()
const hostRef = ref(null)
const heightCss = computed(() => (typeof props.height === 'number' ? `${props.height}px` : props.height || '360px'))

const UPLOAD_COMMAND = 'erp.command.upload-image'
const CLEAR_COMMAND = 'erp.command.clear-image'
const PAINT_CONCURRENCY = 4
const ROW_MENU_IDS = [
  'sheet.command.insert-row-before',
  'sheet.command.insert-row-after',
  'sheet.command.insert-multi-rows-above',
  'sheet.command.insert-multi-rows-after',
  'sheet.command.remove-row-confirm',
  'sheet.menu.cell-insert',
]
const COLUMN_MENU_IDS = [
  'sheet.command.insert-col-before',
  'sheet.command.insert-col-after',
  'sheet.command.insert-multi-cols-before',
  'sheet.command.insert-multi-cols-right',
  'sheet.command.remove-col-confirm',
]

let univer = null
let univerAPI = null
let workbook = null
let worksheet = null
let applyUntil = 0
let syncTimer = 0
let currentItems = []
let activeColumns = []
let paintedImages = new Map()
let disposed = false
let paintGeneration = 0
const ready = shallowRef(false)

const bridge = {
  get canWrite() {
    return props.canWrite
  },
}

function columnSignature(columns) {
  return (columns || [])
    .map((column) => [column.key, column.type, column.imageKey || '', column.groupEditable ? '1' : '0'].join(':'))
    .join('|')
}

function isApplying() {
  return Date.now() < applyUntil
}

function beginApply() {
  applyUntil = Date.now() + 500
}

function endApply() {
  applyUntil = Date.now() + 80
}

function sheetColumns() {
  return activeColumns.length ? activeColumns : props.columns || []
}

function cloneItems(items) {
  return (items || []).map((item) => ({ ...props.blankItem(), ...item, _sheetToken: ensureToken(item) }))
}

function headerStyle() {
  return { bl: 1, bg: { rgb: '#f4f6f8' }, tb: 3, fs: 11 }
}

function groupStyle() {
  return { bl: 1, bg: { rgb: '#eef3f8' } }
}

function buildWorkbookData(items, columns) {
  const columnCount = columns.length + 1
  const rowCount = Math.max(items.length + 40, 60)
  const cellData = { 0: {} }
  const columnData = { 0: { w: 20, hd: 1 } }
  const rowData = { 0: { h: 40 } }
  const hasImage = columns.some((column) => column.type === 'image')
  cellData[0][0] = { v: '' }
  columns.forEach((column, index) => {
    const label = String(column.label || '').replace(/\n/g, '\n')
    cellData[0][index + 1] = { v: label, s: headerStyle() }
    columnData[index + 1] = { w: columnWidth(column) }
  })
  items.forEach((item, index) => {
    const token = ensureToken(item)
    item._sheetToken = token
    const rowIndex = index + 1
    cellData[rowIndex] = { 0: { v: token } }
    columns.forEach((column, columnIndex) => {
      if (column.type === 'image') return
      const text = column.type === 'computed' || columnLocked(column, item, true, props.isGroupRow)
        ? displayText(column, item, index)
        : item[column.key] == null ? '' : String(item[column.key])
      if (text === '') return
      const style = isGroupItem(item, props.isGroupRow) ? groupStyle() : null
      cellData[rowIndex][columnIndex + 1] = style ? { v: text, s: style } : { v: text }
    })
    if (hasImage || isGroupItem(item, props.isGroupRow)) rowData[rowIndex] = { h: hasImage ? 64 : 28 }
  })
  const freezeColumns = Math.min(3, columnCount)
  return {
    id: `erp-sheet-${Date.now()}`,
    name: 'Items',
    sheetOrder: ['items'],
    sheets: {
      items: {
        id: 'items',
        name: 'Items',
        rowCount,
        columnCount,
        defaultColumnWidth: 120,
        defaultRowHeight: hasImage ? 64 : 28,
        freeze: { startRow: 1, startColumn: freezeColumns, xSplit: freezeColumns, ySplit: 1 },
        cellData,
        columnData,
        rowData,
      },
    },
  }
}

function activeWorksheet() {
  return workbook?.getActiveSheet?.() || worksheet
}

function plainAt(sheet, row, column) {
  const range = sheet.getRange(row, column)
  return plainCellValue(range.getCellData?.() || null)
}

function collectRows(sheet, columns) {
  const last = Math.min(sheet.getLastRow?.() || 0, sheet.getMaxRows?.() || 0)
  const rows = []
  let lastContent = 0
  for (let row = 1; row <= last; row += 1) {
    const cells = [plainAt(sheet, row, 0)]
    let any = Boolean(String(cells[0] || '').trim())
    for (let column = 0; column < columns.length; column += 1) {
      const value = plainAt(sheet, row, column + 1)
      cells.push(value)
      if (value !== '' && value != null) any = true
    }
    if (any) lastContent = row
    rows.push(cells)
  }
  return rows.slice(0, lastContent)
}

function writeCell(sheet, row, column, value) {
  sheet.getRange(row, column).setValue(value == null ? '' : value)
}

function clearCell(sheet, row, column) {
  if (!sheet || !univerAPI || !workbook) return
  univerAPI.executeCommand('sheet.command.set-range-values', {
    unitId: workbook.getId(),
    subUnitId: sheet.getSheetId(),
    range: { startRow: row, endRow: row, startColumn: column, endColumn: column },
    value: { v: null, p: null },
  })
}

async function runPool(tasks, limit) {
  if (!tasks.length) return
  let cursor = 0
  const workerCount = Math.min(limit, tasks.length)
  await Promise.all(Array.from({ length: workerCount }, async () => {
    while (cursor < tasks.length) {
      const index = cursor
      cursor += 1
      await tasks[index]()
    }
  }))
}

async function paintImages(items, columns, generation) {
  const sheet = activeWorksheet()
  if (!sheet) return
  beginApply()
  const nextPainted = new Map()
  const tasks = []
  try {
    for (let index = 0; index < items.length; index += 1) {
      if (disposed || generation !== paintGeneration) return
      const item = items[index]
      for (let columnIndex = 0; columnIndex < columns.length; columnIndex += 1) {
        const column = columns[columnIndex]
        if (column.type !== 'image') continue
        const key = imageFieldKey(column)
        const url = item?.[`${key}_url`] || ''
        const paintKey = `${item._sheetToken}:${column.key}`
        if (!url) {
          if (paintedImages.get(paintKey)) clearCell(sheet, index + 1, columnIndex + 1)
          continue
        }
        nextPainted.set(paintKey, url)
        if (paintedImages.get(paintKey) === url) continue
        const row = index + 1
        const col = columnIndex + 1
        tasks.push(async () => {
          if (disposed || generation !== paintGeneration) return
          try {
            await sheet.getRange(row, col).insertCellImageAsync(url)
          } catch (error) {
            console.error('[univer] cell image failed', error)
          }
        })
      }
    }
    await runPool(tasks, PAINT_CONCURRENCY)
    if (disposed || generation !== paintGeneration) return
    paintedImages = nextPainted
  } finally {
    if (generation === paintGeneration) endApply()
  }
}

function schedulePaint(items, columns) {
  paintGeneration += 1
  const generation = paintGeneration
  return paintImages(items, columns, generation).catch((error) => {
    console.error('[univer] paintImages failed', error)
  })
}

function publish(items) {
  currentItems = items
  if (itemsSnapshot(items) === itemsSnapshot(props.items)) return
  emit('items-change', items.map((item) => ({ ...item })))
}

function syncFromSheet() {
  if (disposed || isApplying() || !activeWorksheet()) return
  const columns = sheetColumns()
  const sheet = activeWorksheet()
  const rows = collectRows(sheet, columns)
  const result = readSheetItems({
    rows,
    columns,
    meta: metaFromItems(currentItems, columns),
    blankItem: props.blankItem,
    recalcRow: props.recalcRow,
    isGroupRow: props.isGroupRow,
  })
  beginApply()
  try {
    for (const edit of result.tokenEdits) writeCell(sheet, edit.rowIndex + 1, 0, edit.token)
    for (const clear of result.imageClears) clearCell(sheet, clear.rowIndex + 1, clear.columnIndex + 1)
    result.items.forEach((item, index) => {
      columns.forEach((column, columnIndex) => {
        if (column.type !== 'computed' && !columnLocked(column, item, true, props.isGroupRow)) return
        if (column.type === 'image') return
        const next = displayText(column, item, index)
        const current = String(plainAt(sheet, index + 1, columnIndex + 1) ?? '')
        if (current !== next) writeCell(sheet, index + 1, columnIndex + 1, next)
      })
    })
  } finally {
    endApply()
  }
  publish(result.items)
}

function scheduleSync() {
  if (isApplying() || disposed) return
  window.clearTimeout(syncTimer)
  syncTimer = window.setTimeout(syncFromSheet, 40)
}

async function mountWorkbook(items) {
  if (!univerAPI || disposed) return
  beginApply()
  paintedImages = new Map()
  const columns = props.columns || []
  activeColumns = columns.slice()
  const prepared = cloneItems(items)
  prepared.forEach((item) => props.recalcRow(item))
  paintGeneration += 1
  const generation = paintGeneration
  if (workbook) {
    univerAPI.disposeUnit(workbook.getId())
    workbook = null
    worksheet = null
  }
  workbook = univerAPI.createWorkbook(buildWorkbookData(prepared, columns))
  worksheet = workbook.getActiveSheet()
  worksheet.hideColumns?.(0, 1)
  currentItems = prepared
  endApply()
  // 网格先可交互；插图后台进行，旧 generation 任务自动作废
  paintImages(prepared, columns, generation).catch((error) => {
    console.error('[univer] paintImages failed', error)
  })
}

function flush() {
  window.clearTimeout(syncTimer)
  if (!isApplying()) syncFromSheet()
  return currentItems.map((item) => ({ ...item }))
}

async function reload(items) {
  await mountWorkbook(items || props.items || [])
}

async function appendRows(rows) {
  flush()
  const prepared = (rows || []).map((row) => {
    const item = { ...props.blankItem(), ...row, _sheetToken: createToken(row) }
    props.recalcRow(item)
    return item
  })
  const next = currentItems.concat(prepared)
  await mountWorkbook(next)
  publish(currentItems)
}

function selectedCell() {
  const sheet = activeWorksheet()
  const range = sheet?.getActiveRange?.()
  if (!range) return null
  return { sheet, row: range.getRow(), column: range.getColumn() }
}

function columnAt(columnIndex) {
  if (columnIndex <= 0) return null
  return sheetColumns()[columnIndex - 1] || null
}

function rowAt(rowIndex) {
  if (rowIndex <= 0) return null
  return currentItems[rowIndex - 1] || null
}

async function uploadFileAt(rowIndex, columnIndex, file) {
  const checked = imageBytesOk(file)
  if (!checked.ok) {
    ElMessage.error(checked.reason === 'size' ? t('sheet.imageTooLarge') : t('sheet.imageType'))
    return
  }
  const column = columnAt(columnIndex)
  if (!column || column.type !== 'image') return
  flush()
  let item = rowAt(rowIndex)
  if (!item) {
    const blank = props.blankItem()
    blank._sheetToken = createToken(blank)
    await appendRows([blank])
    item = currentItems[currentItems.length - 1]
    rowIndex = currentItems.length
  }
  if (!item || !imageActionAllowed(column, item, props.canWrite, props.isGroupRow)) return
  if (typeof props.uploadImage !== 'function') return
  const token = item._sheetToken
  await props.uploadImage(item, file, column)
  const key = imageFieldKey(column)
  const live = currentItems.find((row) => row._sheetToken === token) || item
  if (live !== item) {
    live[`${key}_id`] = item[`${key}_id`]
    live[`${key}_url`] = item[`${key}_url`]
  }
  paintedImages.delete(`${token}:${column.key}`)
  await schedulePaint(currentItems, sheetColumns())
  publish(currentItems)
}

async function clearImageAt(rowIndex, columnIndex) {
  const column = columnAt(columnIndex)
  const item = rowAt(rowIndex)
  if (!column || column.type !== 'image' || !item) return
  if (!imageActionAllowed(column, item, props.canWrite, props.isGroupRow)) return
  if (typeof props.clearImage === 'function') props.clearImage(item, column)
  else {
    const key = imageFieldKey(column)
    item[`${key}_id`] = null
    item[`${key}_url`] = ''
  }
  paintedImages.delete(`${item._sheetToken}:${column.key}`)
  beginApply()
  try {
    clearCell(activeWorksheet(), rowIndex, columnIndex)
  } finally {
    endApply()
  }
  publish(currentItems.map((row) => ({ ...row })))
}

function imageFilesFromList(list) {
  const files = []
  for (const file of list || []) {
    if (file && String(file.type || '').startsWith('image/')) files.push(file)
  }
  return files
}

function onPaste(event) {
  if (!props.canWrite) return
  const items = event.clipboardData?.items
  if (!items) return
  const files = []
  for (const item of items) {
    if (item.kind === 'file' && String(item.type || '').startsWith('image/')) {
      const file = item.getAsFile()
      if (file) files.push(file)
    }
  }
  if (!files.length) return
  const cell = selectedCell()
  const column = cell ? columnAt(cell.column) : null
  // 有图片文件时拦截默认粘贴，避免 Univer 把 base64 写进格子
  event.preventDefault()
  event.stopPropagation()
  if (!cell || !column || column.type !== 'image') {
    ElMessage.warning(t('sheet.pasteImageOnColumn'))
    return
  }
  uploadFileAt(cell.row, cell.column, files[0]).catch((error) => {
    ElMessage.error(error?.message || t('sheet.imageType'))
  })
}

function onDragOver(event) {
  const files = imageFilesFromList(event.dataTransfer?.files)
  if (!files.length) return
  event.preventDefault()
}

function onDrop(event) {
  const files = imageFilesFromList(event.dataTransfer?.files)
  if (!files.length) return
  event.preventDefault()
  event.stopPropagation()
  if (!props.canWrite) return
  const cell = selectedCell()
  const column = cell ? columnAt(cell.column) : null
  if (!cell || !column || column.type !== 'image') return
  uploadFileAt(cell.row, cell.column, files[0]).catch((error) => {
    ElMessage.error(error?.message || t('sheet.imageType'))
  })
}

function menuHidden(canWrite) {
  const hidden = {}
  for (const id of COLUMN_MENU_IDS) hidden[id] = { hidden: true }
  for (const id of ROW_MENU_IDS) hidden[id] = { hidden: !canWrite }
  hidden[UPLOAD_COMMAND] = { hidden: !canWrite }
  hidden[CLEAR_COMMAND] = { hidden: !canWrite }
  return hidden
}

function registerMenus() {
  const injector = univer.__getInjector()
  const commandService = injector.get(ICommandService)
  const menuManager = injector.get(IMenuManagerService)
  commandService.registerCommand({
    id: UPLOAD_COMMAND,
    type: CommandType.COMMAND,
    handler: async () => {
      if (!bridge.canWrite) return false
      const cell = selectedCell()
      const column = cell ? columnAt(cell.column) : null
      if (!cell || !column || column.type !== 'image') return false
      const input = document.createElement('input')
      input.type = 'file'
      input.accept = 'image/*'
      input.style.display = 'none'
      document.body.appendChild(input)
      input.addEventListener('change', () => {
        const file = input.files?.[0]
        input.remove()
        if (!file) return
        uploadFileAt(cell.row, cell.column, file).catch((error) => {
          ElMessage.error(error?.message || t('sheet.imageType'))
        })
      }, { once: true })
      input.click()
      return true
    },
  })
  commandService.registerCommand({
    id: CLEAR_COMMAND,
    type: CommandType.COMMAND,
    handler: () => {
      if (!bridge.canWrite) return false
      const cell = selectedCell()
      if (!cell) return false
      clearImageAt(cell.row, cell.column)
      return true
    },
  })
  const menuItem = (id, title) => () => ({
    id,
    type: MenuItemType.BUTTON,
    title,
  })
  menuManager.mergeMenu({
    [ContextMenuPosition.MAIN_AREA]: {
      [ContextMenuGroup.OTHERS]: {
        [UPLOAD_COMMAND]: { order: 0, menuItemFactory: menuItem(UPLOAD_COMMAND, 'erpSheet.uploadImage') },
        [CLEAR_COMMAND]: { order: 1, menuItemFactory: menuItem(CLEAR_COMMAND, 'erpSheet.clearImage') },
      },
    },
  })
  menuManager.updateMenuConfig?.(menuHidden(props.canWrite))
}

function guardStructure() {
  const injector = univer.__getInjector()
  const commandService = injector.get(ICommandService)
  commandService.beforeCommandExecuted((command) => {
    const id = command?.id || ''
    if (id.startsWith('sheet.command.insert-col') || id.startsWith('sheet.command.remove-col') || id.includes('insert-multi-cols')) {
      throw new CanceledError()
    }
    if (!bridge.canWrite && (id.includes('insert-row') || id.includes('remove-row') || id.includes('insert-multi-rows'))) {
      throw new CanceledError()
    }
    const range = command?.params?.range
    if (range && range.startRow <= 0 && (id.includes('remove-row') || id.includes('remove-rows'))) {
      throw new CanceledError()
    }
  })
}

function bindEvents() {
  univerAPI.addEvent(univerAPI.Event.BeforeSheetEditStart, (params) => {
    if (params.row <= 0 || params.column <= 0) {
      params.cancel = true
      return
    }
    const column = columnAt(params.column)
    const item = rowAt(params.row)
    const row = item || props.blankItem()
    if (columnLocked(column, row, props.canWrite, props.isGroupRow)) params.cancel = true
  })
  univerAPI.addEvent(univerAPI.Event.SheetValueChanged, () => {
    scheduleSync()
  })
  univerAPI.addEvent(univerAPI.Event.CommandExecuted, (event) => {
    const id = event?.id || ''
    if (isApplying()) return
    if (id.includes('row') || id.includes('paste') || id.includes('auto-fill') || id.includes('move-range')) {
      scheduleSync()
    }
  })
}

async function boot() {
  const host = hostRef.value
  if (!host) return
  const {
    presets,
    sheetsCore,
    sheetsDrawing,
    coreLocale,
    drawingLocale,
    isKo,
  } = await loadUniverModules(locale.value)
  if (disposed || !hostRef.value) return
  const {
    createUniver,
    LocaleType,
    mergeLocales,
    CommandType: commandType,
    ICommandService: commandToken,
    CanceledError: canceled,
  } = presets
  const {
    UniverSheetsCorePreset,
    IMenuManagerService: menuToken,
    MenuItemType: menuType,
    ContextMenuGroup: menuGroup,
    ContextMenuPosition: menuPosition,
  } = sheetsCore
  const { UniverSheetsDrawingPreset } = sheetsDrawing
  CommandType = commandType
  ICommandService = commandToken
  CanceledError = canceled
  IMenuManagerService = menuToken
  MenuItemType = menuType
  ContextMenuGroup = menuGroup
  ContextMenuPosition = menuPosition
  const extraZh = { erpSheet: { uploadImage: '上传图片', clearImage: '清除图片' } }
  const extraKo = { erpSheet: { uploadImage: '사진 업로드', clearImage: '사진 지우기' } }
  const lang = isKo ? LocaleType.KO_KR : LocaleType.ZH_CN
  const localePack = isKo
    ? mergeLocales(coreLocale.default, drawingLocale.default, extraKo)
    : mergeLocales(coreLocale.default, drawingLocale.default, extraZh)
  const created = createUniver({
    locale: lang,
    locales: {
      [lang]: localePack,
    },
    presets: [
      UniverSheetsCorePreset({
        container: hostRef.value,
        header: false,
        toolbar: false,
        formulaBar: false,
        footer: false,
        contextMenu: true,
      }),
      UniverSheetsDrawingPreset(),
    ],
  })
  univer = created.univer
  univerAPI = created.univerAPI
  registerMenus()
  guardStructure()
  bindEvents()
  await mountWorkbook(props.items || [])
  ready.value = true
}

let CommandType = null
let ICommandService = null
let CanceledError = null
let IMenuManagerService = null
let MenuItemType = null
let ContextMenuGroup = null
let ContextMenuPosition = null

watch(
  () => columnSignature(props.columns),
  async (next, prev) => {
    if (!ready.value || !prev || next === prev) return
    if (isApplying()) {
      activeColumns = (props.columns || []).slice()
      return
    }
    const kept = flush()
    await mountWorkbook(kept)
  },
)

watch(
  () => props.canWrite,
  (canWrite) => {
    if (!univer) return
    univer.__getInjector().get(IMenuManagerService).updateMenuConfig?.(menuHidden(canWrite))
  },
)

onMounted(() => {
  boot().catch((error) => {
    console.error('[univer] boot failed', error)
  })
})

onBeforeUnmount(() => {
  disposed = true
  paintGeneration += 1
  window.clearTimeout(syncTimer)
  try {
    univer?.dispose?.()
  } catch (error) {
    console.error('[univer] dispose failed', error)
  }
  univer = null
  univerAPI = null
  workbook = null
  worksheet = null
})

defineExpose({ reload, appendRows, flush })
</script>

<style scoped>
.univer-sheet-wrap {
  position: relative;
  width: 100%;
  min-height: 240px;
}
.univer-sheet-host {
  width: 100%;
  height: 100%;
  min-height: 240px;
  border: 1px solid var(--el-border-color, #dcdfe6);
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}
.univer-sheet-loading {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.82);
  color: var(--el-text-color-secondary, #909399);
  font-size: 14px;
  pointer-events: none;
  z-index: 2;
}
</style>
