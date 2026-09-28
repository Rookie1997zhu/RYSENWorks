import { unref } from 'vue'

const MAX_STEPS = 50

/**
 * 明细表批量操作的撤销 / 重做。单格打字不进入这里。
 * @param {object} options
 * @param {import('vue').Ref|Array|Function} options.items
 * @param {(row: object) => void} [options.recalcRow]
 */
export function useSheetHistory(options) {
  const { items, recalcRow } = options
  const undoStack = []
  const redoStack = []

  function resolveItems() {
    const value = typeof items === 'function' ? items() : unref(items)
    return Array.isArray(value) ? value : null
  }

  function cloneList() {
    const list = resolveItems()
    if (!list) return []
    return JSON.parse(JSON.stringify(list))
  }

  function restore(snap) {
    const list = resolveItems()
    if (!list || !snap) return
    list.splice(0, list.length, ...snap.map((row) => ({ ...row })))
    if (typeof recalcRow === 'function') {
      list.forEach((row) => recalcRow(row))
    }
  }

  /** 在改数据之前调用。 */
  function push() {
    undoStack.push(cloneList())
    if (undoStack.length > MAX_STEPS) undoStack.shift()
    redoStack.length = 0
  }

  function undo() {
    if (!undoStack.length) return false
    redoStack.push(cloneList())
    restore(undoStack.pop())
    return true
  }

  function redo() {
    if (!redoStack.length) return false
    undoStack.push(cloneList())
    restore(redoStack.pop())
    return true
  }

  function clear() {
    undoStack.length = 0
    redoStack.length = 0
  }

  /** 上传失败等场景丢掉刚刚压入、但数据没变的一步。 */
  function discard() {
    undoStack.pop()
  }

  return { push, undo, redo, clear, discard }
}
