// 录入默认日期：当月用今天，其他月份用当月 1 号
export function defaultDate(year, month) {
  const now = new Date()
  const day = now.getFullYear() === year && now.getMonth() + 1 === month ? now.getDate() : 1
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}
