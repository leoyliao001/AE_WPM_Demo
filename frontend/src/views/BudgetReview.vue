<template>
  <section class="budget">
    <header>
      <div>
        <div class="eyebrow"><RouterLink to="/migration-success-partners">MSP Hub</RouterLink> › Business Performance Management</div>
        <h1>Budget Review</h1>
      </div>
      <div class="actions">
        {{ new Date().toLocaleDateString('en-GB', { dateStyle: 'long' }) }}
        <mc-button fit="small" variant="outlined" appearance="neutral" :disabled="busy" label="Refresh" @click="refresh" />
      </div>
    </header>
    <div class="summary">
      <section v-for="card in cards" :key="card.title">
        <h2>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="card.icon" /></svg>
          {{ card.title }}
        </h2>
        <button v-for="[label, value, target] in card.metrics" :key="label" @click="showQueue(target)">
          {{ label }}<b>{{ value.toLocaleString('en-US') }}</b>
        </button>
      </section>
    </div>
    <div class="geography">
    <div class="crumbs">
      <button @click="region = area = ''">All regions</button>
      <template v-if="region"> / <button @click="area = ''">{{ region }}</button></template>
      <template v-if="area"> / {{ area }}</template>
    </div>
    <div v-if="!area && groups.length" class="groups">
      <button v-for="group in groups" :key="group.name" @click="region ? area = group.name : region = group.name">
        <strong>{{ group.name }}</strong>
        <span>{{ group.count }} projects · {{ group.fte }} FTE</span>
        <span class="pending">{{ group.pending }} awaiting BPM</span>
        <span aria-hidden="true" class="arrow">›</span>
      </button>
    </div>
    </div>
    <nav ref="views" aria-label="Budget views">
      <button v-for="(name, key) in tabs" :key="key" :aria-pressed="tab === key" @click="tab = key">
        {{ name }} <small>{{ queues[key].length }}</small>
      </button>
    </nav>
    <div class="filters">
      <label v-for="(label, key) in fields" :key="key">{{ label }}
        <select v-model="filters[key]">
          <option value="">All</option>
          <option v-for="value in options[key]" :key="value">{{ value }}</option>
        </select>
      </label>
    </div>
    <div class="tools">
      <h2>{{ tabs[tab] }} ({{ visible.length }})</h2>
      <div class="actions">
        <input v-model="search" type="search" placeholder="Search project, ID or PID" aria-label="Search projects">
        <mc-button fit="small" variant="plain" appearance="neutral" label="Clear filters" @click="clearFilters" />
        <mc-button v-if="tab === 'todo' && eligible.length" fit="small" :label="`Approve selected (${picked.length})`" :disabled="busy || !picked.length" @click="approve(picked)" />
        <mc-button v-if="tab === 'approved'" fit="small" label="Export CSV" :disabled="!visible.length" @click="exportApproved" />
      </div>
    </div>
    <p v-if="tab === 'pipeline'" class="pipeline-definition">Shows projects whose Business Case artefact is not yet complete. Once completed, the project moves to To be Reviewed for BPM.</p>
    <mc-notification v-if="error" appearance="error" :body="error" role="alert" />
    <mc-notification v-if="notice" appearance="success" :body="notice" role="status" />
    <p v-if="busy" role="status">Processing…</p>
    <div class="scroll">
      <table>
        <thead><tr>
          <th v-if="tab === 'todo'"><input type="checkbox" aria-label="Select all actionable projects"
            :disabled="busy || !eligible.length" :checked="!!eligible.length && picked.length === eligible.length"
            @change="selected = $event.target.checked ? eligible.map(r => r.id) : []"></th>
          <th v-for="head in headers" :key="head">{{ head }}</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in visible" :key="r.id">
            <td v-if="tab === 'todo'"><input v-model="selected" type="checkbox" :value="r.id" :aria-label="`Select ${r.id}`" :disabled="!canApprove(r) || busy"></td>
            <td><button class="link" @click="open(r, 'project')">{{ r.id }}</button></td>
            <td v-for="(v, i) in base(r)" :key="i">{{ v ?? '—' }}</td>
            <template v-if="tab === 'pid'">
              <td>{{ budget(r) }}</td>
              <td>{{ r.pid.request ? 'Submitted' : 'External RTM' }}</td>
              <td><button class="link" @click="open(r, 'request')">{{ r.pid.request || r.pid.rtm }}</button></td>
              <td>{{ r.projectApproval.filled }} / {{ r.projectApproval.count }} recorded
                <progress v-if="r.projectApproval.count" :value="r.projectApproval.filled" :max="r.projectApproval.count" aria-label="PIDs recorded" />
              </td>
              <td><mc-button v-if="r.projectApproval.canUpdate" fit="small" label="Update PID" @click="open(r, 'edit')" />
                <span v-else>Read-only</span></td>
            </template>
            <template v-else-if="tab !== 'pipeline'">
              <td>{{ r.targetStart || '—' }}</td><td>{{ r.targetEnd || '—' }}</td>
              <template v-if="tab === 'todo' && canApprove(r)">
                <td>
                  <select v-model="r.choice" :disabled="busy" aria-label="Budget status" @change="r.file = null">
                    <option value="">Select status</option><option value="within">Within Budget</option>
                    <option value="beyond">Outside Budget</option>
                  </select>
                  <label v-if="r.choice === 'beyond'">Transfer evidence (.eml, .msg, PDF; max 5 MB)
                    <span v-if="r.file">Selected: {{ r.file.name }}</span>
                    <input type="file" accept=".eml,.msg,.pdf" :disabled="busy" @change="r.file = $event.target.files[0]">
                  </label>
                </td>
                <td><mc-button fit="small" variant="outlined" label="Approve" :disabled="busy" @click="approve([r])" /></td>
              </template>
              <template v-else>
                <td>{{ budget(r) }}</td>
                <td v-for="(value, i) in signatures(r)" :key="i">{{ value || '—' }}</td>
                <td><mc-tag fit="small" :appearance="r.completed ? 'success' : 'info'"
                  :label="r.completed ? 'Approved' : tab === 'todo' ? 'Read-only' : 'Reviewed by BPM'" /></td>
              </template>
            </template>
          </tr>
        </tbody>
      </table>
      <p v-if="!visible.length && !busy && !error" role="status">
        {{ rows.length ? 'No projects match this view. Check the filters or select another tab.' : 'No BPM projects are available to your account. Only projects within your access are shown.' }}
      </p>
    </div>
    <template v-if="tab === 'pid'">
      <h2>RTM PID Updates</h2>
      <table>
        <thead><tr><th>Project ID</th><th>Request Number</th><th>PIDs recorded</th><th>Updated</th></tr></thead>
        <tbody><tr v-for="r in rtm" :key="r.id">
          <td>{{ r.id }}</td><td>{{ r.pid.rtm }}</td><td>{{ r.projectApproval.filled }}</td><td>{{ date(r.pid.updatedAt) }}</td>
        </tr></tbody>
      </table>
      <p v-if="!rtm.length">No RTM updates in this view.</p>
    </template>
    <mc-dialog :open="!!confirmation" heading="Confirm BPM review" dimension="small"
      showclosebutton hasfooterslot @closing="confirmation = null">
      <template v-if="confirmation">
        <p>Approve the budget review for {{ confirmation.items.length }} {{ confirmation.items.length === 1 ? 'project' : 'projects' }}?</p>
        <div class="review-summary">
          <span>Within Budget</span><strong>{{ confirmation.items.length - confirmation.outside }}</strong>
          <span>Outside Budget</span><strong>{{ confirmation.outside }}</strong>
        </div>
      </template>
      <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Cancel" @click="confirmation = null" />
      <mc-button slot="primaryAction" appearance="primary" label="Confirm approval" :disabled="busy || !confirmation" @click="confirmApproval" />
    </mc-dialog>
    <dialog ref="dialog" @cancel.prevent="close">
      <template v-if="active">
        <mc-button class="close" label="Close" variant="plain" @click="close" />
        <ProjectApprovalPanel v-if="mode === 'edit'" ref="panel" :row="active" :reload="reloadProject" @saved="replace" />
        <template v-else>
          <h2>{{ mode === 'request' ? (active.pid.request ? 'Submitted PID Request' : 'External RTM') : active.title }}</h2>
          <p>{{ active.id }} · {{ active.product }} · {{ active.area }}</p>
          <template v-if="mode === 'request'">
            <dl>
              <div v-for="(value, label) in requestFields" :key="label"><dt>{{ label }}</dt><dd>{{ value || '—' }}</dd></div>
            </dl>
            <table><thead><tr><th>FTE</th><th>JL</th><th>PID Number</th></tr></thead>
              <tbody><tr v-for="(level, i) in active.pid.levels" :key="i"><td>{{ i+1 }}</td><td>{{ level }}</td><td>{{ active.pid.numbers[i] || '—' }}</td></tr></tbody>
            </table>
          </template>
          <template v-else>
            <p>{{ active.caseRationale || active.proposed_scope }}</p>
            <p>Budget: {{ budget(active) }} · {{ active.businessCaseBlocked ? active.businessCaseStatus === 'needs_review' ? 'Business Case needs review' : 'Business Case required' : active.completed ? 'Approved' : 'In progress' }}</p>
            <router-link :to="{path:'/approval-cycle',query:{request:active.id,scope:active.reviewer?'mine':'all'}}">View approval details</router-link>
            <button v-if="active.transferEvidence" class="link" @click="download">Download {{ active.transferEvidence.filename }}</button>
            <p v-if="downloadError" role="alert">{{ downloadError }}</p>
            <table><thead><tr><th>Role</th><th>Reviewer</th><th>Decision</th><th>Date</th><th>Comment</th></tr></thead>
              <tbody><tr v-for="(d, role) in reviewHistory" :key="role">
                <td>{{ role.replaceAll('_',' ').toUpperCase() }}</td><td>{{ d.approvedBy || '—' }}</td>
                <td>{{ d.status || '—' }}</td><td>{{ date(d.date) }}</td><td>{{ d.comment }}</td>
              </tr></tbody>
            </table>
          </template>
        </template>
      </template>
    </dialog>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import ProjectApprovalPanel from '../components/ProjectApprovalPanel.vue'
import { useTopbarBackLink } from '../composables/useTopbarBackLink.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import { downloadTransfer, exportCsv, isPendingBudgetReview, submitBudget } from '../utils/budgetReview.js'

useTopbarBackLink('/migration-success-partners', 'Back to Partners Hub')
const views = ref()
async function showQueue(target) {
  tab.value = target
  await nextTick()
  views.value.scrollIntoView({ behavior:'smooth', block:'nearest' })
}
const tabs = { pipeline:'Pipeline FTE', todo:'To be Reviewed', done:'Review Completed', approved:'Approved', pid:'PID Creation' }
const fields = { leaders:'GSC Leader', functions:'Function', products:'Product', regions:'Region', areas:'Area', sites:'GSC Site' }
const rows = ref([]), tab = ref('todo'), selected = ref([]), search = ref('')
const region = ref(''), area = ref(''), filters = ref({})
const busy = ref(false), error = ref(''), notice = ref('')
const dialog = ref(), panel = ref(), active = ref(null), mode = ref(''), downloadError = ref('')
const { canLeave } = useUnsavedChanges(computed(() => rows.value.some(r => r.choice)), busy)
function clearFilters() {
  filters.value = Object.fromEntries(Object.keys(fields).map(k => [k, '']))
  search.value = region.value = area.value = ''
}
clearFilters()
function normalize(r) {
  return {
    ...r, id:r.migration_request_id, title:r.project_name, type:r.migration_type,
    functions:[r.function_name], regions:[r.region], functionName:r.function_name,
    product:r.products.join(', '), area:r.areas.join(', '), pid:r.projectApproval.pid,
    reviewer:r.myRoles.includes('bpm'), choice:'', file:null,
    pipeline:Number(r.fte_number) || 0, fte:r.reviewFte ?? (Number(r.fte_number) || 0),
    reviewed:!r.businessCaseBlocked && r.decisions.bpm.status === 'approved',
    pending:isPendingBudgetReview(r),
    businessCaseComplete:!r.businessCaseBlocked
  }
}
const fetchRows = async () => (await axios.get('/api/approval-cycle/queue/?scope=bpm')).data.rows.map(normalize)
async function refresh() {
  if (!canLeave()) return
  busy.value = true
  error.value = notice.value = ''
  try { rows.value = await fetchRows(); selected.value = [] }
  catch (e) { error.value = e.response?.data?.error || 'Failed to load budget data. Refresh to retry.' }
  finally { busy.value = false }
}
onMounted(refresh)
const scope = computed(() => rows.value.filter(r => (!region.value || r.region === region.value) && (!area.value || r.areas.includes(area.value))))
const distinct = (items, key) => [...new Set(items.flatMap(r => r[key]).filter(Boolean))].sort()
const options = computed(() => Object.fromEntries(Object.keys(fields).map(k => [k, distinct(rows.value, k)])))
const total = (items, key='fte') => items.reduce((n,r) => n+r[key],0)
const groups = computed(() => {
  const key = region.value ? 'areas' : 'regions'
  return distinct(scope.value,key).map(name => {
    const projects = scope.value.filter(r => r[key].includes(name))
    return { name, count:projects.length, fte:total(projects), pending:projects.filter(r => r.pending).length }
  })
})
const queues = computed(() => ({
  pipeline:scope.value.filter(r => !r.businessCaseComplete && !r.pending && r.pipeline > 0),
  todo:scope.value.filter(r => r.pending),
  done:scope.value.filter(r => r.reviewed && !r.completed),
  approved:scope.value.filter(r => r.completed),
  pid:scope.value.filter(r => r.completed && (r.pid.request || r.pid.rtm))
}))
const cards = computed(() => {
  const {pipeline, approved, todo, done} = queues.value
  return [
    {title:'Pipeline', icon:'M4 4v16h16M8 16v-5m5 5V5m5 11V8', metrics:[['Projects',pipeline.length,'pipeline'],['FTEs',total(pipeline,'pipeline'),'pipeline']]},
    {title:'Business Case approved', icon:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6', metrics:[['Projects',approved.length,'approved'],['FTEs',total(approved),'approved']]},
    {title:'Budget Review', icon:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2', metrics:[['Under review FTEs',total(todo),'todo'],['Reviewed FTEs',total(done),'done']]}
  ]
})
const visible = computed(() => queues.value[tab.value].filter(r =>
  Object.entries(filters.value).every(([k,v]) => !v || r[k].includes(v)) &&
  [r.id,r.title,r.pid.request,r.pid.rtm,...(r.pid.numbers || []),...Object.keys(fields).flatMap(k=>r[k])]
    .join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
const rtm = computed(() => visible.value.filter(r => r.pid.rtm))
const canApprove = r => r.pending && !r.businessCaseBlocked && r.reviewer && r.actionable
const eligible = computed(() => visible.value.filter(canApprove))
const picked = computed(() => eligible.value.filter(r => selected.value.includes(r.id)))
watch([search,region,area,tab,filters], () => { selected.value = [] }, {deep:true})
watch(tab, () => { if (!busy.value && rows.value.length) error.value = notice.value = '' })
const headers = computed(() => {
  const common = ['Project ID','Function','Product','Region','Area','GSC Site','Project Name']
  if (tab.value === 'pipeline') return [...common,'Pipeline FTE']
  if (tab.value === 'pid') return [...common,'FTE','Budget','Status','Request / RTM Number','PID Creation','Update PID Number']
  return [...common,tab.value === 'todo' ? 'Under review FTE' : tab.value === 'done' ? 'Reviewed FTE' : 'Approved FTE','Target Start','Target End','Budget Status',
    ...(tab.value === 'approved' ? ['GSC Head-1','Approval Date','ELT','ELT Approval Date','Manual Email Approval','Recorded on'] : []),tab.value === 'todo'?'Approve':'Status']
})
const base = r => [r.function_name,r.product,r.region,r.area,r.sites.join(', '),r.title,tab.value === 'pipeline'?r.pipeline:r.fte]
const date = value => value ? new Date(value).toLocaleDateString('en-GB') : '—'
const budget = r => r.pending && r.businessCaseBlocked ? 'Business Case needs review'
  : !r.reviewed ? 'Not reviewed' : r.beyondBudget ? 'Outside Budget' : 'Within Budget'
const signatures = r => tab.value === 'approved' ? [r.decisions.gsc_head.approvedBy,date(r.decisions.gsc_head.date),r.decisions.elt.approvedBy,date(r.decisions.elt.date),r.projectApproval.manualApproval?.by,date(r.projectApproval.manualApproval?.at)] : []
const reviewHistory = computed(() => {
  const r = active.value
  const manual = r.projectApproval.manualApproval
  const { elt, gsc_head, ...previous } = r.decisions
  if (manual) return { ...previous, manual_email_approval: { status:'Recorded', approvedBy:manual.by, date:manual.at } }
  return r.finalOrder[0] === 'gsc_head' ? { ...previous, gsc_head, elt } : r.decisions
})
function exportApproved() {
  exportCsv('WPM_Pulse_Approved_Projects.csv', [headers.value, ...visible.value.map(r =>
    [r.id,...base(r),r.targetStart,r.targetEnd,budget(r),...signatures(r),'Approved'])])
}
const confirmation = ref(null)
function approve(items) {
  if (busy.value || confirmation.value || !items.length) return
  error.value = notice.value = ''
  const invalid = items.find(r => !r.choice || (r.choice === 'beyond' &&
    (!r.file?.size || r.file.size > 5 * 1024 * 1024 || !/\.(eml|msg|pdf)$/i.test(r.file.name))))
  if (invalid) {
    error.value = `${invalid.id}: select a budget status and attach evidence for Outside Budget (.eml, .msg or PDF up to 5 MB).`
    return
  }
  const outside = items.filter(r => r.choice === 'beyond').length
  confirmation.value = { items, outside }
}
async function confirmApproval() {
  if (busy.value || !confirmation.value) return
  const { items } = confirmation.value
  confirmation.value = null
  busy.value = true
  let completed = 0
  for (const r of items) {
    try {
      const {data} = await submitBudget(r,r.choice,r.file)
      replace(data.row)
      completed++
    } catch (e) {
      error.value = `${r.id}: ${e.response?.data?.error || 'Approval failed. Refresh to check status.'} Remaining reviews stopped.`
      break
    }
  }
  if (completed) notice.value = `${completed} of ${items.length} reviews approved.`
  busy.value = false
}
function replace(raw) {
  const i = rows.value.findIndex(r => r.projectId === raw.projectId)
  const updated = normalize({...rows.value[i],...raw})
  rows.value[i] = updated
  if (active.value?.id === updated.id) active.value = updated
}
async function reloadProject(id) {
  const row = (await fetchRows()).find(r => r.id === id)
  if (!row) throw new Error('Project is no longer available.')
  replace(row)
}
async function open(row, view) {
  if (busy.value) return
  downloadError.value = ''
  active.value = row
  mode.value = view
  await nextTick()
  dialog.value.showModal()
}
function close() {
  if (panel.value && !panel.value.canLeave()) return
  dialog.value.close()
  active.value = null
}
async function download() {
  try { await downloadTransfer(active.value) }
  catch { downloadError.value = 'Unable to download evidence. Check your access and retry.' }
}
const requestFields = computed(() => {
  const p = active.value.pid
  return {'Request number':p.request,'RTM number':p.rtm,'Requested by':p.requestedBy,'Requested on':date(p.requestedAt),
    Project:p.project,'Standard customer':p.customer,'Organisation unit':p.unit,'GSC Site':p.site,
    Function:p.function,Product:p.products?.join(', '),Area:p.areas?.join(', '),'Migration type':p.migrationType}
})
</script>

<style scoped>
.review-summary { display:grid; grid-template-columns:1fr auto; gap:8px 24px; margin-top:16px }
.budget { min-width:0; max-width:100%; box-sizing:border-box; padding:16px 24px; color:#141414; font:14px/20px 'Maersk Text',Arial,sans-serif; font-variant-numeric:tabular-nums }
.eyebrow a { color:inherit }
progress { display:block; width:100%; height:8px; accent-color:#0073ab }
.scroll > p { padding:12px; text-align:center; color:#495967 }
header,.actions,.tools,nav,.groups,.crumbs { display:flex; align-items:center; gap:12px; flex-wrap:wrap }
header,.tools { justify-content:space-between }
header { color:#535b62 }
.eyebrow { font-size:12px; letter-spacing:1px; text-transform:uppercase; color:#005487; font-weight:600 }
h1 { font:400 32px/38px 'Maersk Headline',sans-serif; margin:2px 0 0; color:#00243d }
h2 { font-size:18px; font-weight:500; margin:12px 0; color:#00243d }
button,select,input { font:inherit; color:inherit; background:white }
button { border:0; padding:0; cursor:pointer }
button:hover,.link,.crumbs button { color:#006b9c; text-decoration:underline }
.summary,.filters,dl { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; margin:14px 0 }
.summary section { border:1px solid #dbe3e8; border-radius:8px; padding:12px 18px; background:#f7fafc }
.summary h2 { margin:0 0 8px; display:flex; align-items:center; gap:8px; font-size:16px }
.summary svg { width:28px; height:28px; padding:4px; border-radius:6px; background:#d9f0fb; stroke:#005487; fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round }
.summary section:nth-child(2) svg { background:#dcf4e6; stroke:#176d46 }
.summary section:last-child svg { background:#fff0cc; stroke:#925600 }
.summary button { display:inline-flex; align-items:center; gap:10px; width:50%; color:#495967; background:none; font-size:13px }
.summary button + button { border-left:1px solid #d8dade; padding-left:16px }
b { order:-1; color:#00243d; font-size:26px; line-height:32px; font-weight:500 }
.geography { display:flex; align-items:center; gap:16px; margin-bottom:12px }
.groups { flex:1; gap:8px }
.groups button { flex:1 1 310px; display:flex; align-items:center; gap:12px; padding:9px 12px; border:1px solid #d8dade; border-radius:6px; color:#465762; font-size:13px }
.groups strong { color:#00243d; font-size:14px }
.groups button:hover { background:#f2faff; border-color:#42b0d5; text-decoration:none }
.pending { margin-left:auto; color:#005487; background:#e5f5fd; border-radius:4px; padding:1px 6px }
.arrow { color:#0073ab; font-size:20px }
nav { border-bottom:1px solid #d8dade; gap:24px }
nav button { padding:12px 0; font-size:16px; border-bottom:3px solid transparent }
nav button[aria-pressed=true] { border-color:#0073ab; color:#005487; font-weight:600 }
small { border-radius:12px; padding:2px 8px; background:#eef1f3; margin-left:4px }
[aria-pressed=true] small { background:#005487; color:white }
.filters { grid-template-columns:repeat(6,minmax(0,1fr)); gap:12px; background:#f5f7f9; padding:10px 14px; margin:0 0 8px; border-radius:0 0 6px 6px }
label { display:grid; gap:4px; font-size:13px }
select,input:not([type=checkbox]) { padding:6px 8px; border:1px solid #b2bcc3; border-radius:4px; min-width:0; max-width:100% }
input[type=search] { width:264px }
input[type=checkbox] { accent-color:#005487; width:16px; height:16px; vertical-align:middle }
select:hover,input:hover { border-color:#878787 }
:focus-visible { outline:3px solid #b5e0f5; outline-offset:1px; border-color:#0ca0ce }
.scroll { overflow:auto; max-height:60vh; margin-top:6px; border:1px solid #dbe3e8; border-radius:8px }
table { width:100%; border-spacing:0; text-align:left }
th,td { padding:9px 10px; border-bottom:1px solid #dde0e2; min-width:72px }
th { background:#eaf1f5; color:#00243d; position:sticky; top:0; z-index:1; font-weight:500 }
.scroll tr:last-child td { border-bottom:0 }
.scroll tr:hover td { background:#f6fafc }
.scroll tr:has(input:checked) td { background:#e5f5fd }
.scroll td:last-child,.scroll th:last-child { position:sticky; right:0; text-align:center }
.scroll td:last-child { background:white }
td:first-child:has(input),th:first-child:has(input) { min-width:36px; width:36px }
td label { margin-top:10px; width:230px }
td .link { white-space:nowrap }
dialog { border:none; width:min(1140px,94vw); max-height:90vh; padding:24px; border-radius:8px }
dialog::backdrop { background:rgb(0 24 42 / 48%) }
.close { float:right }
dialog .link { margin-left:16px }
dt { color:#535b62 }
dd { margin:4px 0; overflow-wrap:anywhere }
</style>
