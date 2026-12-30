const DAY_MS = 86400000
const atRiskDays = 7

export function buildHealthDemo(now = new Date()) {
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  const date = offset => offset == null ? null : new Date(today + offset * DAY_MS).toISOString().slice(0, 10)
  const dates = (start, end, actual) => ({
    plannedStart: date(start), plannedEnd: date(end), actualEnd: date(actual), daysUntilPlannedEnd: end,
  })
  const health = (end, actual) => actual != null ? 'completed' : end == null ? 'not_planned'
    : end < 0 ? 'delayed' : end <= atRiskDays ? 'at_risk' : 'on_track'
  const item = (artefactId, artefact, milestoneId, milestone, cohort, start, end, actual = null) => ({
    artefactId, artefact, milestoneId, milestone, cohort,
    ...dates(start, end, actual), health: health(end, actual),
  })
  const stage = (id, items) => {
    const starts = items.map(i => i.plannedStart).filter(Boolean).sort()
    const ends = items.map(i => i.daysUntilPlannedEnd).filter(i => i != null)
    const actuals = items.map(i => i.actualEnd).filter(Boolean).sort()
    const end = ends.length ? Math.max(...ends) : null
    return {
      id, items, plannedStart: starts[0] ?? null, plannedEnd: date(end),
      actualEnd: actuals.at(-1) ?? null, daysUntilPlannedEnd: end,
      health: health(end, items.length && items.every(i => i.health === 'completed') ? 0 : null),
    }
  }
  const project = (id, name, executeItems) => {
    const execute = stage('execute', executeItems)
    return {
      id, project: name, program: 'Health Demo', products: ['General Ocean'], region: 'APA',
      areas: ['GCA'],
      countries: id === 'demo-delayed' ? ['Vietnam'] : id === 'demo-risk' ? ['Singapore'] : ['United States'],
      fte: 12, gpl: [], gscHead1: [], wpmFocal: [], manager: [],
      lifecycleStage: 'execute', lifecycleCompleted: false, health: execute.health,
      stages: [
        stage('initiate', [item('charter', 'Project Charter', 'charter-finalized', 'Charter finalized', '', -75, -60, -62)]),
        stage('plan', [item('resources', 'Resources / FTE', 'mobilization', 'Resources mobilization', 'Wave A', -59, -27, -25)]),
        execute,
        stage('monitor_control', [item('baseline-kpis', 'Baseline & KPIs', 'hypercare', 'Hypercare performance closed', 'Wave A', 8, 30)]),
        stage('close_realize_value', [item('lessons', 'Lessons Learnt', 'lessons-closed', 'Lessons Learnt closed', '', null, null)]),
      ],
    }
  }
  const access = (end, actual) => item('access-enablement', 'Access & Enablement', 'access-ready',
    'Systems access and IT enablement', '', -24, end, actual)
  const training = (id, name, cohort, end, actual) => item('knowledge-transfer', 'Knowledge Transfer',
    id, name, cohort, -20, end, actual)
  const area = (cohort, end, actual) => training('area-training', 'Area Training', cohort, end, actual)
  return {
    atRiskDays,
    projects: [
      project('demo-delayed', '[Demo] EU Hub Consolidation', [
        access(-9), area('Wave A', -15, -12), area('Wave B', -6),
        training('gsc-training', 'GSC Foundational Training', 'Wave B', -4),
      ]),
      project('demo-risk', '[Demo] APAC Service Transition', [
        access(0), area('Wave A', -4, -5), area('Wave B', -2), area('Wave C', 5),
      ]),
      project('demo-track', '[Demo] Americas Operations Migration', [
        access(10), area('Wave A', 3), area('Wave B', 16),
      ]),
    ],
  }
}
