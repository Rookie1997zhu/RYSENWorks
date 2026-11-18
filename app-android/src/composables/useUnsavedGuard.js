import { ref } from 'vue'

/**
 * 表单未保存返回保护：先拦系统返回，确认后再放行。
 */
export function useUnsavedGuard() {
  const dirty = ref(false)
  let allowLeave = false

  function markDirty() {
    dirty.value = true
  }

  function markClean() {
    dirty.value = false
  }

  function confirmLeave(title, content) {
    return new Promise((resolve) => {
      if (!dirty.value) {
        resolve(true)
        return
      }
      uni.showModal({
        title,
        content,
        success(res) {
          resolve(Boolean(res.confirm))
        },
        fail() {
          resolve(false)
        },
      })
    })
  }

  /**
   * 在页面 onBackPress 中调用。返回 true 表示已拦截。
   */
  function onBackPressHandler({ title, content }) {
    if (allowLeave || !dirty.value) return false
    confirmLeave(title, content).then((ok) => {
      if (!ok) return
      allowLeave = true
      dirty.value = false
      uni.navigateBack({
        fail() {
          allowLeave = false
        },
      })
    })
    return true
  }

  return {
    dirty,
    markDirty,
    markClean,
    confirmLeave,
    onBackPressHandler,
  }
}
