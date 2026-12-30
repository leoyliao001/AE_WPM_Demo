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
    <mc-multi-select label="Product" :value.prop="filters.product" :listsearch="products.length > 8" listsearchplaceholder="Search products" fit="small" width="full-width" optionsheight="320px" placeholder="All products" @optionselected="setMultiFilter('product', $event)">
      <mc-option v-for="product in products" :key="product" :value="product">{{ product }}</mc-option>
    </mc-multi-select>
    <mc-multi-select label="Region" :value.prop="filters.region" :listsearch="regions.length > 8" listsearchplaceholder="Search regions" fit="small" width="full-width" optionsheight="320px" placeholder="All regions" @optionselected="setMultiFilter('region', $event)">
      <mc-option v-for="region in regions" :key="region" :value="region">{{ region }}</mc-option>
    </mc-multi-select>
    <mc-multi-select label="Area" :value.prop="filters.area" :listsearch="areas.length > 8" listsearchplaceholder="Search areas" fit="small" width="full-width" optionsheight="320px" placeholder="All areas" @optionselected="setMultiFilter('area', $event)">
      <mc-option v-for="area in areas" :key="area" :value="area">{{ area }}</mc-option>
    </mc-multi-select>
    <mc-multi-select label="Country" :value.prop="filters.country" :listsearch="countries.length > 8" listsearchplaceholder="Search countries" fit="small" width="full-width" optionsheight="320px" placeholder="All countries" @optionselected="setMultiFilter('country', $event)">
      <mc-option v-for="country in countries" :key="country" :value="country">{{ country }}</mc-option>
    </mc-multi-select>
    <mc-select label="Year" :value.prop="String(filters.year)" :listsearch="years.length > 8" fit="small" width="full-width" optionsheight="320px" @optionselected="filters.year = Number($event.detail?.value ?? $event.currentTarget.value)">
      <mc-option v-for="year in years" :key="year" :value="String(year)">{{ year }}</mc-option>
    </mc-select>
    <mc-multi-select label="RAG status" :value.prop="filters.rag" :listsearch="ragOptions.length > 8" fit="small" width="full-width" optionsheight="320px" placeholder="All statuses" @optionselected="setMultiFilter('rag', $event)">
      <mc-option v-for="status in ragOptions" :key="status" :value="status">{{ status }}</mc-option>
    </mc-multi-select>
    <mc-select label="Reporting month" :value.prop="String(filters.month)" :listsearch="months.length > 8" listsearchplaceholder="Search months" fit="small" width="full-width" optionsheight="320px" @optionselected="filters.month = Number($event.detail?.value ?? $event.currentTarget.value)">
      <mc-option v-for="(month, index) in months" :key="month" :value="String(index)">{{ month }}</mc-option>
    </mc-select>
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
        <dt>Area PID Release</dt>
        <dd>Planned counts each saved Resources Area row as 1 FTE in its Release Date month only if the date is valid and both Area PID and Area APMM ID are filled. Actual currently displays 0; its calculation has not been implemented yet.</dd>
      </dl>
      <h4>Reporting month, totals and RAG</h4>
      <dl>
        <dt>Reporting month</dt>
        <dd>Highlights the selected month. Later Onboarding and HyperCare Exit Actual values are hidden, but Planned values remain visible. YTD sums January through the reporting month. Full Year sums all 12 months, including later saved Actuals.</dd>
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
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-select'
import { getProductsForFunction, functions } from '../../data/functionProductMapping.js'
import { getAreasForRegion, regions } from '../../data/regionAreaMapping.js'
import { loadIntakeOptions } from '../../data/intakeOptions.js'
import { months } from '../../data/leadershipDashboardDemo.js'

const props = defineProps({ active: Boolean })
const demoMode = import.meta.env.DEV && new URLSearchParams(location.search).get('bowlerDemo') === '1'
const ragOptions = ['On Track', 'Delayed']
const dimensions = ['product', 'region', 'area']
const bowlerMetrics = [
  { kpi: 'Onboarding', label: 'Planned', key: 'planned' },
  { kpi: 'Onboarding', label: 'Actual', key: 'actual', planKey: 'planned' },
  { kpi: 'HyperCare Exit', label: 'Planned', key: 'hypercarePlanned' },
  { kpi: 'HyperCare Exit', label: 'Actual', key: 'hypercareActual', planKey: 'hypercarePlanned' },
  { kpi: 'Area PID Release', label: 'Planned', key: 'areaPidDeletion' },
  { kpi: 'Area PID Release', label: 'Actual', key: 'areaPidActual' }
]
const today = new Date()
const currentYear = today.getFullYear()
const years = [currentYear, currentYear - 1]
const defaults = { product: [], region: [], area: [], country: [], rag: [], year: currentYear, month: today.getMonth() }
const filters = reactive({ ...defaults })
const expanded = reactive(new Set())
const projects = ref([])
const loading = ref(true)
const loadError = ref('')
const retry = ref(0)
const rulesDialog = ref(null)
const rulesTrigger = ref(null)
const products = computed(() => [...new Set(functions.flatMap(getProductsForFunction))].sort((a, b) => a.localeCompare(b)))
const allAreas = computed(() => [...new Set(regions.flatMap(getAreasForRegion))].sort((a, b) => a.localeCompare(b)))
const areas = computed(() => filters.region.length
  ? [...new Set(filters.region.flatMap(getAreasForRegion))].sort((a, b) => a.localeCompare(b))
  : allAreas.value)
const countries = computed(() => [...new Set(projects.value
  .filter(project => (!filters.product.length || filters.product.includes(project.product)) &&
    (!filters.region.length || filters.region.includes(project.region)) &&
    (!filters.area.length || filters.area.includes(project.area)))
  .flatMap(project => project.countries || []).filter(Boolean))].sort((a, b) => a.localeCompare(b)))
const total = (values, through) => values.slice(0, through + 1).reduce((sum, value) => sum + value, 0)
const matchesDimensions = project =>
  (!filters.product.length || filters.product.includes(project.product)) &&
  (!filters.region.length || filters.region.includes(project.region)) &&
  (!filters.area.length || filters.area.includes(project.area)) &&
  (!filters.country.length || project.countries?.some(country => filters.country.includes(country)))

watch([() => filters.region, countries], () => {
  const validAreas = filters.area.filter(area => areas.value.includes(area))
  if (validAreas.length !== filters.area.length) filters.area = validAreas

  const validCountries = filters.country.filter(country => countries.value.includes(country))
  if (validCountries.length !== filters.country.length) filters.country = validCountries
})

watch([() => filters.year, () => props.active, retry], async ([year, active], _, onCleanup) => {
  if (!active) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  loadError.value = ''
  try {
    await loadIntakeOptions({ force: true })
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

function setMultiFilter(key, event) {
  const selected = Array.isArray(event?.detail)
    ? event.detail
    : Array.isArray(event?.detail?.value)
      ? event.detail.value
      : []
  const allowed = new Set({ product: products.value, region: regions, area: areas.value, country: countries.value, rag: ragOptions }[key])
  filters[key] = [...new Set(selected
    .map(option => typeof option === 'string' ? option : option?.value)
    .filter(value => typeof value === 'string' && allowed.has(value)))]
}

function reset() {
  Object.assign(filters, { product: [], region: [], area: [], country: [], rag: [], year: currentYear, month: today.getMonth() })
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
  if (!filters.rag.length || filters.rag.length === ragOptions.length) return true
  const target = total(planned, filters.month)
  if (!target) return false
  return filters.rag.includes(total(actual, filters.month) < target ? 'Delayed' : 'On Track')
}

const zeros = () => months.map(() => 0)

const tree = computed(() => {
  const root = new Map()
  for (const project of projects.value) {
    if (!matchesDimensions(project)) continue
    const cohorts = project.cohorts.filter(matchesRag)
    if (filters.rag.length > 0 && filters.rag.length < ragOptions.length && !cohorts.length) continue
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
