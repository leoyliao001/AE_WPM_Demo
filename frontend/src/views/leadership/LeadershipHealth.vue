<template>
  <header class="leadership-section-heading">
    <div><h2>WPM Project Health Status Dashboard</h2><p>Lifecycle, portfolio health and intervention priorities.</p></div>
    <small>Sample reporting date: {{ months[demoMonth] }} {{ demoYear }}</small>
  </header>

  <div class="leadership-panel leadership-filters health-filters">
    <label v-for="[key, label] in fields" :key="key">
      {{ label }}<select v-model="filters[key]">
        <option value="">All</option><option v-for="value in options[key]" :key="value">{{ value }}</option>
      </select>
    </label>
    <button type="button" class="leadership-button" @click="reset">Reset filters</button>
  </div>

  <div class="health-kpis">
    <button v-for="card in kpis" :key="card.label" type="button" class="leadership-panel health-tile" :aria-pressed="status === card.value" @click="status = card.value">
      <span class="status-pill" :class="tone(card.value)">{{ card.label }}</span>
      <strong>{{ card.count }}</strong><small>Projects · {{ card.fte }} FTE</small>
    </button>
  </div>
  <section class="leadership-panel health-section">
    <h3>WPM Lifecycle Phase Distribution</h3>
    <div class="health-phases">
      <button v-for="item in lifecycle" :key="item.label" type="button" class="health-tile" :aria-pressed="phase === item.label"
        @click="phase = phase === item.label ? '' : item.label">
        <span>{{ item.label }}</span><strong>{{ item.count }}</strong><small>{{ item.percent }}% of filtered projects</small>
        <progress :value="item.percent" max="100" :aria-label="`${item.label}: ${item.percent}%`" />
      </button>
    </div>
  </section>

  <section class="leadership-panel health-overview">
    <div class="leadership-panel-heading">
      <h3>{{ showAll ? 'All Projects | Project Health Details' : 'Project Health Overview' }}</h3>
      <button type="button" class="leadership-button" @click="showAll = !showAll">{{ showAll ? 'Back to overview' : 'View all projects' }}</button>
    </div>
    <div class="leadership-scroll" tabindex="0" role="region" aria-label="Project health and timeline table">
      <table class="leadership-table health-table">
        <thead><tr>
          <th v-for="label in ['Program', 'Product', 'Region', 'Area', 'Project Name', 'Current Phase', 'FTE', 'Health']" :key="label" scope="col">{{ label }}</th>
          <th v-if="showAll" scope="col">FTE gap</th>
          <th scope="col" class="timeline-heading"><span>{{ demoYear + 1 }} timeline</span><div class="timeline-grid"><span v-for="month in months" :key="month">{{ month }}</span></div></th>
        </tr></thead>
        <tbody>
          <tr v-for="project in displayed" :key="project.project">
            <td>{{ project.program }}</td><td>{{ project.product }}</td><td>{{ project.region }}</td><td>{{ project.area }}</td>
            <th scope="row">{{ project.project }}</th><td>{{ project.phase }}</td><td>{{ project.fte }}</td>
            <td><span class="status-pill" :class="tone(project.health)">{{ project.health }}</span></td>
            <td v-if="showAll">{{ project.gap }}</td>
            <td><div class="timeline-grid timeline-track" role="img" :aria-label="`${months[project.start]} to ${months[project.start + project.length - 1]} ${demoYear + 1}`">
              <span class="timeline-bar" :class="tone(project.health)" :style="{ gridColumn: `${project.start + 1} / span ${project.length}` }" />
            </div></td>
          </tr>
          <tr v-if="!displayed.length"><td :colspan="showAll ? 10 : 9" class="leadership-empty">No projects match these filters.</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <section class="leadership-panel health-section">
    <h3>Intervention Priority</h3>
    <div class="health-priorities">
      <article><h4>Top Critical Projects</h4>
        <p v-for="project in critical" :key="project.project"><strong>{{ project.project }}</strong><span>{{ project.gap }} FTE gap</span></p>
        <p v-if="!critical.length">No delayed projects.</p>
      </article>
      <article><h4>Decisions Required</h4>
        <p v-for="project in decisions" :key="project.project"><strong>{{ project.decision }} · {{ project.project }}</strong><span>Due {{ project.due }}</span></p>
        <p v-if="!decisions.length">No decisions flagged.</p>
      </article>
      <article><h4>Recent Actions</h4>
        <p v-for="project in recent" :key="project.project"><strong>{{ project.project }}</strong><span>Health review recorded</span></p>
        <p v-if="!recent.length">No sample actions match these filters.</p>
        <button type="button" class="leadership-button" @click="actionLog.showModal()">Open Action Log</button>
      </article>
    </div>
  </section>

  <dialog ref="actionLog" class="leadership-panel action-dialog" aria-label="Sample Action Log">
    <div class="leadership-panel-heading"><h3>Sample Action Log</h3>
      <form method="dialog"><button class="leadership-button">Close</button></form>
    </div>
    <ul v-if="ordered.length"><li v-for="project in ordered" :key="project.project">{{ project.project }} — Health review recorded ({{ project.health }})</li></ul>
    <p v-else>No sample actions match these filters.</p>
  </dialog>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { demoMonth, demoProjects, demoYear, months, phases, statuses } from '../../data/leadershipDashboardDemo.js'

const fields = [
  ['program', 'Program'], ['product', 'Product'], ['region', 'Region'], ['area', 'Area'],
  ['gpl', 'GPL'], ['gscLead', 'GSC Lead'], ['wpmFocal', 'WPM Focal'], ['manager', 'Migration Manager']
]
const defaults = Object.fromEntries(fields.map(([key]) => [key, '']))
const options = Object.fromEntries(fields.map(([key]) => [key, [...new Set(demoProjects.map(project => project[key]))].sort()]))
const filters = reactive({ ...defaults })
const status = ref('')
const phase = ref('')
const showAll = ref(false)
const actionLog = ref(null)
const tone = value => ({ 'On Track': 'good', 'At Risk': 'warn', Delayed: 'bad' })[value]

const filtered = computed(() => demoProjects.filter(project => fields.every(([key]) => !filters[key] || filters[key] === project[key])))
const kpis = computed(() => ['', ...statuses].map(value => {
  const rows = filtered.value.filter(project => !value || project.health === value)
  return { value, label: value || 'All Projects', count: rows.length, fte: rows.reduce((sum, project) => sum + project.fte, 0) }
}))
const statusFiltered = computed(() => filtered.value.filter(project => !status.value || project.health === status.value))
const lifecycle = computed(() => phases.map(label => {
  const count = statusFiltered.value.filter(project => project.phase === label).length
  return { label, count, percent: statusFiltered.value.length ? Math.round(count / statusFiltered.value.length * 100) : 0 }
}))
const ordered = computed(() => statusFiltered.value.filter(project => !phase.value || project.phase === phase.value)
  .sort((a, b) => statuses.indexOf(b.health) - statuses.indexOf(a.health) || b.gap - a.gap))
const displayed = computed(() => showAll.value ? ordered.value : ordered.value.slice(0, 5))
const critical = computed(() => ordered.value.filter(project => project.health === 'Delayed').slice(0, 3))
const decisions = computed(() => ordered.value.filter(project => project.health !== 'On Track').slice(0, 3))
const recent = computed(() => ordered.value.slice(0, 3))

function reset() {
  Object.assign(filters, defaults)
  status.value = ''
  phase.value = ''
}
</script>
