<template>
  <PageShell
    class="portfolio-page"
    title="Portfolio Overview"
    back-link-to-topbar
    full-width
  >
    <template #header-extra>
      <button class="portfolio-button portfolio-export" type="button" :disabled="!filteredProjects.length" @click="exportCsv">
        <mc-icon icon="mi-arrow-to-bottom" size="20" aria-hidden="true" />
        Export
      </button>
    </template>

    <div class="portfolio-content">
      <div v-if="loadError" class="portfolio-error" role="alert">
        <span>{{ loadError }}</span>
        <button class="portfolio-button" type="button" @click="loadProjects()">Retry</button>
      </div>

      <nav class="portfolio-tabs" aria-label="Portfolio view">
        <button type="button" :aria-pressed="scope === 'mine'" @click="scope = 'mine'">My Projects</button>
        <button type="button" :aria-pressed="scope === 'all'" @click="scope = 'all'">All Projects</button>
      </nav>

      <section class="metrics" aria-label="Portfolio metrics">
        <article class="metric">
          <div class="metric-label"><mc-icon icon="mi-folder" color="#56a9c8" size="24" aria-hidden="true" />Assigned Projects</div>
          <div class="metric-value">{{ metrics.projectCount }}</div>
          <div class="metric-foot">{{ metrics.activeCount }} currently active</div>
        </article>
        <article class="metric">
          <div class="metric-label"><mc-icon icon="mi-users" color="#56a9c8" size="24" aria-hidden="true" />Total Scope</div>
          <div class="metric-value">{{ formatNumber(metrics.totalFte) }}<span>FTE</span></div>
          <div class="metric-foot">{{ formatNumber(metrics.averageFte) }} average per project</div>
        </article>
        <article class="metric metric--green">
          <div class="metric-label"><mc-icon icon="mi-check-circle" color="#008d62" size="24" aria-hidden="true" />On Track</div>
          <div class="metric-value">{{ metrics.onTrack }}</div>
          <div class="metric-foot">{{ metrics.onTrackPercent }}% of portfolio</div>
        </article>
        <article class="metric metric--amber">
          <div class="metric-label"><mc-icon icon="mi-exclamation-triangle" color="#df8c00" size="24" aria-hidden="true" />At Risk</div>
          <div class="metric-value">{{ metrics.atRisk }}</div>
          <div class="metric-foot">Needs mitigation / attention</div>
        </article>
        <article class="metric">
          <div class="metric-label"><mc-icon icon="mi-calendar" color="#56a9c8" size="24" aria-hidden="true" />Upcoming Go-Lives</div>
          <div class="metric-value">{{ metrics.upcomingGoLives }}</div>
          <div class="metric-foot">Next 90 days · based on target end date</div>
        </article>
      </section>

      <section class="manager-card" aria-label="Migration Manager visibility">
        <div class="table-head">
          <h2>Migration Manager Focus &amp; Workload</h2>
          <span class="record-count">{{ managerSummary.length }} managers</span>
        </div>
        <p>Based on the projects in this view. FTE is migration scope, not manager effort. Shared projects count for each manager.</p>
        <div v-if="!managerSummary.length" class="empty-state">No assigned Migration Managers in this view.</div>
        <div v-else class="table-scroll">
          <table>
            <thead><tr><th>Migration Manager</th><th>Projects</th><th>Migration scope FTE</th><th>Focus: phase</th><th>Focus: region</th><th>RAG status</th></tr></thead>
            <tbody>
              <tr v-for="manager in managerSummary" :key="manager.email">
                <td><strong>{{ manager.name }}</strong></td>
                <td>{{ manager.count }}</td>
                <td>{{ formatNumber(manager.fte) }}</td>
                <td>{{ formatBreakdown(manager.phases) }}</td>
                <td>{{ formatBreakdown(manager.regions) }}</td>
                <td>{{ formatBreakdown(manager.statuses) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="toolbar" aria-label="Project filters">
        <div class="search-field">
          <input v-model="search" type="search" placeholder="Search project name or ID" aria-label="Search project name or ID" />
        </div>
        <select v-model="statusFilter" aria-label="Filter by RAG status">
          <option value="">All RAG statuses</option>
          <option value="On Track">On Track</option>
          <option value="At Risk">At Risk</option>
          <option value="Off Track">Off Track</option>
        </select>
        <select v-model="phaseFilter" aria-label="Filter by phase">
          <option value="">All phases</option>
          <option v-for="phase in phases" :key="phase" :value="phase">{{ phase }}</option>
        </select>
        <select v-model="regionFilter" aria-label="Filter by region">
          <option value="">All regions</option>
          <option v-for="region in regions" :key="region" :value="region">{{ region }}</option>
        </select>
        <button class="portfolio-button" type="button" @click="resetFilters">Reset</button>
      </section>

      <section class="table-card">
        <div class="table-head">
          <h2>Assigned Projects</h2>
          <span class="record-count">{{ filteredProjects.length }} projects</span>
        </div>
        <div v-if="loading" class="empty-state">Loading projects…</div>
        <div v-else-if="!filteredProjects.length" class="empty-state">
          No projects match the selected filters.
        </div>
        <div v-else class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Product</th>
                <th>Project Name</th>
                <th>Migration Manager</th>
                <th>Region</th>
                <th>Area</th>
                <th>Migration Type</th>
                <th>RAG</th>
                <th>Phase</th>
                <th>Migration Ambition</th>
                <th>Progress</th>
                <th>Request ID</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="project in filteredProjects"
                :key="project.id"
                tabindex="0"
                @click="openProject(project.id)"
                @keydown.enter="openProject(project.id)"
              >
                <td>{{ displayProducts(project) }}</td>
                <td><strong class="project-name">{{ project.projectName || '—' }}</strong></td>
                <td @click.stop @keydown.enter.stop>
                  <div>{{ project.migrationManagers.length ? project.migrationManagers.map(manager => manager.name).join(', ') : 'Unassigned' }}</div>
                  <button v-if="project.canEditManagers && editingId !== project.id" class="edit-managers" type="button" @click="startEditing(project)">Edit</button>
                  <div v-if="editingId === project.id" class="manager-editor">
                    <p>Select one or more managers. Existing locks remain in place.</p>
                    <label v-for="manager in editOptions" :key="manager.email">
                      <input v-model="selectedManagers" type="checkbox" :value="manager.email" /> {{ manager.name }}
                    </label>
                    <p v-if="!editOptions.length">No Migration Managers are available in Migration Team.</p>
                    <p v-if="editError" role="alert">{{ editError }}</p>
                    <button class="portfolio-button" type="button" :disabled="saving" @click="saveManagers(project)">{{ saving ? 'Saving…' : 'Save' }}</button>
                    <button class="portfolio-button" type="button" :disabled="saving" @click="editingId = null">Cancel</button>
                  </div>
                </td>
                <td>{{ project.region || '—' }}</td>
                <td>{{ displayAreas(project) }}</td>
                <td>{{ project.migrationType || '—' }}</td>
                <td><span class="rag-pill" :class="ragClass(project)">{{ ragLabel(project) }}</span></td>
                <td>{{ phaseLabel(project) }}</td>
                <td><strong>{{ formatNumber(projectFte(project)) }}</strong></td>
                <td>
                  <div class="progress-track" aria-hidden="true">
                    <span :style="{ width: `${projectProgress(project)}%` }" />
                  </div>
                  <span class="progress-label">{{ projectProgress(project) }}%</span>
                </td>
                <td>{{ project.migrationRequestId || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <footer class="table-footer">
          <span><strong>Open a project:</strong> click any row to view details and track progress.</span>
          <span>Showing {{ filteredProjects.length }} of {{ scopedProjects.length }} projects</span>
        </footer>
      </section>
    </div>
  </PageShell>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import '@maersk-global/mds-components-core/mc-icon'
import PageShell from '../components/PageShell.vue'
import { overallProgress } from '../utils/migrationDashboardProgress.js'

const router = useRouter()
const projects = ref([])
const loading = ref(false)
const loadError = ref('')
const search = ref('')
const statusFilter = ref('')
const phaseFilter = ref('')
const regionFilter = ref('')
const scope = ref('all')
const managerOptions = ref([])
const editingId = ref(null)
const selectedManagers = ref([])
const editError = ref('')
const saving = ref(false)
const phases = ['Initiate', 'Plan', 'Execute', 'Monitor & Control', 'Close & Realize Value']

const scopedProjects = computed(() => scope.value === 'mine' ? projects.value.filter(project => project.isMine) : projects.value)
const regions = computed(() => [...new Set(scopedProjects.value.map(project => project.region).filter(Boolean))].sort())
const filteredProjects = computed(() => {
  const query = search.value.trim().toLowerCase()
  return scopedProjects.value.filter(project => {
    if (statusFilter.value && ragLabel(project) !== statusFilter.value) return false
    if (phaseFilter.value && phaseLabel(project) !== phaseFilter.value) return false
    if (regionFilter.value && project.region !== regionFilter.value) return false
    return !query || `${project.projectName || ''} ${project.migrationRequestId || ''} ${project.migrationManagers.map(manager => manager.name).join(' ')}`.toLowerCase().includes(query)
  })
})

const editOptions = computed(() => {
  const project = projects.value.find(item => item.id === editingId.value)
  const options = managerOptions.value.map(person => ({ email: person.email, name: person.fullName || person.email }))
  for (const person of project?.migrationManagers || []) {
    if (!options.some(option => option.email === person.email)) options.push(person)
  }
  return options
})

const managerSummary = computed(() => {
  const managers = new Map()
  for (const project of filteredProjects.value) {
    for (const person of project.migrationManagers) {
      if (!managers.has(person.email)) managers.set(person.email, { ...person, count: 0, fte: 0, phases: {}, regions: {}, statuses: {} })
      const manager = managers.get(person.email)
      manager.count++
      manager.fte += projectFte(project)
      for (const [bucket, value] of [[manager.phases, phaseLabel(project)], [manager.regions, project.region || 'Unknown'], [manager.statuses, ragLabel(project)]]) {
        bucket[value] = (bucket[value] || 0) + 1
      }
    }
  }
  return [...managers.values()].sort((a, b) => a.name.localeCompare(b.name))
})

function formatBreakdown(bucket) {
  return Object.entries(bucket).map(([name, count]) => `${name} (${count})`).join(', ')
}

const metrics = computed(() => {
  const items = scopedProjects.value
  const totalFte = items.reduce((sum, project) => sum + projectFte(project), 0)
  const onTrack = items.filter(project => ragLabel(project) === 'On Track').length
  const now = new Date()
  const deadline = new Date(now)
  deadline.setDate(deadline.getDate() + 90)
  const upcomingGoLives = items.filter(project => {
    const raw = project.targetEndDate
    if (!raw) return false
    const date = new Date(`${raw}T00:00:00`)
    return !Number.isNaN(date.getTime()) && date >= new Date(now.toDateString()) && date <= deadline
  }).length
  return {
    projectCount: items.length,
    activeCount: items.filter(project => project.status !== 'completed').length,
    totalFte,
    averageFte: items.length ? totalFte / items.length : 0,
    onTrack,
    onTrackPercent: items.length ? Math.round(onTrack / items.length * 100) : 0,
    atRisk: items.filter(project => ragLabel(project) === 'At Risk').length,
    upcomingGoLives
  }
})

function projectFte(project) {
  const value = Number.parseFloat(project.fteNumber)
  return Number.isFinite(value) ? value : 0
}

function ragLabel(project) {
  const status = String(project.status || '').toLowerCase()
  if (status === 'at_risk' || status.includes('risk')) return 'At Risk'
  if (status === 'off_track' || status.includes('off track') || status === 'delayed') return 'Off Track'
  return 'On Track'
}

function ragClass(project) {
  return ragLabel(project).toLowerCase().replaceAll(' ', '-')
}

function phaseLabel(project) {
  const status = String(project.status || '').toLowerCase()
  if (status === 'completed') return 'Close & Realize Value'
  if (status === 'planning') return 'Plan'
  if (status === 'in_progress' || status === 'at_risk') return 'Execute'
  return 'Initiate'
}

function projectProgress(project) {
  return Math.max(0, Math.min(100, overallProgress(project.status)))
}

function displayProducts(project) {
  return project.products?.length ? project.products.join(', ') : '—'
}

function displayAreas(project) {
  return project.areasPreview || (project.areasCount ? `${project.areasCount} areas` : '—')
}

function formatNumber(value) {
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 }).format(Number(value) || 0)
}

function resetFilters() {
  search.value = ''
  statusFilter.value = ''
  phaseFilter.value = ''
  regionFilter.value = ''
}

function openProject(id) {
  router.push({ path: '/toll-gates', query: { project: String(id), from: 'project-dashboard' } })
}

function exportCsv() {
  const columns = ['Request ID', 'Project Name', 'Migration Manager', 'Region', 'Areas', 'Migration Type', 'RAG', 'Phase', 'Migration Ambition', 'Progress', 'Product']
  const rows = filteredProjects.value.map(project => [
    project.migrationRequestId, project.projectName, project.migrationManagers.map(manager => manager.name).join(', '), project.region, displayAreas(project),
    project.migrationType, ragLabel(project), phaseLabel(project), projectFte(project),
    `${projectProgress(project)}%`, displayProducts(project)
  ])
  const quote = value => `"${String(value ?? '').replaceAll('"', '""')}"`
  const csv = [columns, ...rows].map(row => row.map(quote).join(',')).join('\r\n')
  const link = document.createElement('a')
  const objectUrl = URL.createObjectURL(new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' }))
  link.href = objectUrl
  link.download = 'migration-manager-portfolio.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0)
}

function startEditing(project) {
  editingId.value = project.id
  selectedManagers.value = project.migrationManagers.map(manager => manager.email)
  editError.value = ''
}

async function saveManagers(project) {
  saving.value = true
  editError.value = ''
  try {
    await axios.post(`/api/migration-dashboard/projects/${project.id}/stakeholder-registration/portfolio-managers/`, {
      managerEmails: selectedManagers.value,
      revision: project.stakeholderRevision
    })
    editingId.value = null
    await loadProjects()
  } catch (error) {
    editError.value = error.response?.data?.error || 'Unable to update Migration Managers.'
  } finally {
    saving.value = false
  }
}

async function loadProjects(initial = false) {
  loading.value = true
  loadError.value = ''
  try {
    const { data } = await axios.get('/api/migration-dashboard/projects/', { params: { portfolio: 1 } })
    projects.value = data.rows || []
    managerOptions.value = data.managerOptions || []
    if (initial) scope.value = data.isWpmFocal ? 'mine' : 'all'
  } catch (error) {
    loadError.value = error.response?.data?.error || 'Unable to load project portfolio.'
  } finally {
    loading.value = false
  }
}

onMounted(() => loadProjects(true))
</script>

<style scoped>
.portfolio-page { background: #f3f7f9; }
.portfolio-page :deep(.page-header) { flex-direction: row; align-items: center; gap: 16px; }
.portfolio-page :deep(.header-main) { flex: 1; min-width: 0; }
.portfolio-content { width: 100%; max-width: none; margin: 0; color: #15232d; font: 13px var(--mds_brand_typography_text_font-family, 'Maersk Text'), Arial, sans-serif; }
.portfolio-content :is(button, input, select, table) { font-family: inherit; }
.portfolio-button { height: 34px; padding: 0 14px; border: 1px solid #bfd0d8; border-radius: 6px; background: #fff; color: #20333f; font-weight: 700; cursor: pointer; }
.portfolio-export { display: inline-flex; align-items: center; justify-content: center; gap: 6px; flex-shrink: 0; margin-bottom: 28px; }
.portfolio-button:disabled { opacity: .5; cursor: not-allowed; }
.portfolio-tabs { display: flex; gap: 8px; margin-bottom: 14px; }
.portfolio-tabs button { padding: 9px 16px; border: 1px solid #bfd0d8; border-radius: 6px; background: white; cursor: pointer; }
.portfolio-tabs button[aria-pressed="true"] { background: #003f61; color: white; }
.manager-card { margin-bottom: 14px; border: 1px solid #dfe8ef; border-radius: 6px; background: white; }
.manager-card p { margin: 0; padding: 0 16px 10px; color: #50646f; }
.manager-card tbody tr { cursor: default; }
.manager-editor { min-width: 240px; padding: 10px 0; white-space: normal; }
.manager-editor label { display: block; margin: 6px 0; }
.manager-editor p { margin: 4px 0; }
.manager-editor .portfolio-button { margin: 4px 6px 0 0; }
.edit-managers { padding: 3px 0; border: 0; background: none; color: #006a91; cursor: pointer; }
.metrics { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin: 0 0 14px; }
.metric { min-width: 0; min-height: 132px; padding: 18px 20px; border: 1px solid #dfe8ef; border-radius: 6px; background: #fff; box-shadow: 0 1px 3px rgba(16, 49, 79, .04); }
.metric-label { display: flex; align-items: center; gap: 14px; color: #30455d; font-size: 12px; font-weight: 600; }
.metric-label mc-icon { flex-shrink: 0; }
.metric--green .metric-value { color: #008d62; }
.metric-value { margin-top: 14px; color: #152b42; font-size: 28px; font-weight: 700; line-height: 1; }
.metric-value span { margin-left: 6px; font-size: 20px; font-weight: 600; }
.metric-foot { margin-top: 9px; color: #71859a; font-size: 11px; }
.toolbar { display: flex; align-items: center; gap: 9px; margin-top: 4px; padding: 11px; border: 1px solid #e0e8ed; border-radius: 10px 10px 0 0; background: #fff; }
.search-field { flex: 1; min-width: 220px; }
.toolbar input, .toolbar select { height: 34px; padding: 0 10px; border: 1px solid #cfd9de; border-radius: 6px; background: #fff; color: #263842; }
.toolbar input { width: 100%; }
.toolbar select { max-width: 190px; }
.table-card { overflow: hidden; border: 1px solid #e0e8ed; border-top: 0; border-radius: 0 0 12px 12px; background: #fff; box-shadow: 0 3px 7px rgba(16, 49, 79, .05), 0 12px 26px rgba(16, 49, 79, .09); }
.table-head, .table-footer { display: flex; justify-content: space-between; align-items: center; padding: 14px 16px 9px; }
.table-head h2 { margin: 0; font-size: 14px; }
.record-count { padding: 4px 9px; border-radius: 20px; background: #eef2f4; color: #50646f; font-size: 10px; font-weight: 700; }
.table-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th { padding: 11px 13px; border-block: 1px solid #dfe5e8; background: #f0f3f5; color: #334650; font-size: 10px; letter-spacing: .35px; text-align: left; text-transform: uppercase; white-space: nowrap; }
td { padding: 12px 13px; border-bottom: 1px solid #e7ecef; white-space: nowrap; }
tbody tr { cursor: pointer; }
tbody tr:hover, tbody tr:focus-visible { background: #f4fbfd; outline: none; }
.project-name { color: #003f61; }
.rag-pill { display: inline-flex; align-items: center; gap: 6px; padding: 5px 9px; border-radius: 16px; font-size: 10px; font-weight: 800; }
.rag-pill::before { width: 7px; height: 7px; border-radius: 50%; background: currentColor; content: ''; }
.on-track { background: #e6f5eb; color: #287b43; }
.at-risk { background: #fff1da; color: #a45f00; }
.off-track { background: #fde8e9; color: #b52f35; }
.progress-track { width: 94px; height: 6px; margin-bottom: 4px; overflow: hidden; border-radius: 10px; background: #e8edf0; }
.progress-track span { display: block; height: 100%; border-radius: 10px; background: #31a4ca; }
.progress-label { color: #667985; font-size: 11px; }
.table-footer { padding-top: 12px; color: #667985; font-size: 11px; }
.table-footer strong { color: #15232d; }
.empty-state { padding: 36px 20px; color: #667985; text-align: center; }
.portfolio-error { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 14px; border: 1px solid #f0b4ae; border-radius: 8px; color: #b42318; }
@media (max-width: 1000px) { .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 700px) { .toolbar { align-items: stretch; flex-wrap: wrap; } .search-field { flex-basis: 100%; } .toolbar select { flex: 1; max-width: none; min-width: 130px; } .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } .table-footer { align-items: flex-start; flex-direction: column; gap: 8px; } }
@media (max-width: 420px) { .metrics { grid-template-columns: 1fr; } }
</style>
