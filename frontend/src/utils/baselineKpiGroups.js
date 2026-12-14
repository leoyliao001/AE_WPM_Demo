export function nextGroupName(groups) {
  let highest = 0n
  for (const group of groups) {
    const match = /^group(\d+)$/i.exec(group.name.trim())
    if (match) {
      const number = BigInt(match[1])
      if (number > highest) highest = number
    }
  }
  return `Group${highest + 1n}`
}

export function canEditGroupCohort(record, name) {
  if (record?.mode !== 'group') return true
  const group = record.groups.find(item => item.members.includes(name))
  return !group || group.source === name
}

export function syncGroupDraft(record, source, field) {
  if (record?.mode !== 'group') return
  const group = record.groups.find(item => item.members.includes(source.name))
  if (!group) return
  for (const cohort of record.cohorts) {
    if (cohort.name === source.name || !group.members.includes(cohort.name)) continue
    if (field === 'startDate') cohort.startDate = source.startDate
    if (field === 'kpis') {
      cohort.kpis = source.kpis.map(kpi => ({
        ...kpi,
        process: [...kpi.process],
        weeklyValues: [...kpi.weeklyValues],
      }))
    }
  }
}
