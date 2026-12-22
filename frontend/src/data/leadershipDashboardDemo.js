export const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export const phases = ['Initiate', 'Plan', 'Execute', 'Monitor & Control', 'Close & Realize Value']
export const statuses = ['On Track', 'At Risk', 'Delayed']
export const demoYear = 2026
export const demoMonth = 8

const portfolio = [
  ['Ocean', 'EMEA', 'North Europe', 'Harbor Documentation', 'Delayed', 2, 34, 9],
  ['Ocean', 'EMEA', 'North Europe', 'Harbor Documentation', 'At Risk', 2, 18, 5],
  ['Ocean', 'EMEA', 'South Europe', 'Coastal Booking', 'On Track', 3, 23, 0],
  ['Ocean', 'Asia Pacific', 'Southeast Asia', 'Pacific Export Support', 'On Track', 4, 29, 0],
  ['Air', 'Asia Pacific', 'Southeast Asia', 'Airport Operations', 'At Risk', 1, 21, 4],
  ['Air', 'Americas', 'North America', 'Air Cargo Services', 'Delayed', 2, 27, 8],
  ['Logistics', 'Americas', 'Latin America', 'Warehouse Support', 'On Track', 2, 16, 0],
  ['Logistics', 'EMEA', 'South Europe', 'Distribution Planning', 'On Track', 0, 12, 0],
  ['Logistics', 'Asia Pacific', 'Oceania', 'Inventory Operations', 'At Risk', 3, 24, 6]
]

const demoCohorts = portfolio.map(([product, region, area, project, health, phase, fte, gap]) => ({
  product, region, area, project, health, phase: phases[phase], fte, gap
}))

export const demoProjects = demoCohorts.filter((_, index) => index !== 1).map((cohort, index) => {
  const extra = index === 0 ? demoCohorts[1] : null
  return {
    ...cohort,
    fte: cohort.fte + (extra?.fte ?? 0),
    gap: cohort.gap + (extra?.gap ?? 0),
    program: ['Global migration', 'Regional migration'][index % 2],
    gpl: ['GPL North', 'GPL South'][index % 2],
    gscLead: ['GSC Lead A', 'GSC Lead B'][index % 2],
    wpmFocal: ['WPM Focal A', 'WPM Focal B'][index % 2],
    manager: ['Migration Manager A', 'Migration Manager B', 'Migration Manager C'][index % 3],
    start: index % 6,
    length: 3 + index % 4,
    decision: ['Confirm handover readiness', 'Review staffing plan', 'Approve revised timeline'][index % 3],
    due: `${12 + index} Oct ${demoYear}`
  }
})

