<template>
  <header class="leadership-section-heading bowler-heading">
    <div><h2>WPM Bowler Dashboard</h2><p>Monthly planned and actual KPIs by product, region, area and project.</p></div>
    <div class="leadership-heading-actions">
      <button ref="rulesTrigger" type="button" class="leadership-button" aria-haspopup="dialog" @click="rulesDialog.showModal()">ⓘ Calculation rules</button>
      <button type="button" class="leadership-button" @click="reset">Reset filters</button>
    </div>
  </header>

  <p v-if="demoMode" class="demo-notice">Demo data only · These projects are not saved.</p>

  <div class="leadership-panel leadership-filters">
    <label>Product<select v-model="filters.product">
      <option value="">All products</option><option v-for="product in products" :key="product">{{ product }}</option>
    </select></label>
    <label>Region<select :value="filters.region" @change="setRegion($event.target.value)">
      <option value="">All regions</option><option v-for="region in regions" :key="region">{{ region }}</option>
    </select></label>
    <label>Area<select :value="filters.area" @change="setArea($event.target.value)">
      <option value="">All areas</option><option v-for="area in areas" :key="area">{{ area }}</option>
    </select></label>
    <label>Year<select v-model.number="filters.year">
      <option v-for="year in years" :key="year" :value="year">{{ year }}</option>
    </select></label>
    <label>RAG status<select v-model="filters.rag">
      <option value="">All statuses</option><option>On Track</option><option>Delayed</option>
    </select></label>
    <label>Reporting month<select v-model.number="filters.month">
      <option v-for="(month, index) in months" :key="month" :value="index">{{ month }}</option>
    </select></label>
  </div>

  <div class="leadership-panel bowler-panel">
    <div class="leadership-legend">
      <span class="status-pill good">On Track</span>
      <span class="status-pill bad">Delayed</span>
      <small aria-live="polite">Reporting through {{ months[filters.month] }} {{ filters.year }}</small>
    </div>
    <div v-if="loadError" class="leadership-feedback" role="alert">
      {{ loadError }} <button type="button" class="leadership-button" @click="retry++">Retry</button>
    </div>
    <p v-else-if="loading" class="leadership-feedback" role="status">Loading Bowler data…</p>
    <div v-else class="leadership-scroll" tabindex="0" role="region" aria-label="Monthly KPI table">
      <table class="leadership-table bowler-table">
        <thead><tr>
          <th scope="col">Product / Region / Area / Project / Cohort</th><th scope="col">KPI</th><th scope="col">Metric</th>
          <th v-for="(month, index) in months" :key="month" scope="col" :class="{ 'report-month': index === filters.month }">{{ month }}</th>
          <th scope="col">YTD ({{ months[filters.month] }})</th><th scope="col">Full Year</th>
        </tr></thead>
        <tbody>
          <template v-for="node in visibleNodes" :key="node.key">
            <tr v-for="(metric, row) in bowlerMetrics" :key="metric.key" :class="{ 'bowler-group-start': row === 0, 'bowler-planned': metric.label === 'Planned' }">
              <th v-if="row === 0" :class="{ 'bowler-product': node.depth === 0 }" :rowspan="bowlerMetrics.length" :style="{ paddingInlineStart: `${12 + node.depth * 15}px` }">
                <button v-if="node.children.size" class="drill-button" type="button" :aria-expanded="expanded.has(node.key)"
                  :aria-label="`${expanded.has(node.key) ? 'Collapse' : 'Expand'} ${node.label}`" @click="toggle(node.key)">
                  {{ expanded.has(node.key) ? '−' : '+' }}
                </button> {{ node.label }}
                <small v-if="node.project" class="bowler-plan-note">
                  {{ node.project.requestId }}
                </small>
              </th>
              <td class="bowler-kpi">{{ metric.kpi }}</td><td class="bowler-metric">{{ metric.label }}</td>
              <td v-for="(value, index) in node.values[metric.key]" :key="index"
                :class="[cellStatus(node, row, index), { 'report-month': index === filters.month, 'future-month': index > filters.month }]">
                {{ metric.planKey && index > filters.month ? '—' : value }}
              </td>
              <td>{{ total(node.values[metric.key], filters.month) }}</td>
              <td>{{ total(node.values[metric.key], months.length - 1) }}</td>
            </tr>
          </template>
          <tr v-if="!visibleNodes.length"><td colspan="17" class="leadership-empty">No data matches these filters.</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <dialog ref="rulesDialog" class="leadership-panel calculation-dialog" aria-labelledby="bowler-rules-title"
          @close="rulesTrigger?.focus()"
          @keydown.esc.prevent="$event.currentTarget.close()">
    <div class="leadership-panel-heading">
      <h3 id="bowler-rules-title">Bowlers calculation rules</h3>
      <form method="dialog"><button class="leadership-button" autofocus>Close</button></form>
    </div>
    <div class="calculation-rules">
      <h4>KPI sources and counting</h4>
      <dl>
        <dt>Onboarding</dt>
        <dd>Each Resources Execution position counts as 1 FTE in its Planned DOJ month and independently as 1 FTE in its Actual DOJ month. Planned DOJ comes from the saved Gantt Planned End for HR/TAA mobilization for that cohort. Actual DOJ comes from the Execution row. A missing or invalid date does not count for that metric.</dd>
        <dt>HyperCare Exit</dt>
        <dd>All Execution positions in a cohort count in the saved Planned End month of Gantt › Monitor &amp; Control › Baseline &amp; KPIs › Hypercare performance closed. They count independently in the Actual month, when the last KPI closes after setup submission. Missing dates do not count.</dd>
        <dt>Area PID Deletion</dt>
        <dd>Each saved Resources Area row counts as 1 FTE in its Release Date month only if the date is valid and both Area PID and Area APMM ID are filled. Region, Area and Country are not required.</dd>
      </dl>
      <h4>Reporting month, totals and RAG</h4>
      <dl>
        <dt>Reporting month</dt>
        <dd>Highlights the selected month. Later monthly Actual values are hidden, but Planned and Deletion remain visible. YTD sums January through the reporting month. Full Year sums all 12 months, including later saved Actuals.</dd>
        <dt>Monthly cell colours</dt>
        <dd>For Onboarding and HyperCare Exit Actual cells with a nonzero plan through the reporting month: green (On Track) means Actual is at least Planned; red (Delayed) means Actual is below Planned. Months without a plan and later months have no RAG colour.</dd>
        <dt>RAG status filter</dt>
        <dd>Compares each cohort's YTD Onboarding Actual and Planned using the same thresholds. Cohorts with no YTD Onboarding plan are excluded when a status is selected. All KPI totals then reflect only the matching cohorts.</dd>
        <dt>Roll-up</dt>
        <dd>Cohort values are summed up through Project, Area, Region and Product. Rows without a cohort use Unassigned cohort. Projects with multiple products or areas are grouped once under Multiple products or Multiple areas, rather than counted more than once.</dd>
      </dl>
    </div>
  </dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import axios from 'axios'
import { getProductsForFunction, functions } from '../../data/functionProductMapping.js'
import { getAreasForRegion, regions } from '../../data/regionAreaMapping.js'
import { months } from '../../data/leadershipDashboardDemo.js'

const props = defineProps({ active: Boolean })
const demoMode = import.meta.env.DEV && new URLSearchParams(location.search).get('bowlerDemo') === '1'
const dimensions = ['product', 'region', 'area']
const bowlerMetrics = [
  { kpi: 'Onboarding', label: 'Planned', key: 'planned' },
  { kpi: 'Onboarding', label: 'Actual', key: 'actual', planKey: 'planned' },
  { kpi: 'HyperCare Exit', label: 'Planned', key: 'hypercarePlanned' },
  { kpi: 'HyperCare Exit', label: 'Actual', key: 'hypercareActual', planKey: 'hypercarePlanned' },
  { kpi: 'Area PID', label: 'Deletion', key: 'areaPidDeletion' }
]
const today = new Date()
const currentYear = today.getFullYear()
const years = [currentYear, currentYear - 1]
const defaults = { product: '', region: '', area: '', rag: '', year: currentYear, month: today.getMonth() }
const filters = reactive({ ...defaults })
const expanded = reactive(new Set())
const projects = ref([])
const loading = ref(true)
const loadError = ref('')
const retry = ref(0)
const rulesDialog = ref(null)
const rulesTrigger = ref(null)
const products = [...new Set(functions.flatMap(getProductsForFunction))].sort((a, b) => a.localeCompare(b))
const allAreas = [...new Set(regions.flatMap(getAreasForRegion))].sort((a, b) => a.localeCompare(b))
const areas = computed(() => filters.region ? getAreasForRegion(filters.region) : allAreas)
const total = (values, through) => values.slice(0, through + 1).reduce((sum, value) => sum + value, 0)
const matchesDimensions = project => dimensions.every(field => !filters[field] || filters[field] === project[field])

watch([() => filters.year, () => props.active, retry], async ([year, active], _, onCleanup) => {
  if (!active) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  loadError.value = ''
  try {
    const data = demoMode
      ? (await import('./bowlerDemo.js')).buildBowlerDemo(year)
      : (await axios.get('/api/migration-dashboard/bowlers/', { params: { year }, signal: controller.signal })).data
    if (!Array.isArray(data?.projects)) throw new Error('Invalid Bowler response')
    if (!controller.signal.aborted) projects.value = data.projects
  } catch (error) {
    if (!controller.signal.aborted) loadError.value = error.response?.data?.error || 'Unable to load Bowler data.'
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })

function setRegion(region) {
  filters.region = region
  if (!region || !areas.value.includes(filters.area)) filters.area = ''
}

function setArea(area) {
  filters.area = area
  if (area && !filters.region) {
    const matches = regions.filter(region => getAreasForRegion(region).includes(area))
    if (matches.length === 1) filters.region = matches[0]
  }
}

function reset() {
  Object.assign(filters, defaults)
  expanded.clear()
}

function toggle(key) {
  if (expanded.has(key)) expanded.delete(key)
  else expanded.add(key)
}

function cellStatus(node, row, month) {
  const { planKey, key } = bowlerMetrics[row]
  if (!planKey || month > filters.month || !node.values[planKey][month]) return ''
  return node.values[key][month] >= node.values[planKey][month] ? 'good' : 'bad'
}

function matchesRag({ planned, actual }) {
  if (!filters.rag) return true
  const target = total(planned, filters.month)
  if (!target) return false
  return filters.rag === (total(actual, filters.month) < target ? 'Delayed' : 'On Track')
}

const zeros = () => months.map(() => 0)

const tree = computed(() => {
  const root = new Map()
  for (const project of projects.value) {
    if (!matchesDimensions(project)) continue
    const cohorts = project.cohorts.filter(matchesRag)
    if (filters.rag && !cohorts.length) continue
    const path = [...dimensions.map(field => [project[field], project[field]]), [project.id, project.name]]
    for (const cohort of cohorts.length ? cohorts : [{}]) {
      const levels = cohort.cohort === undefined ? path : [...path, [cohort.cohort, cohort.cohort ?? 'Unassigned cohort']]
      let children = root
      levels.forEach(([id, label], depth) => {
        if (!children.has(id)) {
          children.set(id, {
            key: JSON.stringify(levels.slice(0, depth + 1).map(([key]) => key)), label, depth,
            project: depth === 3 ? project : null, children: new Map(),
            values: Object.fromEntries(bowlerMetrics.map(({ key }) => [key, zeros()]))
          })
        }
        const node = children.get(id)
        for (const { key } of bowlerMetrics) {
          cohort[key]?.forEach((value, month) => { node.values[key][month] += value })
        }
        children = node.children
      })
    }
  }
  return root
})

const visibleNodes = computed(() => {
  const rows = []
  function walk(nodes) {
    for (const node of nodes.values()) {
      rows.push(node)
      if (expanded.has(node.key)) walk(node.children)
    }
  }
  walk(tree.value)
  return rows
})
</script>
