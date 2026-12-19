import { ElMessageBox } from 'element-plus'

const NUMERIC_KEY = /quantity|price|amount|rate$|cartons?$|weight|_cm$|cbm|^level$/

// 输入框失焦会把 "100.00" 规整成 "100"，这种不算改动
function normalize(key, value) {
  if (!NUMERIC_KEY.test(key) || value === '' || value == null) return value
  const number = Number(value)
  return Number.isFinite(number) ? number : value
}

/** 关闭或切换单据前，提醒保存没保存的内容 */
export function useUnsavedGuard({ t, canWrite, payload, save, discard }) {
  let saved = ''
  const signature = () => JSON.stringify(payload(), normalize)

  function mark() {
    saved = signature()
  }

  async function beforeLeave() {
    if (!canWrite.value || signature() === saved) return true
    try {
      await ElMessageBox.confirm(t('orderDocs.unsavedBody'), t('orderDocs.unsavedTitle'), {
        type: 'warning',
        confirmButtonText: t('orderDocs.unsavedSave'),
        cancelButtonText: t('orderDocs.unsavedDiscard'),
        distinguishCancelAndClose: true,
      })
    } catch (action) {
      if (action !== 'cancel') return false
      discard()
      return true
    }
    return Boolean(await save())
  }

  /** 有改动才保存；返回 false 表示没保存成功 */
  async function saveChanges() {
    if (!canWrite.value || signature() === saved) return true
    return Boolean(await save())
  }

  return { mark, beforeLeave, saveChanges }
}
