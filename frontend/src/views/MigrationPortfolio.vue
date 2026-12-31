<template>
  <PageShell
    class="portfolio-page"
    title="Portfolio Overview"
    :subtitle="pageSubtitle"
    back-link-to-topbar
    full-width
  >
    <template #header-extra>
      <button class="portfolio-button portfolio-export" type="button" :disabled="!exportProjects.length" @click="exportCsv">
        <mc-icon icon="mi-arrow-to-bottom" size="20" aria-hidden="true" />
        Export
      </button>
    </template>

    <div class="portfolio-content">
      <div v-if="loadError" class="portfolio-error" role="alert">
        <span>{{ loadError }}</span>
        <button class="portfolio-button" type="button" @click="loadProjects(scope)">Retry</button>
      </div>

      <nav class="portfolio-tabs" aria-label="Portfolio sections">
        <button type="button" :aria-pressed="activeTab === 'projects'" @click="activeTab = 'projects'">Projects</button>
        <button type="button" :aria-pressed="activeTab === 'workload'" @click="activeTab = 'workload'">Manager Workload</button>
      </nav>

      <nav class="portfolio-scope" aria-label="Project scope">
        <button type="button" :aria-pressed="scope === 'mine'" :disabled="loading" @click="loadProjects('mine')">My Projects</button>
        <button type="button" :aria-pressed="scope === 'all'" :disabled="loading" @click="loadProjects('all')">All Projects</button>
      </nav>

      <template v-if="activeTab === 'projects'">
        <section class="metrics" aria-label="Portfolio metrics">
          <article class="metric">
            <div class="metric-label"><mc-icon icon="mi-folder" size="20" aria-hidden="true" />Projects</div>
            <strong class="metric-value">{{ metrics.projectCount }}</strong>
            <span class="metric-foot">{{ metrics.activeCount }} currently active</span>
          </article>
          <article class="metric">
            <div class="metric-label"><mc-icon icon="mi-users" size="20" aria-hidden="true" />Migration scope</div>
            <strong class="metric-value">{{ formatNumber(metrics.totalFte) }} <span>FTE</span></strong>
            <span class="metric-foot">Across projects in this scope</span>
          </article>
          <article class="metric metric--amber">
            <div class="metric-label"><mc-icon icon="mi-exclamation-triangle" size="20" aria-hidden="true" />At risk</div>
            <strong class="metric-value">{{ metrics.atRisk + metrics.offTrack }}</strong>
            <span class="metric-foot">{{ metrics.atRisk }} at risk · {{ metrics.offTrack }} off track</span>
          </article>
          <article class="metric">
            <div class="metric-label"><mc-icon icon="mi-calendar" size="20" aria-hidden="true" />Next 90 days</div>
            <strong class="metric-value">{{ metrics.upcomingGoLives }}</strong>
            <span class="metric-foot">Target end dates approaching</span>
          </article>
        </section>

        <section class="portfolio-insights" aria-label="Portfolio insights">
          <article class="insight-card">
            <header class="insight-card__header">
              <h2>Portfolio health</h2>
              <span>{{ metrics.projectCount }} projects</span>
            </header>
            <div
              v-if="metrics.projectCount"
              class="health-stack"
              role="img"
              :aria-label="`Portfolio health: ${metrics.onTrack} on track, ${metrics.atRisk} at risk, ${metrics.offTrack} off track`"
            >
              <div
                v-for="segment in healthSegments"
                :key="segment.key"
                class="health-segment"
                :class="`health-segment--${segment.key}`"
                :style="{ width: `${segment.percent}%` }"
                :title="`${segment.label}: ${segment.count} projects`"
              >
                <span v-if="segment.count && segment.percent >= 12">{{ segment.roundedPercent }}%</span>
              </div>
            </div>
            <div v-else class="insight-empty">Portfolio health will appear when projects are available.</div>
            <div class="health-legend">
              <div v-for="segment in healthSegments" :key="segment.key" class="health-legend__item">
                <span class="health-dot" :class="`health-dot--${segment.key}`" />
                <span>{{ segment.label }}</span>
                <strong>{{ segment.count }}</strong>
              </div>
            </div>
            <p class="health-definition" role="note">
              RAG matches the Project Health Status Health column for the project's current phase:
              <strong>Off Track</strong> after its Gantt Planned End, <strong>At Risk</strong> close to it,
              <strong>Not Planned</strong> without a Gantt plan, otherwise <strong>On Track</strong>.
              Progress is the share of the 24 Toll Gates artefacts that are Secured.
            </p>
          </article>

          <article class="insight-card">
            <header class="insight-card__header">
              <div>
                <h2>Manager allocation</h2>
                <p>Scope FTE is project scope; shared projects count for each manager</p>
              </div>
              <span>Top {{ managerAllocation.length }}</span>
            </header>
            <div v-if="!managerAllocation.length" class="insight-empty">No assigned Migration Managers in this scope.</div>
            <div v-else class="allocation-list">
              <div v-for="manager in managerAllocation" :key="manager.email" class="allocation-row">
                <div class="allocation-row__meta">
                  <strong>{{ manager.name }}</strong>
                  <span>{{ manager.projectCount }} projects · {{ formatNumber(manager.scopeFte) }} FTE</span>
                </div>
                <div class="allocation-track" aria-hidden="true">
                  <span :style="{ width: `${manager.scopeShare}%` }" />
                </div>
              </div>
            </div>
          </article>
        </section>

        <section class="project-section table-card" aria-label="Portfolio projects">
          <header class="project-section__header">
            <div class="project-section__title">
              <h2>Projects</h2>
              <span class="record-count">{{ filteredProjects.length }} projects</span>
            </div>
            <div class="project-filters" aria-label="Project filters">
              <div class="search-field">
                <input v-model="search" type="search" placeholder="Search projects…" aria-label="Search project name or ID" />
              </div>
              <select v-model="regionFilter" aria-label="Filter by region">
                <option value="">All regions</option>
                <option v-for="region in regions" :key="region" :value="region">{{ region }}</option>
              </select>
              <select v-model="phaseFilter" aria-label="Filter by phase">
                <option value="">All phases</option>
                <option v-for="phase in phases" :key="phase" :value="phase">{{ phase }}</option>
              </select>
              <select v-model="statusFilter" aria-label="Filter by RAG status">
                <option value="">All RAG statuses</option>
                <option value="On Track">On Track</option>
                <option value="At Risk">At Risk</option>
                <option value="Off Track">Off Track</option>
                <option value="Not Planned">Not Planned</option>
              </select>
              <button class="portfolio-button" type="button" @click="resetFilters">Reset</button>
            </div>
          </header>
          <div v-if="loading" class="empty-state">Loading projects…</div>
          <div v-else-if="!filteredProjects.length" class="empty-state">
            No projects match the selected filters.
          </div>
          <div v-else class="table-scroll">
            <table class="portfolio-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Migration Manager</th>
                  <th>Region</th>
                  <th>Phase</th>
                  <th>RAG</th>
                  <th>Scope FTE</th>
                  <th>Progress</th>
                  <th>Target end</th>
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
                  <td class="project-cell">
                    <strong class="project-name">{{ project.projectName || '—' }}</strong>
                    <small>{{ displayProducts(project) }} · {{ project.migrationType || '—' }} · {{ project.migrationRequestId || '—' }}</small>
                  </td>
                  <td class="manager-cell" @click.stop @keydown.enter.stop>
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
                  <td>{{ project.region || '—' }}<small class="cell-secondary">{{ displayAreas(project) }}</small></td>
                  <td>{{ phaseLabel(project) }}</td>
                  <td><span class="rag-pill" :class="ragClass(project)">{{ ragLabel(project) }}</span></td>
                  <td><strong>{{ formatNumber(projectFte(project)) }}</strong></td>
                  <td>
                    <div class="progress-cell">
                      <div class="progress-track" aria-hidden="true"><span :style="{ width: `${projectProgress(project)}%` }" /></div>
                      <span class="progress-label">{{ projectProgress(project) }}%</span>
                    </div>
                  </td>
                  <td>{{ formatDate(project.targetEndDate) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <footer class="table-footer">
            <span><strong>Open a project:</strong> click any row to view details and track progress.</span>
            <span>Showing {{ filteredProjects.length }} of {{ scopedProjects.length }} projects</span>
          </footer>
        </section>
      </template>

      <section v-else class="workload-view" aria-label="Migration Manager workload">
        <section class="workload-metrics" aria-label="Manager workload summary">
          <article class="workload-metric"><span>Managers with assignments</span><strong>{{ workloadMetrics.managerCount }}</strong></article>
          <article class="workload-metric"><span>Manager-project assignments</span><strong>{{ workloadMetrics.assignmentCount }}</strong><small>Shared projects count for each manager</small></article>
          <article class="workload-metric"><span>Assigned migration scope</span><strong>{{ formatNumber(workloadMetrics.scopeFte) }} <small>FTE</small></strong><small>Project migration scope</small></article>
          <article
            class="workload-metric workload-metric--risk"
            :class="{ 'workload-metric--risk-active': workloadMetrics.riskAssignments > 0 }"
          >
            <span>At-risk assignments</span><strong>{{ workloadMetrics.riskAssignments }}</strong><small>At Risk or Off Track</small>
          </article>
        </section>

        <div class="scope-note" role="note">
          <mc-icon icon="mi-info-circle" size="18" aria-hidden="true" />
          <span>Migration scope FTE is project scope, not manager effort or capacity. Shared projects count for each assigned manager.</span>
        </div>

        <section class="toolbar workload-toolbar" aria-label="Manager workload filters">
          <div class="search-field">
            <input v-model="managerSearch" type="search" placeholder="Search managers…" aria-label="Search Migration Managers" />
          </div>
          <div class="search-field">
            <input v-model="workloadSearch" type="search" placeholder="Search projects…" aria-label="Search projects or request IDs" />
          </div>
          <select v-model="workloadRegionFilter" aria-label="Filter manager workload by region">
            <option value="">All regions</option>
            <option v-for="region in workloadRegions" :key="region" :value="region">{{ region }}</option>
          </select>
          <select v-model="workloadProductFilter" aria-label="Filter manager workload by product">
            <option value="">All products</option>
            <option v-for="product in workloadProducts" :key="product" :value="product">{{ product }}</option>
          </select>
          <select v-model="workloadPhaseFilter" aria-label="Filter manager workload by phase">
            <option value="">All phases</option>
            <option v-for="phase in phases" :key="phase" :value="phase">{{ phase }}</option>
          </select>
          <select v-model="workloadStatusFilter" aria-label="Filter manager workload by RAG status">
            <option value="">All RAG statuses</option>
            <option value="On Track">On Track</option>
            <option value="At Risk">At Risk</option>
            <option value="Off Track">Off Track</option>
            <option value="Not Planned">Not Planned</option>
          </select>
          <button class="portfolio-button" type="button" @click="resetWorkloadFilters">Reset</button>
        </section>

        <div v-if="loading" class="empty-state">Loading manager workload…</div>
        <div v-else-if="!managerSummary.length" class="empty-state workload-empty">
          No Migration Managers or projects match the selected scope and filters.
        </div>
        <div v-else class="workload-layout">
          <section class="manager-list table-card" aria-label="Migration Managers">
            <header class="manager-list__header">
              <h2>Migration Managers</h2>
              <span class="record-count">{{ managerSummary.length }}</span>
            </header>
            <div class="manager-list__columns" aria-hidden="true">
              <span>Manager</span><span>Projects / scope</span><span>At risk</span>
            </div>
            <button
              v-for="manager in managerSummary"
              :key="manager.email"
              type="button"
              class="manager-select"
              :class="{ 'manager-select--active': selectedManager?.email === manager.email }"
              :aria-pressed="selectedManager?.email === manager.email"
              @click="selectedManagerEmail = manager.email"
            >
              <span class="manager-avatar">{{ managerInitials(manager.name) }}</span>
              <span class="manager-select__identity">
                <strong>{{ manager.name }}</strong>
                <small>{{ manager.email }}</small>
              </span>
              <span class="manager-select__projects"><strong>{{ manager.projectCount }}</strong><small>{{ formatNumber(manager.scopeFte) }} FTE</small></span>
              <span class="manager-select__risk" :class="{ 'manager-select__risk--active': manager.riskCount > 0 }">
                {{ manager.riskCount }}
              </span>
            </button>
          </section>

          <section v-if="selectedManager" class="manager-detail table-card" aria-label="Selected manager details">
            <header class="manager-detail__header">
              <span class="manager-avatar manager-avatar--large">{{ managerInitials(selectedManager.name) }}</span>
              <div class="manager-detail__identity">
                <h2>{{ selectedManager.name }}</h2>
                <p>{{ selectedManager.email }}</p>
              </div>
              <div class="manager-detail__count"><span>Assigned projects</span><strong>{{ selectedManager.projectCount }}</strong></div>
            </header>

            <div class="manager-detail__metrics">
              <div><span>Assigned projects</span><strong>{{ selectedManager.projectCount }}</strong></div>
              <div><span>Migration scope</span><strong>{{ formatNumber(selectedManager.scopeFte) }} <small>FTE</small></strong></div>
              <div><span>Average project progress</span><strong>{{ selectedManager.averageProgress }}%</strong></div>
              <div><span>At-risk projects</span><strong>{{ selectedManager.riskCount }}</strong></div>
            </div>

            <section class="focus-section" aria-label="Manager focus distribution">
              <h3>Manager focus distribution</h3>
              <div class="focus-breakdowns">
                <section class="focus-breakdown">
                  <h4>Phase focus</h4>
                  <div v-for="item in breakdownItems(selectedManager.phases)" :key="item.label" class="breakdown-row">
                    <span>{{ item.label }}</span><strong>{{ item.count }}</strong>
                    <div class="breakdown-track" aria-hidden="true"><span :style="{ width: `${breakdownWidth(selectedManager.phases, item.count)}%` }" /></div>
                  </div>
                </section>
                <section class="focus-breakdown">
                  <h4>Regions</h4>
                  <div v-for="item in breakdownItems(selectedManager.regions)" :key="item.label" class="breakdown-row">
                    <span>{{ item.label }}</span><strong>{{ item.count }}</strong>
                    <div class="breakdown-track" aria-hidden="true"><span :style="{ width: `${breakdownWidth(selectedManager.regions, item.count)}%` }" /></div>
                  </div>
                </section>
                <section class="focus-breakdown">
                  <h4>Products</h4>
                  <div v-for="item in breakdownItems(selectedManager.products)" :key="item.label" class="breakdown-row">
                    <span>{{ item.label }}</span><strong>{{ item.count }}</strong>
                    <div class="breakdown-track" aria-hidden="true"><span :style="{ width: `${breakdownWidth(selectedManager.products, item.count)}%` }" /></div>
                  </div>
                </section>
                <section class="focus-breakdown">
                  <h4>RAG status</h4>
                  <div v-for="item in breakdownItems(selectedManager.statuses)" :key="item.label" class="breakdown-row">
                    <span>{{ item.label }}</span><strong>{{ item.count }}</strong>
                    <div class="breakdown-track" :class="`breakdown-track--${ragLabelClass(item.label)}`" aria-hidden="true">
                      <span :style="{ width: `${breakdownWidth(selectedManager.statuses, item.count)}%` }" />
                    </div>
                  </div>
                </section>
                <section class="focus-breakdown focus-breakdown--upcoming">
                  <h4>Upcoming target ends</h4>
                  <strong class="upcoming-count">{{ selectedManager.upcomingCount }}</strong>
                  <span>within 90 days</span>
                </section>
              </div>
            </section>

            <div class="table-head manager-projects-head">
              <h3>Assigned project details</h3>
              <span class="record-count">{{ selectedManagerProjects.length }} projects</span>
            </div>
            <div v-if="!selectedManagerProjects.length" class="empty-state">No assigned projects match the current filters.</div>
            <div v-else class="table-scroll">
              <table class="portfolio-table manager-project-table">
                <thead><tr><th>Project</th><th>Product</th><th>Region</th><th>Phase</th><th>RAG</th><th>Scope FTE</th><th>Progress</th><th>Target end</th></tr></thead>
                <tbody>
                  <tr
                    v-for="project in selectedManagerProjects"
                    :key="project.id"
                    tabindex="0"
                    @click="openProject(project.id)"
                    @keydown.enter="openProject(project.id)"
                  >
                    <td class="project-cell">
                      <strong class="project-name">{{ project.projectName || '—' }}</strong>
                      <small>{{ project.migrationRequestId || '—' }}</small>
                    </td>
                    <td>{{ displayProducts(project) }}</td>
                    <td>{{ project.region || '—' }}<small class="cell-secondary">{{ displayAreas(project) }}</small></td>
                    <td>{{ phaseLabel(project) }}</td>
                    <td><span class="rag-pill" :class="ragClass(project)">{{ ragLabel(project) }}</span></td>
                    <td>{{ formatNumber(projectFte(project)) }}</td>
                    <td><div class="progress-cell"><div class="progress-track" aria-hidden="true"><span :style="{ width: `${projectProgress(project)}%` }" /></div><span class="progress-label">{{ projectProgress(project) }}%</span></div></td>
                    <td>{{ formatDate(project.targetEndDate) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </section>
    </div>
  </PageShell>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { withEditSessionOverride } from '../utils/editSessionOverride.js'
import '@maersk-global/mds-components-core/mc-icon'
import PageShell from '../components/PageShell.vue'

const router = useRouter()
const projects = ref([])
const loading = ref(false)
const loadError = ref('')
const search = ref('')
const statusFilter = ref('')
const phaseFilter = ref('')
const regionFilter = ref('')
const managerSearch = ref('')
const workloadSearch = ref('')
const workloadStatusFilter = ref('')
const workloadPhaseFilter = ref('')
const workloadRegionFilter = ref('')
const workloadProductFilter = ref('')
const scope = ref('mine')
const activeTab = ref('projects')
const managerOptions = ref([])
const selectedManagerEmail = ref('')
const editingId = ref(null)
const selectedManagers = ref([])
const editError = ref('')
const saving = ref(false)
const phases = ['Initiate', 'Plan', 'Execute', 'Monitor & Control', 'Close & Realise Value']
const RAG_LABELS = { on_track: 'On Track', at_risk: 'At Risk', off_track: 'Off Track', not_planned: 'Not Planned' }

const pageSubtitle = computed(() => activeTab.value === 'workload'
  ? 'Migration Manager focus & workload'
  : 'Track migration projects, monitor health and allocation, and keep your portfolio on plan.')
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

const workloadRegions = computed(() => [...new Set(scopedProjects.value.map(project => project.region).filter(Boolean))].sort())
const workloadProducts = computed(() => [...new Set(scopedProjects.value.flatMap(project => project.products || []).filter(Boolean))].sort())
const workloadProjects = computed(() => {
  const query = workloadSearch.value.trim().toLowerCase()
  return scopedProjects.value.filter(project => {
    if (workloadRegionFilter.value && project.region !== workloadRegionFilter.value) return false
    if (workloadProductFilter.value && !project.products?.includes(workloadProductFilter.value)) return false
    if (workloadPhaseFilter.value && phaseLabel(project) !== workloadPhaseFilter.value) return false
    if (workloadStatusFilter.value && ragLabel(project) !== workloadStatusFilter.value) return false
    if (!query) return true
    return `${project.projectName || ''} ${project.migrationRequestId || ''}`.toLowerCase().includes(query)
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
  const createManager = person => ({
    ...person,
    projectCount: 0,
    scopeFte: 0,
    progressTotal: 0,
    averageProgress: 0,
    riskCount: 0,
    upcomingCount: 0,
    phases: {},
    regions: {},
    products: {},
    statuses: {}
  })
  for (const person of managerOptions.value) {
    managers.set(person.email, createManager({ email: person.email, name: person.fullName || person.email }))
  }
  for (const project of workloadProjects.value) {
    for (const person of project.migrationManagers) {
      if (!managers.has(person.email)) managers.set(person.email, createManager(person))
      const manager = managers.get(person.email)
      manager.projectCount++
      manager.scopeFte += projectFte(project)
      const progress = projectProgress(project)
      manager.progressTotal += progress
      const rag = ragLabel(project)
      if (rag === 'At Risk' || rag === 'Off Track') manager.riskCount++
      addBreakdown(manager.phases, phaseLabel(project))
      addBreakdown(manager.regions, project.region || 'Unknown')
      addBreakdown(manager.statuses, rag)
      for (const product of project.products || []) addBreakdown(manager.products, product)

      const targetEnd = parseProjectDate(project.targetEndDate)
      if (targetEnd) {
        const now = new Date()
        const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
        const deadline = new Date(today)
        deadline.setDate(deadline.getDate() + 90)
        if (targetEnd >= today && targetEnd <= deadline) manager.upcomingCount++
      }
    }
  }
  const query = managerSearch.value.trim().toLowerCase()
  return [...managers.values()]
    .map(manager => ({ ...manager, averageProgress: manager.projectCount ? Math.round(manager.progressTotal / manager.projectCount) : 0 }))
    .filter(manager =>
      manager.projectCount > 0 &&
      (!query || manager.name.toLowerCase().includes(query) || manager.email.toLowerCase().includes(query))
    )
    .sort((a, b) => b.scopeFte - a.scopeFte || b.projectCount - a.projectCount || a.name.localeCompare(b.name))
})

const managerAllocation = computed(() => {
  const managers = new Map()
  for (const project of scopedProjects.value) {
    for (const person of project.migrationManagers) {
      const manager = managers.get(person.email) || {
        email: person.email,
        name: person.name,
        projectCount: 0,
        scopeFte: 0
      }
      manager.projectCount++
      manager.scopeFte += projectFte(project)
      managers.set(person.email, manager)
    }
  }
  const ranked = [...managers.values()]
    .sort((a, b) => b.scopeFte - a.scopeFte || b.projectCount - a.projectCount || a.name.localeCompare(b.name))
    .slice(0, 5)
  const maximumScope = Math.max(0, ...ranked.map(manager => manager.scopeFte))
  return ranked.map(manager => ({
    ...manager,
    scopeShare: maximumScope ? Math.max(3, manager.scopeFte / maximumScope * 100) : 0
  }))
})

const selectedManager = computed(() =>
  managerSummary.value.find(manager => manager.email === selectedManagerEmail.value) || managerSummary.value[0] || null
)
const selectedManagerProjects = computed(() => {
  if (!selectedManager.value) return []
  return workloadProjects.value.filter(project => project.migrationManagers.some(manager => manager.email === selectedManager.value.email))
})
const workloadMetrics = computed(() => ({
  managerCount: managerSummary.value.length,
  assignmentCount: managerSummary.value.reduce((sum, manager) => sum + manager.projectCount, 0),
  scopeFte: managerSummary.value.reduce((sum, manager) => sum + manager.scopeFte, 0),
  riskAssignments: managerSummary.value.reduce((sum, manager) => sum + manager.riskCount, 0)
}))
const exportProjects = computed(() => activeTab.value === 'workload' ? selectedManagerProjects.value : filteredProjects.value)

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
    onTrack,
    atRisk: items.filter(project => ragLabel(project) === 'At Risk').length,
    offTrack: items.filter(project => ragLabel(project) === 'Off Track').length,
    notPlanned: items.filter(project => ragLabel(project) === 'Not Planned').length,
    upcomingGoLives
  }
})

const healthSegments = computed(() => {
  const total = metrics.value.projectCount
  return [
    { key: 'on-track', label: 'On Track', count: metrics.value.onTrack },
    { key: 'at-risk', label: 'At Risk', count: metrics.value.atRisk },
    { key: 'off-track', label: 'Off Track', count: metrics.value.offTrack },
    { key: 'not-planned', label: 'Not Planned', count: metrics.value.notPlanned }
  ].map(segment => {
    const percent = total ? segment.count / total * 100 : 0
    return { ...segment, percent, roundedPercent: Math.round(percent) }
  })
})

function projectFte(project) {
  const value = Number.parseFloat(project.fteNumber)
  return Number.isFinite(value) ? value : 0
}

function ragLabel(project) {
  return RAG_LABELS[project.progress?.rag] || 'Not Planned'
}

function ragLabelClass(label) {
  return label.toLowerCase().replaceAll(' ', '-')
}

function ragClass(project) {
  return ragLabelClass(ragLabel(project))
}

function phaseLabel(project) {
  return project.progress?.phase || 'Initiate'
}

function projectProgress(project) {
  return Math.max(0, Math.min(100, Number(project.progress?.pct) || 0))
}

function displayProducts(project) {
  return project.products?.length ? project.products.join(', ') : '—'
}

function displayAreas(project) {
  return project.areasPreview || (project.areasCount ? `${project.areasCount} areas` : '—')
}

function addBreakdown(bucket, value) {
  const key = String(value || 'Unknown')
  bucket[key] = (bucket[key] || 0) + 1
}

function breakdownItems(bucket) {
  return Object.entries(bucket)
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label))
}

function breakdownWidth(bucket, count) {
  const maximum = Math.max(0, ...Object.values(bucket))
  return maximum ? count / maximum * 100 : 0
}

function managerInitials(name) {
  return String(name || '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map(part => part[0].toUpperCase())
    .join('')
}

function parseProjectDate(value) {
  if (!value) return null
  const date = new Date(`${value}T00:00:00`)
  return Number.isNaN(date.getTime()) ? null : date
}

function formatDate(value) {
  const date = parseProjectDate(value)
  return date ? new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).format(date) : '—'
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

function resetWorkloadFilters() {
  managerSearch.value = ''
  workloadSearch.value = ''
  workloadStatusFilter.value = ''
  workloadPhaseFilter.value = ''
  workloadRegionFilter.value = ''
  workloadProductFilter.value = ''
}

function openProject(id) {
  router.push({ path: '/toll-gates', query: { project: String(id), from: 'project-dashboard' } })
}

function exportCsv() {
  const columns = ['Request ID', 'Project Name', 'Migration Manager', 'Region', 'Areas', 'Migration Type', 'RAG', 'Phase', 'Migration Scope FTE', 'Progress', 'Target Start', 'Target End', 'Product']
  const rows = exportProjects.value.map(project => [
    project.migrationRequestId, project.projectName, project.migrationManagers.map(manager => manager.name).join(', '), project.region, displayAreas(project),
    project.migrationType, ragLabel(project), phaseLabel(project), projectFte(project),
    `${projectProgress(project)}%`, project.targetStartDate, project.targetEndDate, displayProducts(project)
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
    await withEditSessionOverride(extra => axios.post(`/api/migration-dashboard/projects/${project.id}/stakeholder-registration/portfolio-managers/`, {
      managerEmails: selectedManagers.value,
      revision: project.stakeholderRevision,
      ...extra,
    }))
    editingId.value = null
    await loadProjects()
  } catch (error) {
    editError.value = error.response?.data?.error || 'Unable to update Migration Managers.'
  } finally {
    saving.value = false
  }
}

async function loadProjects(requestedScope = scope.value) {
  loading.value = true
  loadError.value = ''
  try {
    const { data } = await axios.get('/api/migration-dashboard/projects/', {
      params: { portfolio: 1, portfolioScope: requestedScope },
    })
    projects.value = data.rows || []
    managerOptions.value = data.managerOptions || []
    scope.value = requestedScope
  } catch (error) {
    loadError.value = error.response?.data?.error || 'Unable to load project portfolio.'
  } finally {
    loading.value = false
  }
}

onMounted(() => loadProjects('mine'))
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
.portfolio-tabs, .portfolio-scope { display: flex; gap: 8px; }
.portfolio-tabs { margin-bottom: 10px; border-bottom: 1px solid #d9e3e8; }
.portfolio-tabs button, .portfolio-scope button { padding: 9px 16px; border: 1px solid #bfd0d8; border-radius: 6px; background: white; cursor: pointer; }
.portfolio-tabs button { border-bottom-left-radius: 0; border-bottom-right-radius: 0; }
.portfolio-tabs button[aria-pressed="true"] { border-color: #003f61; background: #003f61; color: white; }
.portfolio-scope { margin-bottom: 14px; }
.portfolio-scope button[aria-pressed="true"] { border-color: #0077a8; background: #e8f5fa; color: #003f61; font-weight: 700; }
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
.workload-view { display: grid; gap: 14px; }
.workload-heading { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; padding: 18px 20px; border: 1px solid #dfe8ef; border-radius: 8px; background: #fff; }
.workload-heading h2 { margin: 0 0 6px; color: #152b42; font-size: 19px; }
.workload-heading p, .scope-note { margin: 0; color: #667985; line-height: 1.5; }
.scope-note { max-width: 420px; padding: 9px 12px; border-left: 3px solid #56a9c8; background: #f0f8fb; font-size: 11px; }
.workload-metrics { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; }
.workload-metric { display: grid; align-content: start; gap: 8px; min-height: 112px; padding: 15px 17px; border: 1px solid #dfe8ef; border-radius: 7px; background: #fff; }
.workload-metric > span { color: #50646f; font-size: 11px; font-weight: 700; }
.workload-metric > strong { color: #152b42; font-size: 25px; line-height: 1.1; }
.workload-metric > strong small { font-size: 14px; }
.workload-metric > small { color: #71859a; font-size: 10px; }
.workload-metric--risk > strong { color: #a45f00; }
.workload-toolbar { border-radius: 8px; }
.workload-toolbar select { max-width: 170px; }
.workload-layout { display: grid; grid-template-columns: minmax(230px, .75fr) minmax(0, 3fr); gap: 14px; align-items: start; }
.manager-list { overflow: hidden; }
.manager-list .table-head { padding: 14px 16px; }
.manager-select { display: grid; width: 100%; gap: 5px; padding: 13px 15px; border: 0; border-top: 1px solid #e7ecef; background: #fff; color: #263842; text-align: left; cursor: pointer; }
.manager-select:hover, .manager-select--active { background: #f0f8fb; }
.manager-select--active { box-shadow: inset 3px 0 #0077a8; }
.manager-select__name { color: #003f61; font-weight: 700; }
.manager-select__stats { font-size: 11px; }
.manager-select__risk { color: #71859a; font-size: 10px; }
.manager-detail { min-width: 0; }
.manager-detail__header { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 16px 18px; border-bottom: 1px solid #e7ecef; }
.manager-detail__header .eyebrow { margin: 0 0 4px; color: #0077a8; font-size: 10px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
.manager-detail__header h2 { margin: 0; color: #152b42; font-size: 18px; }
.manager-detail__header p:last-child { margin: 4px 0 0; color: #71859a; font-size: 11px; }
.manager-detail__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1px; border-bottom: 1px solid #e7ecef; background: #e7ecef; }
.manager-detail__metrics > div { display: grid; gap: 6px; padding: 13px 15px; background: #fff; }
.manager-detail__metrics span { color: #71859a; font-size: 10px; }
.manager-detail__metrics strong { color: #20333f; font-size: 14px; }
.focus-breakdowns { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; padding: 14px; border-bottom: 1px solid #e7ecef; }
.focus-breakdown { display: grid; align-content: start; gap: 7px; min-width: 0; }
.focus-breakdown h3 { margin: 0 0 2px; color: #50646f; font-size: 10px; text-transform: uppercase; }
.focus-breakdown span { display: flex; justify-content: space-between; gap: 8px; color: #30455d; font-size: 11px; }
.focus-breakdown span strong { color: #152b42; }
.manager-projects-head { padding-top: 14px; }
.manager-projects-head h3 { margin: 0; font-size: 13px; }
.manager-detail tbody tr { cursor: pointer; }
.manager-detail tbody tr:hover, .manager-detail tbody tr:focus-visible { background: #f4fbfd; outline: none; }
.workload-empty { border: 1px solid #dfe8ef; border-radius: 8px; background: #fff; }
@media (max-width: 1000px) { .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 1100px) {
  .workload-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .focus-breakdowns { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .workload-heading { flex-direction: column; }
  .scope-note { max-width: none; }
  .workload-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .workload-layout { grid-template-columns: 1fr; }
  .manager-detail__metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .focus-breakdowns { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .workload-toolbar { flex-wrap: wrap; }
  .workload-toolbar .search-field { flex-basis: 100%; }
}
@media (max-width: 700px) { .toolbar { align-items: stretch; flex-wrap: wrap; } .search-field { flex-basis: 100%; } .toolbar select { flex: 1; max-width: none; min-width: 130px; } .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } .table-footer { align-items: flex-start; flex-direction: column; gap: 8px; } }
@media (max-width: 420px) { .metrics { grid-template-columns: 1fr; } }

.portfolio-page :deep(.page-header) { align-items: center; }
.portfolio-page :deep(.header-main) { margin: 0; }
.portfolio-page :deep(.page-title) { margin: 0 0 6px; color: #0c2340; font-size: clamp(28px, 3vw, 36px); }
.portfolio-page :deep(.page-subtitle) { color: #526a82; font-size: 14px; }
.portfolio-content { display: grid; gap: 14px; color: #102a43; }
.portfolio-export { margin: 0; border-color: #b7cde0; color: #0057b8; }
.portfolio-button { transition: background-color .15s ease, border-color .15s ease, color .15s ease; }
.portfolio-button:hover:not(:disabled) { border-color: #0077b8; background: #f0f7fc; color: #004b91; }
.portfolio-tabs { gap: 24px; margin: 0; border-color: #dbe5ed; }
.portfolio-tabs button { padding: 10px 2px; border: 0; border-bottom: 3px solid transparent; border-radius: 0; background: transparent; color: #526a82; font-weight: 600; }
.portfolio-tabs button:hover { color: #0057b8; }
.portfolio-tabs button[aria-pressed="true"] { border-color: #0063c3; background: transparent; color: #0057b8; }
.portfolio-scope { width: fit-content; gap: 0; margin: -2px 0 0; padding: 3px; border-radius: 8px; background: #edf3f8; }
.portfolio-scope button { min-width: 118px; padding: 8px 14px; border: 0; border-radius: 6px; background: transparent; color: #526a82; }
.portfolio-scope button[aria-pressed="true"] { background: #0057b8; color: #fff; box-shadow: 0 1px 3px rgba(0, 50, 100, .18); }
.metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 0; }
.metric { display: grid; align-content: start; gap: 10px; min-height: 104px; padding: 16px 18px; border-color: #d8e3ec; border-radius: 8px; box-shadow: none; }
.metric-label { gap: 10px; color: #526a82; font-size: 12px; }
.metric-label mc-icon { color: #0063c3; }
.metric--amber .metric-label mc-icon { color: #bd7800; }
.metric-value { margin: 0; color: #0c2340; font-size: 29px; }
.metric-value span { margin-left: 4px; color: #324e68; font-size: 17px; }
.metric-foot { margin: 0; color: #71859a; font-size: 11px; }
.portfolio-insights { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.insight-card { min-width: 0; padding: 18px 20px; border: 1px solid #d8e3ec; border-radius: 8px; background: #fff; }
.insight-card__header { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; min-height: 36px; margin-bottom: 20px; }
.insight-card__header h2, .project-section__title h2 { margin: 0; color: #0c2340; font-size: 17px; font-weight: 700; }
.insight-card__header p { margin: 5px 0 0; color: #71859a; font-size: 11px; line-height: 1.4; }
.insight-card__header > span { flex-shrink: 0; color: #71859a; font-size: 11px; }
.health-stack { display: flex; width: 100%; height: 22px; overflow: hidden; border-radius: 6px; background: #eef3f6; }
.health-segment { display: flex; justify-content: center; align-items: center; min-width: 0; color: #fff; font-size: 12px; font-weight: 700; transition: width .2s ease; }
.health-segment--on-track { background: #13a889; }
.health-segment--at-risk { background: #f4b740; color: #27394b; }
.health-segment--off-track { background: #e84a5f; }
.health-segment--not-planned { background: #b7c2cc; color: #27394b; }
.health-legend { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 20px; }
.health-legend__item { display: grid; grid-template-columns: 10px minmax(0, 1fr) auto; align-items: center; gap: 7px; color: #526a82; font-size: 11px; }
.health-legend__item strong { color: #0c2340; font-size: 12px; }
.health-dot { width: 9px; height: 9px; border-radius: 50%; }
.health-dot--on-track { background: #13a889; }
.health-dot--at-risk { background: #f4b740; }
.health-dot--off-track { background: #e84a5f; }
.health-dot--not-planned { background: #b7c2cc; }
.insight-empty { padding: 18px 0; color: #71859a; font-size: 12px; }
.allocation-list { display: grid; gap: 13px; }
.allocation-row { display: grid; grid-template-columns: minmax(160px, .75fr) minmax(100px, 1.25fr); align-items: center; gap: 16px; }
.allocation-row__meta { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; min-width: 0; }
.allocation-row__meta strong { overflow: hidden; color: #193550; font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.allocation-row__meta span { flex-shrink: 0; color: #71859a; font-size: 10px; white-space: nowrap; }
.allocation-track, .breakdown-track { overflow: hidden; border-radius: 99px; background: #e8eef3; }
.allocation-track { height: 8px; }
.allocation-track span { display: block; height: 100%; border-radius: inherit; background: #1673c9; }
.project-section { overflow: hidden; border: 1px solid #d8e3ec; border-radius: 8px; background: #fff; box-shadow: none; }
.project-section__header { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; gap: 18px; padding: 14px 16px; border-bottom: 1px solid #dfe8ef; }
.project-section__title { display: flex; align-items: center; gap: 10px; }
.project-filters { display: flex; justify-content: flex-end; align-items: center; gap: 8px; min-width: 0; }
.project-filters .search-field { flex: 1 1 190px; min-width: 140px; }
.project-filters input, .project-filters select, .workload-toolbar input, .workload-toolbar select { height: 36px; padding: 0 10px; border: 1px solid #cfdae4; border-radius: 6px; background: #fff; color: #304b64; font-size: 11px; }
.project-filters input, .workload-toolbar input { width: 100%; }
.project-filters select { flex: 0 1 132px; min-width: 112px; }
.project-filters .portfolio-button { height: 36px; padding: 0 12px; font-size: 11px; }
.table-card { overflow: hidden; border: 1px solid #d8e3ec; border-radius: 8px; background: #fff; box-shadow: none; }
.project-section .table-card { border: 0; }
.table-scroll { overflow: auto; }
.portfolio-table { width: 100%; min-width: 940px; border-collapse: collapse; }
.portfolio-table th { padding: 11px 12px; border-top: 0; border-bottom: 1px solid #dfe8ef; background: #f6f9fb; color: #526a82; font-size: 10px; letter-spacing: .02em; text-transform: none; }
.portfolio-table td { padding: 11px 12px; border-bottom: 1px solid #e8eef3; color: #304b64; font-size: 11px; }
.portfolio-table tbody tr:last-child td { border-bottom: 0; }
.portfolio-table tbody tr:hover, .portfolio-table tbody tr:focus-visible { background: #f5faff; }
.project-cell { min-width: 200px; max-width: 300px; }
.project-cell .project-name { display: block; overflow: hidden; color: #12395b; font-size: 12px; text-overflow: ellipsis; }
.project-cell small, .cell-secondary { display: block; overflow: hidden; margin-top: 4px; color: #71859a; font-size: 10px; text-overflow: ellipsis; }
.manager-cell { min-width: 150px; white-space: normal !important; }
.manager-cell > div:first-child { color: #243f58; font-size: 11px; }
.edit-managers { color: #0063c3; font-size: 10px; font-weight: 700; }
.manager-editor { min-width: 230px; padding: 8px 0; color: #304b64; font-size: 11px; }
.progress-cell { display: flex; align-items: center; gap: 8px; }
.progress-track { width: 82px; height: 6px; margin: 0; background: #e4ebf1; }
.progress-track span { background: #13a889; }
.progress-label { color: #526a82; font-size: 10px; }
.rag-pill { padding: 4px 8px; font-size: 10px; }
.on-track { background: #e3f5ef; color: #087c68; }
.at-risk { background: #fff3d8; color: #956000; }
.off-track { background: #ffe8e9; color: #c53b48; }
.table-head, .table-footer { padding: 12px 16px; }
.table-footer { color: #71859a; font-size: 10px; }
.table-footer strong { color: #304b64; }
.empty-state { padding: 30px 18px; color: #71859a; font-size: 12px; text-align: center; }
.portfolio-error { border-radius: 7px; background: #fff; }
.workload-view { display: grid; gap: 12px; }
.workload-metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.workload-metric { min-height: 84px; padding: 15px 17px; border-color: #d8e3ec; border-radius: 8px; }
.workload-metric > span { color: #526a82; font-size: 11px; }
.workload-metric > strong { color: #0c2340; font-size: 26px; }
.workload-metric > strong small { font-size: 15px; }
.workload-metric > small { color: #71859a; font-size: 10px; }
.workload-metric--risk > strong { color: #c07800; }
.scope-note { display: flex; align-items: center; gap: 10px; max-width: none; padding: 10px 14px; border: 1px solid #b8dff2; border-left: 3px solid #1687c9; border-radius: 6px; background: #f0f9fd; color: #315d7a; font-size: 11px; }
.scope-note mc-icon { flex: 0 0 auto; color: #1687c9; }
.workload-toolbar { display: grid; grid-template-columns: minmax(160px, 1.15fr) minmax(160px, 1fr) repeat(4, minmax(115px, .8fr)) auto; gap: 8px; margin: 0; padding: 11px; border: 1px solid #d8e3ec; border-radius: 8px; }
.workload-toolbar .search-field { min-width: 0; }
.workload-toolbar select { width: 100%; max-width: none; }
.workload-toolbar .portfolio-button { height: 36px; }
.workload-layout { grid-template-columns: minmax(290px, .34fr) minmax(0, 1fr); gap: 12px; align-items: stretch; }
.manager-list, .manager-detail { border: 1px solid #d8e3ec; border-radius: 8px; box-shadow: none; }
.manager-list__header { display: flex; justify-content: space-between; align-items: center; padding: 15px 15px 11px; }
.manager-list__header h2 { margin: 0; color: #0c2340; font-size: 15px; }
.manager-list__columns { display: grid; grid-template-columns: 40px minmax(0, 1fr) 76px 40px; gap: 8px; padding: 8px 12px; border-bottom: 1px solid #dfe8ef; background: #f6f9fb; color: #71859a; font-size: 9px; }
.manager-list__columns span:first-child { grid-column: 1 / 3; }
.manager-list__columns span:nth-child(2) { grid-column: 3; }
.manager-list__columns span:nth-child(3) { grid-column: 4; text-align: center; }
.manager-select { display: grid; grid-template-columns: 40px minmax(0, 1fr) 76px 40px; align-items: center; gap: 8px; padding: 12px; border-top: 0; border-bottom: 1px solid #e8eef3; color: #304b64; text-align: left; }
.manager-select:last-child { border-bottom: 0; }
.manager-select:hover, .manager-select--active { background: #eef7ff; }
.manager-select--active { box-shadow: inset 3px 0 #0877c9; }
.manager-avatar { display: inline-flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 50%; background: #e5f0f8; color: #1467a5; font-size: 11px; font-weight: 800; }
.manager-avatar--large { width: 46px; height: 46px; font-size: 14px; }
.manager-select__identity { display: grid; gap: 4px; min-width: 0; }
.manager-select__identity strong { overflow: hidden; color: #173b5b; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.manager-select__identity small { overflow: hidden; color: #71859a; font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }
.manager-select__projects { display: grid; gap: 3px; color: #304b64; text-align: center; }
.manager-select__projects strong { font-size: 11px; }
.manager-select__projects small { color: #71859a; font-size: 9px; }
.manager-select__risk { display: inline-flex; justify-content: center; align-items: center; width: 23px; height: 23px; margin: auto; border-radius: 50%; background: #fff3d8; color: #956000; font-size: 10px; font-weight: 700; }
.manager-detail { min-width: 0; }
.manager-detail__header { display: flex; align-items: center; gap: 12px; padding: 14px 16px; border-bottom: 1px solid #e5edf3; }
.manager-detail__identity { min-width: 0; }
.manager-detail__identity h2 { margin: 0; color: #0c2340; font-size: 17px; }
.manager-detail__identity p { margin: 4px 0 0; color: #71859a; font-size: 10px; }
.manager-detail__count { display: grid; gap: 3px; margin-left: auto; text-align: right; }
.manager-detail__count span { color: #71859a; font-size: 10px; }
.manager-detail__count strong { color: #0c2340; font-size: 20px; }
.manager-detail__metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; padding: 10px 12px; border-bottom: 1px solid #e5edf3; background: #fff; }
.manager-detail__metrics > div { gap: 6px; padding: 10px 11px; border: 1px solid #e1eaf1; border-radius: 6px; }
.manager-detail__metrics span { color: #71859a; font-size: 9px; }
.manager-detail__metrics strong { color: #0c2340; font-size: 16px; }
.manager-detail__metrics strong small { font-size: 11px; }
.focus-section { padding: 10px 12px 12px; border-bottom: 1px solid #e5edf3; }
.focus-section > h3 { margin: 0 0 9px; color: #173b5b; font-size: 12px; }
.focus-breakdowns { grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; padding: 0; border: 0; }
.focus-breakdown { gap: 9px; min-width: 0; padding: 10px; border: 1px solid #e1eaf1; border-radius: 6px; background: #fff; }
.focus-breakdown h4 { margin: 0; color: #173b5b; font-size: 10px; }
.breakdown-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 6px; color: #526a82; font-size: 9px; }
.breakdown-row > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.breakdown-row > strong { color: #173b5b; font-size: 9px; }
.breakdown-track { grid-column: 1 / -1; height: 5px; }
.breakdown-track span { display: block; height: 100%; border-radius: inherit; background: #1673c9; }
.breakdown-track--at-risk span { background: #f0b43c; }
.breakdown-track--off-track span { background: #e84a5f; }
.focus-breakdown--upcoming { align-content: start; }
.upcoming-count { color: #0c2340; font-size: 22px; line-height: 1; }
.focus-breakdown--upcoming > span { color: #71859a; font-size: 9px; }
.manager-projects-head { padding: 12px 14px 9px; }
.manager-projects-head h3 { margin: 0; color: #173b5b; font-size: 12px; }
.manager-project-table { min-width: 850px; }
.manager-project-table td { padding-block: 9px; }
.workload-empty { border: 1px solid #d8e3ec; border-radius: 8px; background: #fff; }
@media (max-width: 1200px) {
  .project-section__header { grid-template-columns: 1fr; }
  .project-filters { justify-content: flex-start; }
  .workload-toolbar { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .workload-toolbar .search-field { grid-column: span 2; }
  .workload-toolbar .portfolio-button { grid-column: 4; }
  .focus-breakdowns { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 900px) {
  .portfolio-insights { grid-template-columns: 1fr; }
  .workload-layout { grid-template-columns: 1fr; }
  .manager-list { max-height: 370px; overflow-y: auto; }
  .workload-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 700px) {
  .portfolio-page :deep(.page-header) { align-items: flex-start; flex-wrap: wrap; }
  .portfolio-page :deep(.header-main) { flex-basis: 100%; }
  .portfolio-export { align-self: flex-start; }
  .portfolio-scope { width: 100%; }
  .portfolio-scope button { flex: 1; }
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .project-filters { flex-wrap: wrap; }
  .project-filters .search-field { flex-basis: 100%; }
  .project-filters select { flex: 1 1 30%; }
  .workload-toolbar { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .workload-toolbar .search-field { grid-column: span 2; }
  .workload-toolbar .portfolio-button { grid-column: 2; }
  .manager-detail__metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .focus-breakdowns { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 420px) {
  .metrics, .workload-metrics, .manager-detail__metrics, .focus-breakdowns { grid-template-columns: 1fr; }
  .health-legend { grid-template-columns: 1fr; }
  .allocation-row { grid-template-columns: 1fr; gap: 6px; }
}

.portfolio-page {
  --portfolio-brand: #00243d;
  --portfolio-brand-hover: #003d6d;
  --portfolio-blue-700: #005487;
  --portfolio-blue-600: #0073ab;
  --portfolio-blue-400: #0ca0ce;
  --portfolio-blue-300: #42b0d5;
  --portfolio-info-light: #b5e0f5;
  --portfolio-text: #141414;
  --portfolio-muted: #666;
  --portfolio-grey-600: #878787;
  --portfolio-border: #cfcfcf;
  --portfolio-divider: #ededed;
  --portfolio-success: #40ab35;
  --portfolio-warning: #ffd029;
  --portfolio-danger: #b80012;
  background: #f7fafc;
}
.portfolio-content { color: var(--portfolio-text); }
.portfolio-page :deep(.page-title), .insight-card__header h2, .project-section__title h2,
.manager-list__header h2, .manager-detail__identity h2, .focus-section > h3,
.manager-projects-head h3 { color: var(--portfolio-brand); }
.portfolio-page :deep(.page-subtitle), .metric-foot, .insight-card__header p,
.insight-card__header > span, .table-footer, .project-cell small, .cell-secondary,
.manager-select__identity small, .manager-detail__identity p, .manager-detail__count span,
.manager-detail__metrics span, .workload-metric > small { color: var(--portfolio-muted); }
.portfolio-button { border-color: var(--portfolio-brand); background: var(--portfolio-brand); color: #fff; }
.portfolio-button:hover:not(:disabled) { border-color: var(--portfolio-brand-hover); background: var(--portfolio-brand-hover); color: #fff; }
.portfolio-button:disabled { background: rgba(0, 36, 61, .5); color: #fff; }
.portfolio-export { border-color: var(--portfolio-brand); background: var(--portfolio-brand); color: #fff; }
.portfolio-export mc-icon { color: inherit; }
.project-filters .portfolio-button, .workload-toolbar .portfolio-button,
.manager-editor .portfolio-button:last-child { border-color: var(--portfolio-border); background: #fff; color: var(--portfolio-brand); }
.project-filters .portfolio-button:hover:not(:disabled), .workload-toolbar .portfolio-button:hover:not(:disabled),
.manager-editor .portfolio-button:last-child:hover:not(:disabled) { border-color: var(--portfolio-brand-hover); background: #fff; color: var(--portfolio-brand-hover); }
.portfolio-tabs button[aria-pressed="true"] { border-color: var(--portfolio-blue-400); color: var(--portfolio-brand); }
.portfolio-tabs button:hover, .edit-managers { color: var(--portfolio-blue-700); }
.portfolio-scope {
  width: fit-content;
  gap: 6px;
  margin: 4px 0 16px;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
}
.portfolio-scope button {
  min-width: 118px;
  padding: 8px 14px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--portfolio-muted);
  transition: background-color .15s ease, border-color .15s ease, color .15s ease;
}
.portfolio-scope button:hover:not([aria-pressed="true"]) {
  background: #f2f8fb;
  color: var(--portfolio-blue-700);
}
.portfolio-scope button[aria-pressed="true"] {
  border-color: rgba(12, 160, 206, .24);
  background: #eaf6fb;
  color: var(--portfolio-brand);
  box-shadow: inset 0 0 0 1px rgba(181, 224, 245, .3);
}
.portfolio-content :is(button, input, select):focus-visible { outline: none; box-shadow: 0 0 0 3px var(--portfolio-info-light); }
.project-filters input, .project-filters select, .workload-toolbar input, .workload-toolbar select {
  border-color: var(--portfolio-border);
  color: var(--portfolio-text);
}
.project-filters input:hover, .project-filters select:hover, .workload-toolbar input:hover, .workload-toolbar select:hover {
  border-color: var(--portfolio-grey-600);
}
.project-filters input:focus, .project-filters select:focus, .workload-toolbar input:focus, .workload-toolbar select:focus {
  border-color: var(--portfolio-blue-400);
  box-shadow: 0 0 0 3px var(--portfolio-info-light);
  outline: none;
}
.metric, .insight-card, .project-section, .table-card, .workload-metric {
  border-color: var(--portfolio-divider);
  background: #fff;
}
.metric {
  border-color: #e0e8ed;
  background: #fff;
  box-shadow: 0 2px 5px rgba(0, 36, 61, .04), 0 8px 20px rgba(0, 36, 61, .06);
}
.metric-label, .metric-value, .insight-card__header h2, .project-section__title h2,
.health-legend__item strong, .allocation-row__meta strong, .project-name,
.manager-list__header h2, .manager-select__identity strong, .manager-detail__identity h2,
.manager-detail__count strong, .manager-detail__metrics strong, .focus-section > h3,
.focus-breakdown h4, .breakdown-row > strong, .upcoming-count, .manager-projects-head h3 {
  color: var(--portfolio-brand);
}
.metric-label mc-icon { color: var(--portfolio-blue-600); }
.metric--amber .metric-label mc-icon, .workload-metric > strong { color: var(--portfolio-brand); }
.workload-metric--risk > strong { color: #287d3c; }
.workload-metric--risk-active > strong { color: var(--portfolio-danger); }
.health-segment--on-track { background: var(--portfolio-success); color: var(--portfolio-text); }
.health-segment--at-risk { background: var(--portfolio-warning); color: var(--portfolio-text); }
.health-segment--off-track { background: var(--portfolio-danger); color: #fff; }
.health-segment--not-planned { background: var(--portfolio-divider); color: var(--portfolio-text); }
.health-dot--on-track { background: var(--portfolio-success); }
.health-dot--at-risk { border: 1px solid #765600; background: var(--portfolio-warning); }
.health-dot--off-track { background: var(--portfolio-danger); }
.health-dot--not-planned { border: 1px solid #8a99a6; background: var(--portfolio-divider); }
.health-definition {
  margin: 10px 0 0;
  padding-top: 8px;
  border-top: 1px solid var(--portfolio-divider);
  color: var(--portfolio-muted);
  font-size: 12px;
  line-height: 1.5;
}
.health-definition strong { color: var(--portfolio-brand); }
.allocation-track span, .breakdown-track span { background: var(--portfolio-blue-700); }
.breakdown-track--at-risk span { background: var(--portfolio-warning); }
.breakdown-track--off-track span { background: var(--portfolio-danger); }
.portfolio-table th { border-color: var(--portfolio-divider); background: #f7fafc; color: var(--portfolio-muted); }
.portfolio-table td { border-color: var(--portfolio-divider); color: var(--portfolio-text); }
.portfolio-table tbody tr:hover, .portfolio-table tbody tr:focus-visible { background: #f2f9fc; }
.project-cell .project-name { color: var(--portfolio-brand); }
.rag-pill { color: var(--portfolio-text); }
.rag-pill::before { background: var(--portfolio-brand); }
.rag-pill.on-track { background: rgba(64, 171, 53, .14); }
.rag-pill.on-track::before { background: var(--portfolio-success); }
.rag-pill.at-risk { background: rgba(255, 208, 41, .24); }
.rag-pill.at-risk::before { border: 1px solid #765600; background: var(--portfolio-warning); }
.rag-pill.off-track { background: rgba(184, 0, 18, .1); }
.rag-pill.off-track::before { background: var(--portfolio-danger); }
.rag-pill.not-planned { background: rgba(124, 142, 158, .14); }
.rag-pill.not-planned::before { background: #8a99a6; }
.progress-track { background: var(--portfolio-divider); }
.progress-track span { background: var(--portfolio-blue-300); }
.record-count { background: var(--portfolio-divider); color: var(--portfolio-text); }
.scope-note { border-color: #dce8ee; border-left-color: var(--portfolio-blue-700); background: #f4f8fa; color: var(--portfolio-brand); }
.scope-note mc-icon { color: var(--portfolio-blue-700); }
.manager-list__columns { border-color: var(--portfolio-divider); background: #f7fafc; color: var(--portfolio-muted); }
.manager-select { border-color: var(--portfolio-divider); color: var(--portfolio-text); }
.manager-select:hover, .manager-select--active { background: #f2f7fa; }
.manager-select--active { box-shadow: inset 3px 0 var(--portfolio-blue-700); }
.manager-avatar { background: rgba(0, 84, 135, .08); color: var(--portfolio-brand); }
.manager-select__projects, .manager-select__risk { color: var(--portfolio-text); }
.manager-select__risk { border: 1px solid rgba(64, 171, 53, .28); background: rgba(64, 171, 53, .1); color: #216e2e; }
.manager-select__risk--active { border-color: rgba(255, 208, 41, .52); background: rgba(255, 208, 41, .24); color: #765600; }
.manager-detail__header, .manager-detail__metrics, .focus-section { border-color: var(--portfolio-divider); }
.manager-detail__metrics > div, .focus-breakdown { border-color: var(--portfolio-divider); background: #fff; }
.breakdown-row { color: var(--portfolio-muted); }
.portfolio-error { border-color: rgba(184, 0, 18, .4); color: var(--portfolio-danger); }
.empty-state, .insight-empty { color: var(--portfolio-muted); }
</style>
