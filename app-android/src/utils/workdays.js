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

/** 与后端一致的自然日天数。周末与法定休息日同样计入。 */
export function countLeaveDays(start, end, startHalf, endHalf) {
  const startDate = parseDate(start)
  const endDate = parseDate(end)
  if (!startDate || !endDate || endDate < startDate) return 0
  if (formatDate(startDate) === formatDate(endDate) && startHalf === 'pm' && endHalf === 'am') return 0
  const msPerDay = 24 * 60 * 60 * 1000
  let total = Math.round((endDate - startDate) / msPerDay) + 1
  if (startHalf === 'pm') total -= 0.5
  if (endHalf === 'am') total -= 0.5
  return total > 0 ? total : 0
}
