const series = entries => {
  const values = Array(12).fill(0)
  for (const [month, count] of Object.entries(entries)) values[month] = count
  return values
}

// Actuals stop at the current month for the current year, matching real data.
const upTo = (values, lastMonth) => values.map((value, month) => month <= lastMonth ? value : 0)

export function buildBowlerDemo(year, now = new Date()) {
  const lastActual = year < now.getFullYear() ? 11 : year > now.getFullYear() ? -1 : now.getMonth()
  const cohort = (name, planned, actual, hypercarePlanned, hypercareActual, areaPidDeletion) => ({
    cohort: name,
    planned: series(planned),
    actual: upTo(series(actual), lastActual),
    hypercarePlanned: series(hypercarePlanned),
    hypercareActual: upTo(series(hypercareActual), lastActual),
    areaPidDeletion: series(areaPidDeletion),
  })
  const countriesByArea = {
    EME: ['Denmark', 'Norway'],
    GCA: ['Singapore'],
    Mekong: ['Vietnam'],
    CAA: ['United States'],
    CSE: ['Italy'],
  }
  const project = (id, name, product, region, area, cohorts) => ({
    id, name, requestId: `DEMO_${year}_${String(id).slice(-3)}`, product, region, area,
    countries: countriesByArea[area] || [], cohorts,
  })
  return {
    projects: [
      project('demo-bowler-101', '[Demo] EU Hub Consolidation', 'General Ocean', 'EUR', 'EME', [
        cohort('Wave A', { 1: 6, 2: 4 }, { 1: 6, 2: 4 }, { 4: 10 }, { 4: 10 }, { 5: 6, 6: 4 }),
        cohort('Wave B', { 5: 8, 6: 4 }, { 5: 5, 6: 3 }, { 8: 12 }, { 9: 8 }, { 10: 12 }),
      ]),
      project('demo-bowler-102', '[Demo] APAC Service Transition', 'General Ocean', 'APA', 'GCA', [
        cohort('Wave A', { 3: 10 }, { 3: 10 }, { 6: 10 }, { 6: 9 }, { 7: 10 }),
        cohort('Wave B', { 7: 6, 8: 6 }, { 7: 6, 8: 7 }, { 10: 12 }, {}, { 11: 12 }),
      ]),
      project('demo-bowler-103', '[Demo] Mekong Customs Setup', 'General Customs', 'APA', 'Mekong', [
        cohort('Wave A', { 2: 5, 4: 5 }, { 2: 3, 4: 4 }, { 7: 10 }, { 8: 7 }, { 9: 10 }),
      ]),
      project('demo-bowler-104', '[Demo] Americas Operations Migration', 'SCM', 'NAM', 'CAA', [
        cohort('Wave A', { 0: 4, 1: 4 }, { 0: 4, 1: 5 }, { 3: 8 }, { 3: 8 }, { 4: 8 }),
        cohort(null, { 9: 3 }, { 9: 3 }, {}, {}, {}),
      ]),
      project('demo-bowler-105', '[Demo] Lead Logistics Nearshore', 'General Lead Logistics', 'EUR', 'CSE', [
        cohort('Wave A', { 6: 7 }, { 6: 4 }, { 9: 7 }, {}, { 10: 7 }),
      ]),
    ],
  }
}
