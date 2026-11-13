/** Univer 模块预取 / 与 boot 共用的动态 import，不 createUniver。 */

let prefetchPromise = null

export function isKoLocale(locale) {
  return String(locale || '').toLowerCase().startsWith('ko')
}

/**
 * 并行拉取 presets、drawing、CSS 与当前语言 locale。
 * @param {string} locale vue-i18n locale
 */
export async function loadUniverModules(locale) {
  const ko = isKoLocale(locale)
  const [
    presets,
    sheetsCore,
    sheetsDrawing,
    ,
    ,
    coreLocale,
    drawingLocale,
  ] = await Promise.all([
    import('@univerjs/presets'),
    import('@univerjs/preset-sheets-core'),
    import('@univerjs/preset-sheets-drawing'),
    import('@univerjs/preset-sheets-core/lib/index.css'),
    import('@univerjs/preset-sheets-drawing/lib/index.css'),
    ko
      ? import('@univerjs/preset-sheets-core/locales/ko-KR')
      : import('@univerjs/preset-sheets-core/locales/zh-CN'),
    ko
      ? import('@univerjs/preset-sheets-drawing/locales/ko-KR')
      : import('@univerjs/preset-sheets-drawing/locales/zh-CN'),
  ])
  return { presets, sheetsCore, sheetsDrawing, coreLocale, drawingLocale, isKo: ko }
}

/** 幂等预取：组件 chunk + Univer 依赖；失败可重试。 */
export function prefetchUniver(locale) {
  if (prefetchPromise) return prefetchPromise
  prefetchPromise = Promise.all([
    import('@/components/UniverSheet.vue'),
    loadUniverModules(locale || 'zh-CN'),
  ]).catch((error) => {
    prefetchPromise = null
    console.error('[univer] prefetch failed', error)
    throw error
  })
  return prefetchPromise
}
