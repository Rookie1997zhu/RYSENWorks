const CN_NUM = ['零', '壹', '贰', '叁', '肆', '伍', '陆', '柒', '捌', '玖']
const CN_UNIT = ['', '拾', '佰', '仟']
const CN_SECTION = ['', '万', '亿']

function sectionToCn(section) {
  const text = String(section).padStart(4, '0')
  let result = ''
  let pendingZero = false
  for (let i = 0; i < 4; i += 1) {
    const digit = Number(text[i])
    if (digit === 0) {
      pendingZero = result.length > 0
      continue
    }
    if (pendingZero) result += '零'
    pendingZero = false
    result += CN_NUM[digit] + CN_UNIT[3 - i]
  }
  return result
}

/** 人民币大写。非法或超出范围时返回空字符串。 */
export function amountInWords(amount) {
  const value = Number(amount)
  if (!Number.isFinite(value) || value < 0 || value >= 1e12) return ''
  const cents = Math.round(value * 100)
  if (cents === 0) return '零元整'
  const integer = Math.floor(cents / 100)
  const jiao = Math.floor((cents % 100) / 10)
  const fen = cents % 10
  let yuan = ''
  if (integer === 0) {
    yuan = '零元'
  } else {
    const chunks = []
    let remain = integer
    while (remain > 0) {
      chunks.push(remain % 10000)
      remain = Math.floor(remain / 10000)
    }
    for (let i = chunks.length - 1; i >= 0; i -= 1) {
      const section = chunks[i]
      if (!section) {
        if (!yuan.endsWith('零')) yuan += '零'
        continue
      }
      let text = sectionToCn(section)
      if (yuan && section < 1000) text = `零${text}`
      yuan += text + CN_SECTION[i]
    }
    yuan = yuan.replace(/零+$/g, '') + '元'
  }
  if (jiao === 0 && fen === 0) return `${yuan}整`
  if (jiao === 0) return `${yuan}零${CN_NUM[fen]}分`
  return yuan + CN_NUM[jiao] + '角' + (fen ? `${CN_NUM[fen]}分` : '')
}
