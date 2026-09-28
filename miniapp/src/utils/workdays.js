function parseDate(value) {
  if (!value) return null
  const [year, month, day] = String(value).slice(0, 10).split('-').map(Number)
  if (!year || !month || !day) return null
  return new Date(year, month - 1, day)
}

function formatDate(date) {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function isWorkday(date, holidays) {
  const kind = holidays[formatDate(date)]
  if (kind === 'off') return false
  if (kind === 'workday') return true
  const weekday = date.getDay()
  return weekday !== 0 && weekday !== 6
}

/** 与后端一致的工作日天数预估。holidays 为 { 'YYYY-MM-DD': 'off'|'workday' }。 */
export function countLeaveDays(start, end, startHalf, endHalf, holidays = {}) {
  const startDate = parseDate(start)
  const endDate = parseDate(end)
  if (!startDate || !endDate || endDate < startDate) return 0
  if (formatDate(startDate) === formatDate(endDate) && startHalf === 'pm' && endHalf === 'am') return 0
  const workdays = []
  const cursor = new Date(startDate)
  while (cursor <= endDate) {
    if (isWorkday(cursor, holidays)) workdays.push(formatDate(cursor))
    cursor.setDate(cursor.getDate() + 1)
  }
  if (!workdays.length) return 0
  let total = workdays.length
  if (startHalf === 'pm' && workdays[0] === formatDate(startDate)) total -= 0.5
  if (endHalf === 'am' && workdays[workdays.length - 1] === formatDate(endDate)) total -= 0.5
  return total > 0 ? total : 0
}
