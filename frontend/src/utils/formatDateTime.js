/**
 * Format datetime with current app locale (zh-CN / ko-KR).
 * @param {string|number|Date} value
 * @param {string} [localeCode] vue-i18n locale value
 */
export function formatDateTime(value, localeCode) {
  if (value == null || value === '') return ''
  const locale = localeCode === 'ko-KR' ? 'ko-KR' : 'zh-CN'
  return new Date(value).toLocaleString(locale)
}

export function resolveDateLocale(localeCode) {
  return localeCode === 'ko-KR' ? 'ko-KR' : 'zh-CN'
}
