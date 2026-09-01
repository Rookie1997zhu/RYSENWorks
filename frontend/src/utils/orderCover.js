/**
 * Extract the first <img src> from HTML (order image zone cover).
 */
export function extractFirstImageSrc(html) {
  if (!html || typeof html !== 'string') return ''
  const match = html.match(/<img\b[^>]*?\bsrc\s*=\s*(['"])(.*?)\1/i)
  return match?.[2]?.trim() || ''
}
