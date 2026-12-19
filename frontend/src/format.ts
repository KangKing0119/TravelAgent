export function money(amount: number, currency = 'CNY') {
  return new Intl.NumberFormat('zh-CN', {
    style: 'currency',
    currency,
    maximumFractionDigits: 0,
    minimumFractionDigits: 0,
  }).format(amount)
}

export function normalizeCityQuery(value: string) {
  // 芒市、津市中的“市”是地名的一部分。
  const name = value.trim()
  return name.length > 2 ? name.replace(/市$/, '').trimEnd() : name
}

export function safeSourceUrl(url?: string | null) {
  if (!url) return undefined
  try {
    const parsed = new URL(url)
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') return parsed.href
  } catch {
    // 无效链接只显示来源名称。
  }
  return undefined
}

const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

function parseDate(value?: string | null) {
  if (!value) return undefined
  const [year, month, day] = value.split('-').map(Number)
  if (!year || !month || !day) return undefined
  const date = new Date(year, month - 1, day)
  return Number.isNaN(date.getTime()) ? undefined : date
}

export function shortDate(value?: string | null) {
  const date = parseDate(value)
  return date ? `${date.getMonth() + 1}/${date.getDate()}` : ''
}

export function longDate(value?: string | null) {
  const date = parseDate(value)
  return date ? `${date.getMonth() + 1}月${date.getDate()}日 ${WEEKDAYS[date.getDay()]}` : ''
}

export function weekday(value?: string | null) {
  const date = parseDate(value)
  return date ? WEEKDAYS[date.getDay()] : ''
}

export function dayAfter(value: string | undefined, offset: number) {
  const date = parseDate(value)
  if (!date) return ''
  date.setDate(date.getDate() + offset)
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}
