<template>
  <header class="leadership-section-heading">
    <div><h2>WPM Bowler Dashboard</h2><p>Monthly planned and actual KPIs by product, region, area, project and cohort.</p></div>
    <button type="button" class="leadership-button" @click="reset">Reset filters</button>
  </header>

  <div class="leadership-panel leadership-filters">
    <label>Product<select v-model="filters.product">
      <option value="">All products</option><option v-for="product in products" :key="product">{{ product }}</option>
    </select></label>
    <label>Region<select :value="filters.region" @change="setRegion($event.target.value)">
      <option value="">All regions</option><option v-for="region in regions" :key="region">{{ region }}</option>
    </select></label>
    <label>Area<select v-model="filters.area">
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

  <div class="leadership-panel">
    <div class="leadership-legend">
      <span class="status-pill good">On Track · Actual ≥ Planned</span>
      <span class="status-pill bad">Delayed · Actual &lt; Planned</span>
      <small aria-live="polite">Reporting through {{ months[filters.month] }} {{ filters.year }}. Actuals and RAG are shown through the reporting month; full-year plans stay visible.</small>
      <small>Planned uses locked Scope Final FTE and Resources Tentative DOJ. Actual counts Resources positions with Actual DOJ and an APMM ID.</small>
      <small>Area PID Deletion counts complete Resources Area rows by Release Date. All months are shown; YTD ends at the reporting month. The RAG filter applies to Onboarding.</small>
      <small v-if="visibleNodes.some(node => node.hasMissingPlan)">Planned totals include only projects with an available plan. Expand to Project for details.</small>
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
            <tr v-for="(metric, row) in bowlerMetrics" :key="row" :class="{ 'bowler-group-start': row === 0 }">
              <th v-if="row === 0" :rowspan="bowlerMetrics.length" :style="{ paddingInlineStart: `${12 + node.depth * 15}px` }">
                <button v-if="node.children.size" class="drill-button" type="button" :aria-expanded="expanded.has(node.key)"
                  :aria-label="`${expanded.has(node.key) ? 'Collapse' : 'Expand'} ${node.label}`" @click="toggle(node.key)">
                  {{ expanded.has(node.key) ? '−' : '+' }}
                </button> {{ node.label }}
                <small v-if="node.project" class="bowler-plan-note">
                  {{ node.project.requestId }}
                  <template v-if="node.project.planStatus === 'overbooked'"> · Planned excluded: {{ node.project.excessScheduled }} over locked Final FTE</template>
                  <template v-else-if="node.project.planStatus === 'unavailable'"> · Locked Final FTE unavailable</template>
                  <template v-else-if="node.project.unscheduled"> · {{ node.project.unscheduled }} FTE not scheduled (all years)</template>
                </small>
              </th>
              <td>{{ metric.kpi }}</td><td>{{ metric.label }}</td>
              <td v-for="(value, index) in node.values[row]" :key="index"
                :class="[cellStatus(node, row, index), { 'report-month': index === filters.month }]">
                {{ (row === 0 && !node.hasPlan) || (row === 1 && index > filters.month) ? '—' : value }}
              </td>
              <td>{{ row === 0 && !node.hasPlan ? '—' : total(node.values[row], filters.month) }}</td>
              <td>{{ row === 0 && !node.hasPlan ? '—' : total(node.values[row], row === 1 ? filters.month : months.length - 1) }}</td>
            </tr>
          </template>
          <tr v-if="!visibleNodes.length"><td colspan="17" class="leadership-empty">No data matches these filters.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import axios from 'axios'
import { getProductsForFunction, functions } from '../../data/functionProductMapping.js'
import { getAreasForRegion, regions } from '../../data/regionAreaMapping.js'
import { months } from '../../data/leadershipDashboardDemo.js'

const props = defineProps({ active: Boolean })
const dimensions = ['product', 'region', 'area']
const bowlerMetrics = [
  { kpi: 'Onboarding', label: 'Planned' },
  { kpi: 'Onboarding', label: 'Actual' },
  { kpi: 'Area PID', label: 'Deletion' }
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
    const { data } = await axios.get('/api/migration-dashboard/bowlers/', { params: { year }, signal: controller.signal })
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
  if (!areas.value.includes(filters.area)) filters.area = ''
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
  if (row !== 1 || node.hasMissingPlan || month > filters.month || !node.values[0][month]) return ''
  return node.values[1][month] >= node.values[0][month] ? 'good' : 'bad'
}

function matchesRag({ planned, actual }) {
  if (!filters.rag) return true
  const target = planned ? total(planned, filters.month) : 0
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
    const hasPlan = project.planStatus === 'ready'
    const path = [...dimensions.map(field => [project[field], project[field]]), [project.id, project.name]]
    for (const cohort of cohorts.length ? cohorts : [{ planned: hasPlan ? zeros() : null, actual: zeros() }]) {
      const levels = cohort.cohort === undefined ? path : [...path, [cohort.cohort, cohort.cohort ?? 'Unassigned cohort']]
      let children = root
      levels.forEach(([id, label], depth) => {
        if (!children.has(id)) {
          children.set(id, {
            key: JSON.stringify(levels.slice(0, depth + 1).map(([key]) => key)), label, depth,
            project: depth === 3 ? project : null, children: new Map(),
            hasPlan: false, hasMissingPlan: false, values: [zeros(), zeros(), zeros()]
          })
        }
        const node = children.get(id)
        node.hasPlan ||= hasPlan
        node.hasMissingPlan ||= !hasPlan
        cohort.planned?.forEach((value, month) => { node.values[0][month] += value })
        cohort.actual.forEach((value, month) => { node.values[1][month] += value })
        cohort.areaPidDeletion?.forEach((value, month) => { node.values[2][month] += value })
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
