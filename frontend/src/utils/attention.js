/** 看板与日程共享的临期窗口（天），与后端 REMINDER_ATTENTION_AHEAD_DAYS 默认一致 */
export const ATTENTION_AHEAD_DAYS = 7

export const ATTENTION_LEVEL = {
  OVERDUE: 'overdue',
  TODAY: 'today',
  SOON: 'soon',
}

export function attentionOffsetDays(dateKey, todayKey) {
  if (!dateKey || !todayKey) return null
  const target = new Date(`${dateKey}T00:00:00`)
  const today = new Date(`${todayKey}T00:00:00`)
  return Math.round((target - today) / 86400000)
}

export function attentionLevelFromOffset(offset, aheadDays = ATTENTION_AHEAD_DAYS) {
  if (offset == null || Number.isNaN(offset)) return null
  if (offset < 0) return ATTENTION_LEVEL.OVERDUE
  if (offset === 0) return ATTENTION_LEVEL.TODAY
  if (offset > 0 && offset <= aheadDays) return ATTENTION_LEVEL.SOON
  return null
}

export function formatAttentionOffset(t, offset) {
  if (offset == null) return ''
  if (offset < 0) return t('dashboard.overdueDays', { days: Math.abs(offset) })
  if (offset === 0) return t('dashboard.todayDue')
  return t('dashboard.daysLeft', { days: offset })
}
