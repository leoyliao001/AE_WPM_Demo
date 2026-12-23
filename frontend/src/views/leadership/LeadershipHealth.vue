<template>
  <header class="leadership-section-heading health-section">
    <div><h2>WPM Project Health Status Dashboard</h2><p>Project portfolio based on submitted Migration Intake records.</p></div>
  </header>

  <div class="leadership-panel leadership-filters health-filters">
    <div v-for="[key, label] in fields" :key="key" class="health-filter">
      <mc-select :key="options[key].map(option => option.value).join('|')" :label="label" fit="small" width="full-width"
                 :listsearch="options[key].length > 8" optionsheight="320px" :value.prop="filters[key] || ALL"
                 @optionselected="setFilter(key, $event.detail?.value ?? $event.currentTarget.value)">
        <mc-option :value="ALL">{{ key === 'region' ? 'All regions' : key === 'area' ? allAreasLabel : 'All' }}</mc-option>
        <mc-option v-for="option in options[key]" :key="option.value" :value="option.value">{{ option.label }}</mc-option>
      </mc-select>
    </div>
    <mc-button class="health-reset" appearance="neutral" variant="outlined" fit="small" label="Reset filters" @click="reset"></mc-button>
  </div>

  <p v-if="loading" class="leadership-feedback" role="status">Loading project data...</p>
  <div v-else-if="loadError" class="leadership-feedback" role="alert">
    {{ loadError }} <button type="button" class="leadership-button" @click="retry++">Retry</button>
  </div>
  <template v-else>
    <div class="health-kpis">
      <article class="leadership-panel health-tile">
        <span class="status-pill">All Projects</span>
        <strong>{{ filtered.length }}</strong><small>Projects · {{ totalFte }} FTE</small>
      </article>
      <article v-for="label in ['On Track', 'At Risk', 'Delayed']" :key="label" class="leadership-panel health-tile">
        <span class="status-pill">{{ label }}</span><strong aria-hidden="true">&mdash;</strong><small>Not assessed</small>
      </article>
    </div>

    <section class="leadership-panel health-section health-lifecycle" aria-labelledby="health-lifecycle-title">
      <div class="health-lifecycle-heading">
        <h3 id="health-lifecycle-title">WPM Lifecycle Phase Distribution</h3>
        <button type="button" class="leadership-button health-lifecycle-help" aria-haspopup="dialog"
                @click="openLifecycleHelp">
          <mc-icon icon="mi-info-circle" size="16" aria-hidden="true" />
          <span>How phases are calculated</span>
        </button>
      </div>
      <div class="health-phases">
        <article v-for="stage in stageDistribution" :key="stage.key" class="health-phase">
          <div class="health-phase__top">
            <span class="health-phase__icon" aria-hidden="true"><mc-icon :icon="stage.icon" size="20" /></span>
            <span>{{ stage.label }}</span>
          </div>
          <div class="health-phase__value"><strong>{{ stage.count }}</strong><small>{{ stage.percent }}%</small></div>
          <div class="health-phase__bar" role="progressbar" :aria-label="`${stage.label} share of projects`"
               aria-valuemin="0" aria-valuemax="100" :aria-valuenow="stage.percent">
            <span :style="{ width: `${stage.percent}%` }"></span>
          </div>
        </article>
      </div>
      <dialog ref="lifecycleDialog" class="leadership-panel action-dialog health-lifecycle-dialog" aria-labelledby="health-lifecycle-help-title">
        <div class="leadership-panel-heading">
          <h3 id="health-lifecycle-help-title">How phases are calculated</h3>
          <form method="dialog"><button class="leadership-button" autofocus>Close</button></form>
        </div>
        <div class="health-lifecycle-rules">
          <p>Each project counts once. The system checks the stages in order using saved project records and reports the first stage whose requirements are not yet met. Target dates do not advance a project, and the distribution counts projects, not FTE.</p>
          <dl>
            <template v-for="stage in lifecycleStages" :key="stage.key">
              <dt>{{ stage.label }}</dt>
              <dd>{{ stage.rule }}</dd>
            </template>
          </dl>
          <p><strong>Percentage:</strong> Projects in the phase ÷ all projects matching the current filters × 100, rounded to the nearest whole percent. With no matching projects, every phase shows 0%. Completed projects are still counted in phase 5.</p>
        </div>
      </dialog>
    </section>

    <section class="leadership-panel health-overview">
      <div class="leadership-panel-heading">
        <h3>{{ showAll ? 'All Projects | Project Health Details' : 'Project Health Overview' }}</h3>
        <button v-if="filtered.length > 5" type="button" class="leadership-button" @click="showAll = !showAll">
          {{ showAll ? 'Back to overview' : 'View all projects' }}
        </button>
      </div>
      <div class="leadership-scroll" tabindex="0" role="region" aria-label="Project health and target dates table">
        <table class="leadership-table health-table">
          <thead><tr>
            <th v-for="label in ['Program', 'Product', 'Region', 'Area', 'Project Name', 'Current Phase', 'FTE', 'Health', 'Target Start', 'Target End']"
                :key="label" scope="col">{{ label }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="project in displayed" :key="project.id">
              <td>{{ project.program }}</td><td>{{ project.products.join(', ') || '—' }}</td>
              <td>{{ project.region || '—' }}</td><td>{{ project.areas.join(', ') || '—' }}</td>
              <th scope="row">{{ project.project }}</th>
              <td>
                {{ stageLabels[project.lifecycleStage] || '—' }}
                <mc-tag v-if="project.lifecycleCompleted" appearance="success-weak" fit="small" label="Completed" />
              </td>
              <td>{{ project.fte }}</td>
              <td><span class="status-pill">Not assessed</span></td>
              <td>{{ project.targetStartDate || '—' }}</td><td>{{ project.targetEndDate || '—' }}</td>
            </tr>
            <tr v-if="!displayed.length"><td colspan="10" class="leadership-empty">No projects match these filters.</td></tr>
          </tbody>
        </table>
      </div>
      <p class="leadership-feedback">Health ratings and intervention priorities are not yet reported here.</p>
    </section>
  </template>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import axios from 'axios'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-icon'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-select'
import '@maersk-global/mds-components-core/mc-tag'
import { functions, getProductsForFunction } from '../../data/functionProductMapping.js'
import { getAreasForRegion, regions } from '../../data/regionAreaMapping.js'

const props = defineProps({ active: Boolean })
// mc-select cannot represent an empty-string selection, so "All" uses a sentinel value.
const ALL = '__all__'
const roleFields = [['gpl', 'GPL'], ['gscLead', 'GSC Lead'], ['wpmFocal', 'WPM Focal'], ['manager', 'Migration Manager']]
const fields = [['program', 'Program'], ['product', 'Product'], ['region', 'Region'], ['area', 'Area'], ...roleFields]
const defaults = Object.fromEntries(fields.map(([key]) => [key, '']))
const sortedUnique = values => [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b))
const asOptions = values => values.map(value => ({ value, label: value }))
const products = sortedUnique(functions.flatMap(getProductsForFunction))
const allAreas = sortedUnique(regions.flatMap(getAreasForRegion))
const filters = reactive({ ...defaults })
const projects = ref([])
const loading = ref(true)
const loadError = ref('')
const retry = ref(0)
const showAll = ref(false)
const lifecycleDialog = ref(null)
const areas = computed(() => filters.region ? getAreasForRegion(filters.region) : allAreas)
const allAreasLabel = computed(() => filters.region ? `All areas in ${filters.region}` : 'All areas')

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
  product: asOptions(products),
  region: asOptions(regions),
  area: asOptions(areas.value),
  ...Object.fromEntries(roleFields.map(([key]) => [key, roleOptions(key)])),
}))

const filtered = computed(() => projects.value.filter(project =>
  (!filters.program || filters.program === project.program) &&
  (!filters.product || project.products.includes(filters.product)) &&
  (!filters.region || filters.region === project.region) &&
  (!filters.area || project.areas.includes(filters.area)) &&
  roleFields.every(([key]) => !filters[key] || project[key].some(person => person.email === filters[key]))
))
const totalFte = computed(() => filtered.value.reduce((sum, project) => sum + project.fte, 0))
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
const stageDistribution = computed(() => lifecycleStages.map(stage => {
  const count = filtered.value.filter(project => project.lifecycleStage === stage.key).length
  return { ...stage, count, percent: filtered.value.length ? Math.round(count / filtered.value.length * 100) : 0 }
}))
const displayed = computed(() => showAll.value ? filtered.value : filtered.value.slice(0, 5))

function openLifecycleHelp() {
  lifecycleDialog.value.showModal()
}

watch([() => props.active, retry], async ([active], _, onCleanup) => {
  if (!active) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  loadError.value = ''
  try {
    const { data } = await axios.get('/api/migration-dashboard/health/', { signal: controller.signal })
    if (!Array.isArray(data?.projects)) throw new Error('Invalid project health response')
    if (controller.signal.aborted) return
    projects.value = data.projects
    for (const [key] of fields) {
      if (filters[key] && !options.value[key].some(option => option.value === filters[key])) filters[key] = ''
    }
  } catch (error) {
    if (!controller.signal.aborted) loadError.value = error.response?.data?.error || 'Unable to load project data.'
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })

function setFilter(key, value) {
  value = value === ALL ? '' : value || ''
  if (filters[key] === value) return
  filters[key] = value
  if (key === 'region' && !areas.value.includes(filters.area)) filters.area = ''
  showAll.value = false
}

function reset() {
  Object.assign(filters, defaults)
  showAll.value = false
}
</script>
