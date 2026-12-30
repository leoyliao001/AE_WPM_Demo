<template>
  <PageShell class="safety-overview-shell" title="Safety & Resilience" :show-heading="false" back-to="/migration-success-partners" back-label="Back to MSP Hub" back-link-to-topbar full-width>
    <div class="safety-overview">
      <header class="safety-hero">
        <div class="safety-crumb"><RouterLink to="/migration-success-partners">Migration Success Partners Hub</RouterLink><span aria-hidden="true">›</span><b>Safety &amp; Resilience</b></div>
        <p class="safety-eyebrow">READINESS &amp; ASSURANCE</p>
        <h1>Safety &amp; Resilience</h1>
        <p>Track project-level safety readiness, submissions and reviews ahead of go-live.</p>
      </header>

      <section class="safety-metrics" aria-label="Safety and resilience overview">
        <article><span>Projects</span><strong>{{ filteredProjects.length }}</strong></article>
        <article><span>Submitted</span><strong>{{ submittedCount }}</strong></article>
        <article><span>Awaiting review</span><strong>{{ awaitingReviewCount }}</strong></article>
        <article><span>Reviewed</span><strong>{{ reviewedCount }}</strong></article>
      </section>

      <p v-if="loading" class="safety-feedback" role="status">Loading project submissions...</p>
      <p v-else-if="error" class="safety-feedback safety-feedback--error" role="alert">{{ error }} <button type="button" @click="loadProjects">Retry</button></p>

      <template v-else>
        <section class="safety-filters" aria-label="Filter project submissions">
          <label>Region<select v-model="filters.region"><option value="">All regions</option><option v-for="region in regions" :key="region">{{ region }}</option></select></label>
          <label>Area<select v-model="filters.area"><option value="">All areas</option><option v-for="area in areas" :key="area">{{ area }}</option></select></label>
          <label>Submitted<select v-model="filters.submitted"><option value="">All</option><option value="yes">Yes</option><option value="no">No</option></select></label>
          <label>Reviewed<select v-model="filters.reviewed"><option value="">All</option><option value="yes">Yes</option><option value="no">No</option></select></label>
          <label class="safety-search">Search<input v-model="filters.search" type="search" placeholder="Project ID, name or site" /></label>
          <button type="button" class="safety-reset" @click="resetFilters">Reset</button>
        </section>

        <section class="safety-panel">
          <div class="safety-panel-heading"><h2>Project submissions</h2><span>{{ filteredProjects.length }} projects</span></div>
          <div class="safety-table-wrap">
            <table>
              <thead><tr><th>Project ID</th><th>Project</th><th>Product</th><th>Region</th><th>Area</th><th>GSC Site</th><th>FTE</th><th>Go-live date</th><th>Project status</th><th>Submitted</th><th>Reviewed</th><th>Action</th></tr></thead>
              <tbody>
                <tr v-for="project in filteredProjects" :key="project.projectId">
                  <td><strong>{{ project.migrationRequestId }}</strong></td>
                  <td>{{ project.projectName }}</td>
                  <td>{{ list(project.products) }}</td>
                  <td>{{ project.region || '—' }}</td>
                  <td>{{ list(project.areas) }}</td>
                  <td>{{ list(project.sites) }}</td>
                  <td>{{ project.approvedFte ?? project.fteNumber ?? '—' }}</td>
                  <td>{{ formatDate(project.targetEndDate) }}</td>
                  <td><span class="safety-status" :class="statusClass(project.approvalStatus)">{{ project.approvalStatus || '—' }}</span></td>
                  <td><span class="safety-badge" :class="badgeClass(project.projectStatus.submitted)">{{ statusLabel(project.projectStatus.submitted) }}</span></td>
                  <td><span class="safety-badge" :class="badgeClass(project.projectStatus.reviewed)">{{ statusLabel(project.projectStatus.reviewed) }}</span></td>
                  <td><RouterLink class="safety-view" :to="{ name: 'BusinessImpactAnalysis', params: { id: project.projectId }, query: { returnTo: '/migration-success-partners/safety-resilience' } }" :aria-label="`View Safety & Resilience for ${project.projectName}`">View</RouterLink></td>
                </tr>
                <tr v-if="!filteredProjects.length"><td colspan="12" class="safety-empty">No projects match these filters.</td></tr>
              </tbody>
            </table>
          </div>
          <p class="safety-note">Submission and review status is based on the project's Safety &amp; Resilience questionnaires. “Unavailable” means the questionnaire status could not be loaded.</p>
        </section>
      </template>
    </div>
  </PageShell>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import '../styles/projectArtefacts.css'

const projects = ref([])
const loading = ref(false)
const error = ref('')
const filters = reactive({ region: '', area: '', submitted: '', reviewed: '', search: '' })
const regions = computed(() => [...new Set(projects.value.map(project => project.region).filter(Boolean))].sort())
const areas = computed(() => [...new Set(projects.value.flatMap(project => project.areas))].sort())
const filteredProjects = computed(() => {
  const query = filters.search.trim().toLowerCase()
  return projects.value.filter(project => {
    const text = `${project.migrationRequestId} ${project.projectName} ${project.products.join(' ')} ${project.sites.join(' ')}`.toLowerCase()
    return (!query || text.includes(query)) &&
      (!filters.region || project.region === filters.region) &&
      (!filters.area || project.areas.includes(filters.area)) &&
      (!filters.submitted || project.projectStatus.submitted === filters.submitted) &&
      (!filters.reviewed || project.projectStatus.reviewed === filters.reviewed)
  })
})
const submittedCount = computed(() => filteredProjects.value.filter(project => project.projectStatus.submitted === 'yes').length)
const awaitingReviewCount = computed(() => filteredProjects.value.filter(project => project.projectStatus.submitted === 'yes' && project.projectStatus.reviewed === 'no').length)
const reviewedCount = computed(() => filteredProjects.value.filter(project => project.projectStatus.reviewed === 'yes').length)

function list(value) {
  return Array.isArray(value) && value.length ? value.join(', ') : '—'
}

function formatDate(value) {
  return value ? new Date(`${value}T00:00:00`).toLocaleDateString() : '—'
}

function statusLabel(value) {
  return value === 'yes' ? 'Yes' : value === 'no' ? 'No' : 'Unavailable'
}

function badgeClass(value) {
  return value === 'yes' ? 'safety-badge--yes' : value === 'no' ? 'safety-badge--no' : 'safety-badge--unavailable'
}

function statusClass(value) {
  return value === 'Approved' ? 'safety-status--approved' : value === 'Pipeline' ? 'safety-status--pipeline' : ''
}

function resetFilters() {
  Object.assign(filters, { region: '', area: '', submitted: '', reviewed: '', search: '' })
}

function questionnaireStatus(data) {
  const questionnaires = data.questionnaires || []
  const submitted = questionnaires.length > 0 && questionnaires.every(item =>
    Boolean(item.submittedAt) || ['submitted', 'signed_off'].includes(item.status)
  )
  const reviewed = questionnaires.length > 0 && questionnaires.every(item => Boolean(item.reviews?.resilience))
  return { submitted: submitted ? 'yes' : 'no', reviewed: reviewed ? 'yes' : 'no' }
}

async function loadProjects() {
  loading.value = true
  error.value = ''
  try {
    const response = await axios.get('/api/migration-dashboard/resources/')
    const rows = response.data.rows || []
    const results = await Promise.allSettled(rows.map(async row => {
      const projectId = row.projectId ?? row.id
      const questionnaireResponse = await axios.get(`/api/migration-dashboard/projects/${projectId}/business-impact-analysis/`)
      return {
        projectId,
        migrationRequestId: row.migrationRequestId || String(projectId),
        projectName: row.projectName || '',
        products: row.products || [],
        region: row.region || '',
        areas: row.areas || [],
        sites: row.sites || (row.gscSite ? [row.gscSite] : []),
        approvedFte: row.approvedFte,
        fteNumber: row.fteNumber,
        targetEndDate: row.targetEndDate,
        approvalStatus: row.approvalStatus || row.status || '',
        projectStatus: questionnaireStatus(questionnaireResponse.data),
      }
    }))
    projects.value = results.map((result, index) => {
      if (result.status === 'fulfilled') return result.value
      const row = rows[index]
      const projectId = row.projectId ?? row.id
      return {
        projectId,
        migrationRequestId: row.migrationRequestId || String(projectId),
        projectName: row.projectName || '',
        products: row.products || [],
        region: row.region || '',
        areas: row.areas || [],
        sites: row.sites || (row.gscSite ? [row.gscSite] : []),
        approvedFte: row.approvedFte,
        fteNumber: row.fteNumber,
        targetEndDate: row.targetEndDate,
        approvalStatus: row.approvalStatus || row.status || '',
        projectStatus: { submitted: 'unavailable', reviewed: 'unavailable' },
      }
    })
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to load Safety & Resilience projects.'
  } finally {
    loading.value = false
  }
}

onMounted(loadProjects)
</script>

<style scoped>
.safety-overview { --safety-blue: #0073ab; --safety-navy: #00243d; --safety-line: #dce5eb; color: #061d3d; padding: 8px 0 32px; }
.safety-hero { background: linear-gradient(120deg, #00243d, #004a77 58%, #0879ad); border-radius: 10px; color: #fff; padding: 28px 32px; }
.safety-crumb { align-items: center; display: flex; flex-wrap: wrap; font-size: 12px; gap: 8px; margin-bottom: 20px; }
.safety-crumb a { color: #bfe6f5; text-decoration: none; }
.safety-eyebrow { color: #8fd3ec; font-size: 11px; font-weight: 800; letter-spacing: 1.4px; margin: 0 0 6px; }
.safety-hero h1 { font-family: 'Maersk Headline', 'Maersk Text', sans-serif; font-size: 30px; margin: 0 0 8px; }
.safety-hero > p:last-child { color: #d6e9f3; font-size: 14px; margin: 0; }
.safety-metrics { display: grid; gap: 14px; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 18px 0; }
.safety-metrics article { background: #fff; border: 1px solid var(--safety-line); border-radius: 8px; padding: 14px 18px; }
.safety-metrics span, .safety-metrics strong { display: block; }
.safety-metrics span { color: #607b91; font-size: 12px; }
.safety-metrics strong { font-size: 24px; margin-top: 5px; }
.safety-feedback { color: #475467; margin: 16px 0; }
.safety-feedback--error { color: #b42318; }
.safety-feedback button { background: none; border: 0; color: var(--safety-blue); cursor: pointer; font: inherit; font-weight: 700; }
.safety-filters { align-items: end; display: flex; flex-wrap: wrap; gap: 12px; margin: 18px 0; }
.safety-filters label { color: #475467; display: grid; font-size: 11px; gap: 5px; min-width: 130px; }
.safety-filters select, .safety-filters input { background: #fff; border: 1px solid #cbdde7; border-radius: 5px; color: #061d3d; font: inherit; min-height: 36px; padding: 7px 9px; }
.safety-filters .safety-search { flex: 1 1 200px; }
.safety-reset, .safety-view { align-items: center; border: 1px solid #bed5e3; border-radius: 5px; display: inline-flex; justify-content: center; min-height: 36px; padding: 7px 14px; }
.safety-reset { background: #fff; color: #06416a; cursor: pointer; font: inherit; }
.safety-panel { background: #fff; border: 1px solid var(--safety-line); border-radius: 8px; overflow: hidden; }
.safety-panel-heading { align-items: center; border-bottom: 1px solid #e2eaf0; display: flex; justify-content: space-between; padding: 14px 16px; }
.safety-panel-heading h2 { font-size: 16px; margin: 0; }
.safety-panel-heading span { color: #607b91; font-size: 12px; }
.safety-table-wrap { overflow: auto; }
.safety-table-wrap table { border-collapse: collapse; min-width: 1180px; width: 100%; }
.safety-table-wrap th { background: #f1f5f7; border-right: 1px solid #cce4ed; color: #061d3d; font-size: 11px; padding: 11px 10px; text-align: left; white-space: nowrap; }
.safety-table-wrap td { border-bottom: 1px solid #e3ebf0; font-size: 12px; padding: 11px 10px; vertical-align: middle; }
.safety-table-wrap tbody tr:nth-child(even) { background: #f8fafc; }
.safety-status, .safety-badge { border-radius: 12px; display: inline-block; font-size: 10px; font-weight: 700; padding: 4px 8px; white-space: nowrap; }
.safety-status--approved, .safety-badge--yes { background: #e2f4e9; color: #087547; }
.safety-status--pipeline, .safety-badge--no { background: #fff0e4; color: #9d5400; }
.safety-badge--unavailable { background: #eef1f4; color: #526579; }
.safety-view { background: var(--safety-navy); border: 0; color: #fff; font-size: 11px; font-weight: 700; min-height: 30px; min-width: 56px; text-decoration: none; }
.safety-view:hover { background: var(--safety-blue); }
.safety-empty { color: #607b91; padding: 24px !important; text-align: center; }
.safety-note { color: #607b91; font-size: 11px; margin: 12px 16px; }
@media (max-width: 850px) { .safety-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 600px) { .safety-hero { padding: 22px 18px; } .safety-metrics { gap: 8px; } .safety-metrics article { padding: 12px; } }
</style>
