<template>
  <header class="leadership-section-heading health-section">
    <div><h2>WPM Project Health Status Dashboard</h2><p>Project portfolio based on submitted Migration Intake records.</p></div>
    <button ref="rulesTrigger" type="button" class="leadership-button" aria-haspopup="dialog" @click="healthHelpDialog.showModal()">ⓘ Calculation rules</button>
  </header>
  <dialog ref="healthHelpDialog" class="leadership-panel calculation-dialog" aria-labelledby="health-rules-title"
          @close="rulesTrigger?.focus()"
          @keydown.esc.prevent="$event.currentTarget.close()">
    <div class="leadership-panel-heading">
      <h3 id="health-rules-title">Project Health Status calculation rules</h3>
      <form method="dialog"><button class="leadership-button" autofocus>Close</button></form>
    </div>
    <div class="calculation-rules">
      <h4>Current Phase and lifecycle distribution</h4>
      <p>Each project counts once, in the first phase whose requirements have not been met. Phases are determined from saved project records, not target dates.</p>
      <dl>
        <template v-for="stage in lifecycleStages" :key="stage.key">
          <dt>{{ stage.label }}</dt>
          <dd>{{ stage.rule }}</dd>
        </template>
      </dl>
      <p><strong>Phase share:</strong> Projects in the phase ÷ all projects matching the filters × 100, rounded to the nearest whole percent. With no matching projects, all phases show 0%. Completed projects remain in phase 5.</p>

      <h4>Stage health (RAG)</h4>
      <p>A stage uses the earliest Planned Start and latest Planned End from its Gantt milestones and cohorts. Health uses today's date and the stage's Planned End; changing the timeline year does not change the status.</p>
      <dl>
        <dt>Completed (dark grey)</dt><dd>All of the stage's Gantt items are complete. This takes precedence over the planned date.</dd>
        <dt>Delayed (red)</dt><dd>The stage is incomplete and today is after Planned End.</dd>
        <dt>At Risk (amber)</dt><dd>The stage is incomplete and Planned End is today or within the next {{ atRiskDays }} calendar days.</dd>
        <dt>On Track (green)</dt><dd>The stage is incomplete and has more than {{ atRiskDays }} calendar days until Planned End.</dd>
        <dt>Not Planned (light grey)</dt><dd>The stage is incomplete and has no Planned End.</dd>
      </dl>
      <p><strong>Project Health:</strong> The Health column uses the Current Phase's status, unless the project is Completed. The five status tiles show each status's share of all projects matching the current filters (status count ÷ filtered project count × 100), alongside project count and FTE. The Overview is sorted Delayed, At Risk, On Track, Completed, then Not Planned.</p>
      <p><strong>Country FTE:</strong> When one or more countries are selected, FTE uses the matching allocations from submitted, locked Scope Statements. Projects without allocations for the selected countries show 0 FTE. Without a Country filter, FTE uses the total from Migration Intake.</p>

      <h4>Timeline and risk details</h4>
      <p>The bar spans the earliest start to the latest end across all five stages. It is clipped to the selected year; its five equal segments show phase order, not actual stage durations. The bar's current stage is the first stage, in the order Initiate, Plan, Execute, M&amp;C, C&amp;RV, whose Gantt milestones do not all have an Actual. Earlier stages are dark grey (completed), the current stage shows its status colour and is marked with a diamond, and later stages are light grey. When every stage is complete, all five segments are dark grey.</p>
      <p>Click the Health badge to see all stages, or a bar segment to see one stage. Each Artefact, Milestone or Cohort item is assessed against its own dates, so it can be delayed even when the stage is On Track. Open risks only shows incomplete items that are At Risk or Delayed.</p>
    </div>
  </dialog>
  <p v-if="demoMode" class="demo-notice">Demo data only · These projects are not saved.</p>

  <div v-show="!showAll" class="leadership-panel leadership-filters health-filters">
    <div v-for="[key, label] in fields" :key="key" class="health-filter">
      <mc-multi-select :key="options[key].map(option => option.value).join('|')" :label="label" fit="small" width="full-width"
                       :listsearch="options[key].length > 8" :listsearchplaceholder="`Search ${label.toLowerCase()}`"
                       optionsheight="320px" :value.prop="filters[key]" :placeholder="filterPlaceholder(key)"
                       @optionselected="setFilter(key, $event)">
        <mc-option v-for="option in options[key]" :key="option.value" :value="option.value">{{ option.label }}</mc-option>
      </mc-multi-select>
    </div>
    <mc-button class="health-reset" appearance="neutral" variant="outlined" fit="small" label="Reset filters" @click="reset"></mc-button>
  </div>

  <p v-if="loading" class="leadership-feedback" role="status">Loading project data...</p>
  <div v-else-if="loadError" class="leadership-feedback" role="alert">
    {{ loadError }} <button type="button" class="leadership-button" @click="retry++">Retry</button>
  </div>
  <template v-else>
    <div v-if="showAll" class="health-all__top">
      <div>
        <h3>ALL PROJECTS | PROJECT HEALTH DETAILS</h3>
        <p>Project details and intervention priorities</p>
      </div>
      <button type="button" class="leadership-button health-all__back" @click="toggleShowAll(false)">← Back to Project Health</button>
    </div>
    <template v-else>
    <section class="leadership-panel health-section health-summary" aria-labelledby="health-summary-title">
      <h3 id="health-summary-title">Portfolio Health Summary</h3>
      <div class="health-kpis">
        <article class="health-tile">
          <span class="status-pill">All Projects</span>
          <strong>{{ filtered.length }}</strong><small>Projects · {{ totalFte }} FTE</small>
        </article>
        <article v-for="tile in healthTiles" :key="tile.key" class="health-tile">
          <span class="health-pill" :class="tile.key">{{ tile.label }}</span>
          <div class="health-tile__count-row">
            <strong>{{ tile.count }}</strong>
            <span class="health-tile__share">{{ tile.percent.toFixed(1) }}%</span>
          </div>
          <small>Projects · {{ tile.fte }} FTE</small>
        </article>
      </div>
    </section>

    <section class="leadership-panel health-section health-lifecycle" aria-labelledby="health-lifecycle-title">
      <div class="health-lifecycle-heading">
        <h3 id="health-lifecycle-title">WPM Lifecycle Phase Distribution</h3>
      </div>
      <div class="health-phases">
        <article v-for="stage in stageDistribution" :key="stage.key" class="health-phase">
          <div class="health-phase__top">
            <span class="health-phase__icon" aria-hidden="true"><mc-icon :icon="stage.icon" size="20" /></span>
            <span>{{ stage.label }}</span>
          </div>
          <div class="health-phase__value"><strong>{{ stage.count }}</strong><small>{{ stage.percent.toFixed(1) }}% of projects</small></div>
          <div class="health-phase__bar" role="progressbar" :aria-label="`${stage.label} share of projects`"
               aria-valuemin="0" aria-valuemax="100" :aria-valuenow="stage.percent">
            <span :style="{ width: `${stage.percent}%` }"></span>
          </div>
          <div class="health-phase__breakdown" :aria-label="`${stage.label} Gantt health counts`">
            <div v-for="status in stageHealthStatuses" :key="status.key" class="health-phase__status">
              <span class="health-phase__dot" :class="status.key" aria-hidden="true"></span>
              <span>{{ status.label }}</span>
              <strong>{{ stage.statusCounts[status.key] }}</strong>
            </div>
            <div class="health-phase__no-plan">
              <span>No Gantt plan</span>
              <strong>{{ stage.noGanttPlan }}</strong>
            </div>
          </div>
        </article>
      </div>
    </section>
    </template>

    <section class="health-overview" :class="{ 'health-overview--all': showAll }" aria-labelledby="health-overview-title">
      <div class="health-overview__heading">
        <h3 id="health-overview-title" class="health-overview__title">
          {{ showAll ? 'PROJECT DETAILS' : 'PROJECT HEALTH OVERVIEW (Sorted by criticality)' }}
        </h3>
        <label v-if="timelineYears.length > 1" class="health-overview__year">
          Timeline year
          <select v-model="timelineYear">
            <option v-for="year in timelineYears" :key="year" :value="year">{{ year }}</option>
          </select>
        </label>
      </div>
      <div class="health-overview__scroll" tabindex="0" role="region" aria-label="Project stage health table">
        <table class="health-overview__table">
          <colgroup>
            <col style="width: 110px"><col style="width: 110px"><col style="width: 70px"><col style="width: 100px">
            <col style="width: 200px"><col style="width: 120px"><col style="width: 55px"><col style="width: 95px">
            <col v-for="month in timelineMonths" :key="month" style="width: 62px">
          </colgroup>
          <thead><tr>
            <th v-for="label in ['Program', 'Product', 'Region', 'Area', 'Project Name', 'Current Phase', 'FTE', 'Health']"
                :key="label" scope="col">{{ label }}</th>
            <th v-for="month in timelineMonths" :key="month" scope="col" class="health-timeline__month">{{ month }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="{ project, range, band } in timelineRows" :key="project.id">
              <td :title="project.program">{{ project.program }}</td>
              <td :title="project.products.join(', ')">{{ project.products.join(', ') || '—' }}</td>
              <td>{{ project.region || '—' }}</td>
              <td :title="project.areas.join(', ')">{{ project.areas.join(', ') || '—' }}</td>
              <th scope="row" :title="project.project">{{ project.project }}</th>
              <td :title="stageLabels[project.lifecycleStage]">{{ stageLabels[project.lifecycleStage] || '—' }}</td>
              <td>{{ fteForProject(project) }}</td>
              <td>
                <button type="button" class="health-pill" :class="project.health"
                        :aria-label="`${project.project}: ${healthLabels[project.health]}. Show project health details`"
                        aria-haspopup="dialog"
                        @click="openSidebar(project)">{{ healthLabels[project.health] }}</button>
              </td>
              <td :colspan="timelineMonths.length" class="health-timeline">
                <div v-if="band" class="health-timeline__plot">
                  <div class="health-timeline__band" :style="{ left: `${band.left}%`, width: `${band.width}%` }">
                    <button v-for="stage in project.stages" :key="stage.id" type="button" class="health-timeline__segment"
                            :class="[stageBarStatus(project, stage), { 'current-phase-marker': ganttCurrentStage(project) === stage.id }]"
                            :title="stageBarLabel(stage, stageBarStatus(project, stage))"
                            :aria-label="`${project.project}: ${stageBarLabel(stage, stageBarStatus(project, stage))}. Show details`"
                            aria-haspopup="dialog"
                            @click="openSidebar(project, stage.id)">
                      <span class="health-timeline__label">{{ stageBarNames[stage.id] }}</span>
                      <span class="health-timeline__label--compact">{{ compactStageNames[stage.id] }}</span>
                      <span class="health-timeline__label--initials">{{ stageInitials[stage.id] }}</span>
                    </button>
                  </div>
                </div>
                <span v-else class="health-timeline__empty">
                  {{ range ? `Outside project plan in ${timelineYear}` : 'No Gantt plan' }}
                </span>
              </td>
            </tr>
            <tr v-if="!timelineRows.length"><td :colspan="8 + timelineMonths.length" class="leadership-empty">No projects match these filters.</td></tr>
          </tbody>
        </table>
      </div>
      <button v-if="!showAll" type="button" class="health-overview__viewall" @click="toggleShowAll(true)">View all projects →</button>
    </section>

    <section class="health-overview health-all__interventions" aria-labelledby="health-interventions-title">
      <div class="health-overview__heading">
        <h3 id="health-interventions-title" class="health-overview__title">INTERVENTION PRIORITY</h3>
      </div>
      <div class="health-all__boxes">
        <div v-for="group in interventionGroups" :key="group.key" class="health-all__box" :class="group.key">
          <h4>{{ group.title }}</h4>
          <ul v-if="group.projects.length">
            <li v-for="project in group.projects" :key="project.id">
              <span class="health-all__dot" aria-hidden="true"></span>
              <div>
                <b>{{ project.project }}</b>
                <small>{{ project.products.join(', ') || '—' }} · {{ project.region || '—' }} · {{ project.areas.join(', ') || '—' }} | {{ fteForProject(project) }} FTE | {{ stageLabels[project.lifecycleStage] || '—' }}</small>
              </div>
            </li>
          </ul>
          <p v-else>No projects in this category.</p>
        </div>
      </div>
    </section>

    <Teleport to="body">
      <dialog v-if="sidebar" ref="sidebarEl" class="health-sidebar" aria-labelledby="health-sidebar-title"
              @close="sidebar = null" @click.self="$event.currentTarget.close()" @keydown.esc.prevent="$event.currentTarget.close()">
        <header class="health-sidebar__header">
          <div>
            <h3 id="health-sidebar-title">{{ sidebar.project.project }}</h3>
            <p>Current Phase: {{ stageLabels[sidebar.project.lifecycleStage] }}</p>
            <p>Project Health: <span class="health-pill" :class="sidebar.project.health">{{ healthLabels[sidebar.project.health] }}</span></p>
            <p v-if="demoMode">Demo project · Not saved</p>
          </div>
          <form method="dialog"><button class="leadership-button" autofocus>Close</button></form>
        </header>
        <div class="health-sidebar__body">
          <div class="health-sidebar__summary">
            <span class="health-pill delayed">{{ sidebarCounts.delayed }} Delayed</span>
            <span class="health-pill at_risk">{{ sidebarCounts.at_risk }} At Risk</span>
            <span>{{ sidebarCounts.completed }} of {{ sidebarCounts.total }} items completed</span>
            <label><input v-model="issuesOnly" type="checkbox"> Open risks only</label>
          </div>
          <details v-for="stage in sidebarStages" :key="stage.id" class="health-sidebar__stage" :open="stage.expanded">
            <summary class="health-sidebar__stage-head">
              <h4>{{ stageLabels[stage.id] }}</h4>
              <small>{{ stage.counts.delayed + stage.counts.at_risk }} open · {{ stage.counts.completed }}/{{ stage.counts.total }} complete</small>
              <span class="health-pill" :class="stage.health">{{ healthLabels[stage.health] }}</span>
            </summary>
            <p v-if="isIssue(stage.health)" class="health-sidebar__reason">{{ issueReason(stage) }}</p>
            <ul v-if="stage.manualRisks && stage.manualRisks.length" class="health-sidebar__manual-risks">
              <li v-for="risk in stage.manualRisks" :key="risk.artefactId">
                <strong>{{ risk.artefact }} · At Risk</strong>
                <span>{{ risk.comment }}</span>
              </li>
            </ul>
            <dl class="health-sidebar__dates">
              <div><dt>Planned Start</dt><dd>{{ formatDate(stage.plannedStart) }}</dd></div>
              <div><dt>Planned End</dt><dd>{{ formatDate(stage.plannedEnd) }}</dd></div>
              <div><dt>Latest Actual Completion</dt><dd>{{ stage.actualEnd ? formatDate(stage.actualEnd) : 'Not recorded' }}</dd></div>
            </dl>
            <div v-for="artefact in stage.artefacts" :key="artefact.id" class="health-sidebar__artefact">
              <h5><span>Artefact</span> {{ artefact.name }}</h5>
              <div v-for="milestone in artefact.milestones" :key="milestone.id" class="health-sidebar__milestone">
                <h6><span>Milestone</span> {{ milestone.name }}</h6>
                <ul>
                  <li v-for="issue in milestone.items" :key="issue.cohort">
                    <div class="health-sidebar__item-head">
                      <strong><small v-if="issue.cohort">Cohort</small> {{ issue.cohort || 'Project level' }}</strong>
                      <span class="health-pill" :class="issue.health">{{ healthLabels[issue.health] }}</span>
                    </div>
                    <p class="health-sidebar__reason">
                      {{ issue.manualAtRisk ? 'Manually marked At Risk.' : itemReason(issue) }}
                    </p>
                    <dl class="health-sidebar__dates">
                      <div><dt>Planned Start</dt><dd>{{ formatDate(issue.plannedStart) }}</dd></div>
                      <div><dt>Planned End</dt><dd>{{ formatDate(issue.plannedEnd) }}</dd></div>
                      <div><dt>Actual Completion</dt><dd>{{ issue.actualEnd ? formatDate(issue.actualEnd) : 'Not recorded' }}</dd></div>
                    </dl>
                  </li>
                </ul>
              </div>
            </div>
            <p v-if="!stage.artefacts.length" class="health-sidebar__empty">{{ issuesOnly ? 'No open delayed or at-risk items.' : 'No milestone or cohort rows in Gantt.' }}</p>
          </details>
        </div>
        <footer class="health-sidebar__footer">
          <router-link v-if="!demoMode" class="leadership-button" :to="`/migration-dashboard/${sidebar.project.id}/gantt?from=health`">Open Gantt</router-link>
          <span v-else>Demo only · No linked Gantt project</span>
        </footer>
      </dialog>
    </Teleport>
  </template>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import axios from 'axios'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-icon'
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import { functions, getProductsForFunction } from '../../data/functionProductMapping.js'
import { getAreasForRegion, regions } from '../../data/regionAreaMapping.js'
import { loadIntakeOptions } from '../../data/intakeOptions.js'
import { buildHealthTimeline, projectTimelineRange } from '../../utils/healthTimeline.js'

const props = defineProps({ active: Boolean })
const demoMode = import.meta.env.DEV && new URLSearchParams(location.search).get('healthDemo') === '1'
const roleFields = [['gpl', 'GPL'], ['gscHead1', 'GSC Head-1'], ['wpmFocal', 'WPM Focal'], ['manager', 'Migration Manager']]
const healthStatusOptions = [
  { value: 'on_track', label: 'On track' },
  { value: 'at_risk', label: 'At risk' },
  { value: 'delayed', label: 'Delayed' },
  { value: 'completed', label: 'Completed' },
  { value: 'not_planned', label: 'Not Planned' },
]
const fields = [['program', 'Program'], ['product', 'Product'], ['region', 'Region'], ['area', 'Area'], ['country', 'Country'], ['health', 'Health Status'], ...roleFields]
const emptyFilters = () => Object.fromEntries(fields.map(([key]) => [key, []]))
const sortedUnique = values => [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b))
const asOptions = values => values.map(value => ({ value, label: value }))
const products = computed(() => sortedUnique(functions.flatMap(getProductsForFunction)))
const allAreas = computed(() => sortedUnique(regions.flatMap(getAreasForRegion)))
const filters = reactive(emptyFilters())
const projects = ref([])
const loading = ref(true)
const loadError = ref('')
const retry = ref(0)
const atRiskDays = ref(7)
const currentYear = new Date().getFullYear()
const timelineYear = ref(currentYear)
const sidebar = ref(null)
const showAll = ref(false)
const issuesOnly = ref(false)
const sidebarEl = ref(null)
const healthHelpDialog = ref(null)
const rulesTrigger = ref(null)
const areas = computed(() => filters.region.length
  ? sortedUnique(filters.region.flatMap(region => getAreasForRegion(region)))
  : allAreas.value)
const countries = computed(() => sortedUnique(projects.value
  .filter(project => (!filters.program.length || filters.program.includes(project.program)) &&
    (!filters.product.length || project.products.some(product => filters.product.includes(product))) &&
    (!filters.region.length || filters.region.includes(project.region)) &&
    (!filters.area.length || project.areas.some(area => filters.area.includes(area))))
  .flatMap(project => projectCountries(project))))
const projectCountries = project => [...new Set([
  ...(project.countries || []),
  ...Object.keys(project.countryFte || {}),
])]

function roleOptions(key) {
  const people = new Map(projects.value.flatMap(project => project[key].map(person => [person.email, person.name])))
  const duplicateNames = new Set()
  const seen = new Set()
  for (const name of people.values()) {
    if (seen.has(name)) duplicateNames.add(name)
    seen.add(name)
  }
  return [...people].map(([value, name]) => ({ value, label: duplicateNames.has(name) ? `${name} (${value})` : name }))
    .sort((a, b) => a.label.localeCompare(b.label))
}

const options = computed(() => ({
  program: asOptions(sortedUnique(projects.value.map(project => project.program))),
  product: asOptions(products.value),
  region: asOptions(regions),
  area: asOptions(areas.value),
  country: asOptions(countries.value),
  health: healthStatusOptions,
  ...Object.fromEntries(roleFields.map(([key]) => [key, roleOptions(key)])),
}))

const filtered = computed(() => projects.value.filter(project =>
  (!filters.program.length || filters.program.includes(project.program)) &&
  (!filters.product.length || project.products.some(product => filters.product.includes(product))) &&
  (!filters.region.length || filters.region.includes(project.region)) &&
  (!filters.area.length || project.areas.some(area => filters.area.includes(area))) &&
  (!filters.country.length || projectCountries(project).some(country => filters.country.includes(country))) &&
  (!filters.health.length || filters.health.includes(project.health)) &&
  roleFields.every(([key]) => !filters[key].length || project[key].some(person => filters[key].includes(person.email)))
))
const fteForProject = project => filters.country.length
  ? filters.country.reduce((sum, country) => sum + (Number(project.countryFte?.[country]) || 0), 0)
  : project.fte
const totalFte = computed(() => filtered.value.reduce((sum, project) => sum + fteForProject(project), 0))
const lifecycleStages = [
  { key: 'initiate', label: '1. Initiate', icon: 'mi-flag',
    rule: 'Stakeholder Registration, Opportunity Assessment, Scope Statement, Business Case, Project Charter and Approvals must all be secured. A Gantt plan must exist, and Resources must be confirmed against the current Scope version. Safety & Resilience does not block this phase.' },
  { key: 'plan', label: '2. Plan', icon: 'mi-map',
    rule: 'Resources must match the locked Scope FTE, and each position requiring recruitment must have a Requisition ID and be marked Onboarded. A Gantt plan must exist. Foundational Training planning, Knowledge Transfer delivery ownership and material readiness must each show 100%, and KPI definitions must be submitted for every Resources cohort.' },
  { key: 'execute', label: '3. Execute', icon: 'mi-play-circle',
    rule: 'Access & Enablement must be secured. Training evidence must be uploaded. Every position in each Resources cohort must have a matching training record with a name, APMM ID, valid Knowledge Transfer score and, where required, a valid Foundational Training score.' },
  { key: 'monitor_control', label: '4. Monitor & Control', icon: 'mi-chart-bars-vertical',
    rule: 'Safety & Resilience must be fully signed off, and each cohort must have a saved result for every KPI week, including any Hypercare extensions.' },
  { key: 'close_realize_value', label: '5. Close & Realise Value', icon: 'mi-check-circle',
    rule: 'After the first four stages are complete, the project enters this phase. Once Lessons Learnt has been submitted and Decisions & Agreements has been confirmed, the project receives a Completed tag and remains in phase 5.' },
]
const stageLabels = Object.fromEntries(lifecycleStages.map(stage => [stage.key, stage.label.replace(/^\d\.\s/, '')]))
const stageHealthStatuses = [
  { key: 'on_track', label: 'On Track' },
  { key: 'at_risk', label: 'At Risk' },
  { key: 'delayed', label: 'Delayed' },
  { key: 'completed', label: 'Completed' },
]
const stageDistribution = computed(() => lifecycleStages.map(stage => {
  const projectsInStage = filtered.value.filter(project => project.lifecycleStage === stage.key)
  const healthForProjectStage = project => project.stages.find(projectStage => projectStage.id === stage.key)?.health
  const statusCounts = Object.fromEntries(stageHealthStatuses.map(status => [
    status.key,
    projectsInStage.filter(project => healthForProjectStage(project) === status.key).length,
  ]))
  const noGanttPlan = projectsInStage.filter(project => healthForProjectStage(project) === 'not_planned').length
  return {
    ...stage,
    count: projectsInStage.length,
    percent: filtered.value.length ? projectsInStage.length / filtered.value.length * 100 : 0,
    statusCounts,
    noGanttPlan,
  }
}))
const healthLabels = {
  delayed: 'Delayed', at_risk: 'At Risk', on_track: 'On Track', completed: 'Completed', not_planned: 'Not Planned',
}
const healthRank = Object.fromEntries(Object.keys(healthLabels).map((key, index) => [key, index]))
const healthTiles = computed(() => ['on_track', 'at_risk', 'delayed', 'completed', 'not_planned'].map(key => {
  const matches = filtered.value.filter(project => project.health === key)
  const total = filtered.value.length
  return {
    key,
    label: healthLabels[key],
    count: matches.length,
    percent: total ? matches.length / total * 100 : 0,
    fte: matches.reduce((sum, project) => sum + fteForProject(project), 0),
  }
}))
const sortedProjects = computed(() => [...filtered.value].sort((a, b) =>
  healthRank[a.health] - healthRank[b.health] || a.project.localeCompare(b.project)))
const stageBarNames = { ...stageLabels, monitor_control: 'M&C', close_realize_value: 'C&RV' }
const compactStageNames = { ...stageBarNames, initiate: 'Init.', execute: 'Exec.' }
const stageInitials = { initiate: 'I', plan: 'P', execute: 'E', monitor_control: 'MC', close_realize_value: 'CR' }
const monthFormat = new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' })
const timelineMonths = computed(() => Array.from({ length: 12 }, (_, month) =>
  `${monthFormat.format(new Date(Date.UTC(timelineYear.value, month, 1)))}'${String(timelineYear.value).slice(-2)}`))
const timelineRanges = computed(() => new Map(projects.value.map(project => [project.id, projectTimelineRange(project.stages)])))
const timelineYears = computed(() => {
  const years = new Set([currentYear])
  for (const range of timelineRanges.value.values()) {
    if (!range) continue
    const last = range.end.getUTCFullYear()
    for (let year = range.start.getUTCFullYear(); year <= last; year++) years.add(year)
  }
  return [...years].sort((a, b) => a - b)
})
const timelineRows = computed(() => sortedProjects.value.map(project => {
  const range = timelineRanges.value.get(project.id)
  return { project, range, band: buildHealthTimeline(range, timelineYear.value) }
}))
const interventionGroups = computed(() => [['delayed', 'SCHEDULE FOLLOW-UP'], ['at_risk', 'ENHANCED MONITORING']]
  .map(([key, title]) => ({ key, title, projects: sortedProjects.value.filter(project => project.health === key) })))

function toggleShowAll(value) {
  showAll.value = value
  window.scrollTo(0, 0)
}
const dateFormat = new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' })
const formatDate = value => value ? dateFormat.format(new Date(`${value}T00:00:00Z`)) : '—'
// Bar position comes from Gantt: the first stage (in lifecycle order) whose milestones do not all have an Actual.
const ganttCurrentStage = project => project.stages.find(stage => stage.health !== 'completed')?.id ?? null
function stageBarStatus(project, stage) {
  if (stage.health === 'completed') return 'completed'
  return stage.id === ganttCurrentStage(project) ? stage.health : 'upcoming'
}
const stageBarLabel = (stage, status = stage.health) => `${stageLabels[stage.id]}: ${status === 'upcoming' ? 'Upcoming' : healthLabels[status]} · `
  + (stage.plannedStart ? `${formatDate(stage.plannedStart)} – ${formatDate(stage.plannedEnd)}` : 'No Gantt dates')
const isIssue = health => health === 'delayed' || health === 'at_risk'
const countItems = items => ({
  total: items.length,
  delayed: items.filter(item => item.health === 'delayed').length,
  at_risk: items.filter(item => item.health === 'at_risk').length,
  completed: items.filter(item => item.health === 'completed').length,
})
const sidebarScope = computed(() => {
  if (!sidebar.value) return []
  const { project, stageId } = sidebar.value
  const stages = stageId ? project.stages.filter(stage => stage.id === stageId) : [...project.stages]
  stages.sort((a, b) => Number(b.id === project.lifecycleStage) - Number(a.id === project.lifecycleStage))
  return stages
})
const sidebarCounts = computed(() => countItems(sidebarScope.value.flatMap(stage => stage.items)))
const sidebarStages = computed(() => sidebarScope.value.map((stage, index) => {
  const counts = countItems(stage.items)
  const items = issuesOnly.value ? stage.items.filter(item => isIssue(item.health)) : stage.items
  return { ...stage, counts, expanded: index === 0 || counts.delayed + counts.at_risk > 0, artefacts: groupItems(items) }
}))

function issueReason({ daysUntilPlannedEnd: days }) {
  if (days === 0) return 'Due today and not completed.'
  const count = Math.abs(days)
  const duration = `${count} ${count === 1 ? 'day' : 'days'}`
  return days < 0 ? `${duration} overdue and not completed.` : `Due in ${duration} and not completed.`
}

function itemReason(item) {
  if (isIssue(item.health)) return issueReason(item)
  if (item.health === 'completed') {
    if (!item.plannedEnd || !item.actualEnd) return 'Marked complete in Gantt.'
    return item.actualEnd > item.plannedEnd ? 'Completed after Planned End.' : 'Completed by Planned End.'
  }
  return item.health === 'not_planned' ? 'No planned dates in Gantt.' : issueReason(item)
}

function groupItems(items) {
  const artefacts = new Map()
  for (const issue of [...items].sort((a, b) => healthRank[a.health] - healthRank[b.health]
    || a.daysUntilPlannedEnd - b.daysUntilPlannedEnd)) {
    if (!artefacts.has(issue.artefactId)) {
      artefacts.set(issue.artefactId, { id: issue.artefactId, name: issue.artefact, milestones: new Map() })
    }
    const { milestones } = artefacts.get(issue.artefactId)
    if (!milestones.has(issue.milestoneId)) {
      milestones.set(issue.milestoneId, { id: issue.milestoneId, name: issue.milestone, items: [] })
    }
    milestones.get(issue.milestoneId).items.push(issue)
  }
  return [...artefacts.values()].map(artefact => ({ ...artefact, milestones: [...artefact.milestones.values()] }))
}

async function openSidebar(project, stageId = '') {
  issuesOnly.value = false
  sidebar.value = { project, stageId }
  await nextTick()
  sidebarEl.value?.showModal()
}

watch([() => props.active, retry], async ([active], _, onCleanup) => {
  if (!active) {
    sidebar.value = null
    showAll.value = false
    return
  }
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  loadError.value = ''
  try {
    await loadIntakeOptions({ force: true })
    const data = import.meta.env.DEV && demoMode
      ? (await import('./healthDemo.js')).buildHealthDemo()
      : (await axios.get('/api/migration-dashboard/health/', { signal: controller.signal })).data
    if (!Array.isArray(data?.projects)) throw new Error('Invalid project health response')
    if (controller.signal.aborted) return
    projects.value = data.projects
    if (!timelineYears.value.includes(timelineYear.value)) timelineYear.value = currentYear
    if (Number.isFinite(data.atRiskDays)) atRiskDays.value = data.atRiskDays
    for (const [key] of fields) {
      const available = new Set(options.value[key].map(option => option.value))
      filters[key] = filters[key].filter(value => available.has(value))
    }
  } catch (error) {
    if (!controller.signal.aborted) loadError.value = error.response?.data?.error || 'Unable to load project data.'
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })

function setFilter(key, event) {
  const selected = Array.isArray(event?.detail)
    ? event.detail
    : Array.isArray(event?.detail?.value)
      ? event.detail.value
      : []
  const available = new Set(options.value[key].map(option => option.value))
  filters[key] = [...new Set(selected
    .map(option => typeof option === 'string' ? option : option?.value)
    .filter(value => typeof value === 'string' && available.has(value)))]
  if (key === 'region') filters.area = filters.area.filter(area => areas.value.includes(area))
  if (key !== 'country') filters.country = filters.country.filter(country => countries.value.includes(country))
}

function filterPlaceholder(key) {
  if (filters[key].length) return `${filters[key].length} selected`
  if (key === 'region') return 'All regions'
  if (key === 'area') return filters.region.length ? 'All areas in selected regions' : 'All areas'
  if (key === 'country') return 'All countries'
  return 'All'
}

function reset() {
  Object.assign(filters, emptyFilters())
}
</script>
