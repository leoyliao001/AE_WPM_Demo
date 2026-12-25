import { DAY_MS, parseIso } from './ganttWeeks.js'

export function projectTimelineRange(stages) {
  let earliest = Infinity
  let latest = -Infinity
  for (const stage of stages) {
    const plannedStart = parseIso(stage.plannedStart)
    const plannedEnd = parseIso(stage.plannedEnd)
    if (!plannedStart || !plannedEnd || plannedStart > plannedEnd) continue
    earliest = Math.min(earliest, plannedStart.getTime())
    latest = Math.max(latest, plannedEnd.getTime())
  }
  return Number.isFinite(earliest) ? { start: new Date(earliest), end: new Date(latest) } : null
}

export function buildHealthTimeline(range, year) {
  if (!range) return null
  const yearStart = Date.UTC(year, 0, 1)
  const yearEnd = Date.UTC(year + 1, 0, 1)
  const start = Math.max(range.start.getTime(), yearStart)
  const end = Math.min(range.end.getTime() + DAY_MS, yearEnd)
  if (start >= end) return null

  // Columns have equal widths; position each day within its own calendar month.
  function position(time) {
    if (time === yearEnd) return 100
    const month = new Date(time).getUTCMonth()
    const monthStart = Date.UTC(year, month, 1)
    const nextMonth = Date.UTC(year, month + 1, 1)
    return (month + (time - monthStart) / (nextMonth - monthStart)) / 12 * 100
  }

  const left = position(start)
  return { left, width: position(end) - left }
}
