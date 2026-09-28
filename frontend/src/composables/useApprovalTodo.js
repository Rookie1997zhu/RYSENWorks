import { ref } from 'vue'
import { approvalSummaryApi } from '@/api'

const INTERVAL_MS = 15000

const todoCount = ref(0)
let timerId = null
let listening = false

export async function refreshApprovalTodo() {
  try {
    const res = await approvalSummaryApi()
    todoCount.value = res.data?.todo_count || 0
  } catch {
    todoCount.value = 0
  }
}

function onVisibilityChange() {
  if (typeof document !== 'undefined' && document.hidden) return
  refreshApprovalTodo()
}

export function startApprovalTodoPolling() {
  refreshApprovalTodo()
  if (timerId == null) {
    timerId = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return
      refreshApprovalTodo()
    }, INTERVAL_MS)
  }
  if (!listening && typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', onVisibilityChange)
    listening = true
  }
}

export function stopApprovalTodoPolling() {
  if (timerId != null) {
    clearInterval(timerId)
    timerId = null
  }
  if (listening && typeof document !== 'undefined') {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    listening = false
  }
}

export function useApprovalTodo() {
  return { todoCount, refreshApprovalTodo, startApprovalTodoPolling, stopApprovalTodoPolling }
}
