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
    </div>
    <div class="leadership-scroll" tabindex="0" role="region" aria-label="Monthly KPI table">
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
              </th>
              <td>{{ metric.kpi }}</td><td>{{ metric.label }}</td>
              <td v-for="(value, index) in node.values[row]" :key="index"
                :class="[cellStatus(node, row, index), { 'report-month': index === filters.month }]">
                {{ metric.label === 'Actual' && index > filters.month ? '—' : value }}
              </td>
              <td>{{ total(node.values[row], filters.month) }}</td>
              <td>{{ total(node.values[row], metric.label === 'Actual' ? filters.month : 11) }}</td>
            </tr>
          </template>
          <tr v-if="!visibleNodes.length"><td colspan="17" class="leadership-empty">No data matches these filters.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive } from 'vue'
import { getProductsForFunction, functions } from '../../data/functionProductMapping.js'
import { getAreasForRegion, regions } from '../../data/regionAreaMapping.js'
import { bowlerMetrics, getDemoBowlerCohorts, months } from '../../data/leadershipDashboardDemo.js'

const dimensions = ['product', 'region', 'area', 'project', 'cohort']
const today = new Date()
const currentYear = today.getFullYear()
const years = [currentYear, currentYear - 1]
const defaults = { product: '', region: '', area: '', rag: '', year: currentYear, month: today.getMonth() }
const filters = reactive({ ...defaults })
const expanded = reactive(new Set())
const products = [...new Set(functions.flatMap(getProductsForFunction))].sort((a, b) => a.localeCompare(b))
const allAreas = [...new Set(regions.flatMap(getAreasForRegion))].sort((a, b) => a.localeCompare(b))
const areas = computed(() => filters.region ? getAreasForRegion(filters.region) : allAreas)
const cohorts = computed(() => getDemoBowlerCohorts(filters.year === currentYear - 1))
const total = (values, through) => values.slice(0, through + 1).reduce((sum, value) => sum + value, 0)
const matchesDimensions = row => dimensions.slice(0, 3).every(field => !filters[field] || filters[field] === row[field])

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
  if (bowlerMetrics[row].label !== 'Actual' || month > filters.month || !node.values[row - 1][month]) return ''
  return node.values[row][month] >= node.values[row - 1][month] ? 'good' : 'bad'
}

const tree = computed(() => {
  const root = new Map()
  for (const row of cohorts.value) {
    if (!matchesDimensions(row)) continue
    const planned = [0, 2].map(index => total(row.values[index], filters.month))
    const delayed = planned.some((value, index) => value > total(row.values[2 * index + 1], filters.month))
    if (filters.rag && (!planned.some(Boolean) || filters.rag !== (delayed ? 'Delayed' : 'On Track'))) continue
    let children = root
    dimensions.forEach((field, depth) => {
      const label = row[field]
      if (!children.has(label)) {
        children.set(label, {
          key: JSON.stringify(dimensions.slice(0, depth + 1).map(part => row[part])),
          label, depth, children: new Map(), values: bowlerMetrics.map(() => months.map(() => 0))
        })
      }
      const node = children.get(label)
      row.values.forEach((values, metric) => values.forEach((value, month) => { node.values[metric][month] += value }))
      children = node.children
    })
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
