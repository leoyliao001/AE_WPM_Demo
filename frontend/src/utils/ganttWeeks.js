export const DAY_MS = 86400000
export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/

export const parseIso = (value) => {
  const day = String(value || '').slice(0, 10)
  if (!DATE_RE.test(day)) return null
  const [y, m, d] = day.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d))
}

export const isoWeekMonday = (year, week) => {
  const jan4 = new Date(Date.UTC(year, 0, 4))
  const day = jan4.getUTCDay() || 7
  return new Date(jan4.getTime() - (day - 1) * DAY_MS + (week - 1) * 7 * DAY_MS)
}

export const isoWeekOf = (value) => {
  const date = parseIso(value)
  if (!date) return ''
  const thursday = new Date(date.getTime() + (4 - (date.getUTCDay() || 7)) * DAY_MS)
  const year = thursday.getUTCFullYear()
  const week = Math.floor((thursday.getTime() - isoWeekMonday(year, 1).getTime()) / (7 * DAY_MS)) + 1
  return `${year}-W${String(week).padStart(2, '0')}`
}
