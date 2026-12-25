<template>
  <main class="tray">
    <header>
      <div>
        <div class="crumb">WPM Pulse &rsaquo; Approvals &rsaquo; <strong>{{ labels[role] }}</strong></div>
        <h1>{{ greeting }}</h1>
        <p v-if="!loading && !error">{{ pending.length }} business {{ pending.length === 1 ? 'case is' : 'cases are' }} awaiting {{ isSuperAdmin ? `${labels[role]} approval` : `your decision as ${labels[role]}` }}.</p>
      </div>
      <div class="date">
        <strong>{{ today.toLocaleDateString('en-GB', { dateStyle: 'full' }) }}</strong>
        <span>Decisions under GAM 2.0</span>
        <mc-button label="Refresh" appearance="neutral" variant="plain" fit="small" :disabled="loading || saving" @click="load" />
      </div>
    </header>
    <p v-if="loading" role="status">Loading approvals…</p>
    <mc-notification v-else-if="error" appearance="error" :body="error" role="alert" />
    <template v-else>
      <section class="metrics" aria-label="Approval overview">
        <article v-for="item in metrics" :key="item.label" :style="{ '--accent': item.color }">
          <strong>{{ item.label }}</strong>
          <b>{{ item.value }}</b>
          <span>{{ item.note }}</span>
        </article>
      </section>
      <mc-notification v-if="notice" appearance="success" :body="notice" role="status" />
      <nav aria-label="Approval queues">
        <button v-for="(name, key) in tabs" :key="key" :aria-pressed="tab === key" @click="tab = key">
          {{ name }} <span>{{ groups[key].length }}</span>
        </button>
        <select v-model="sort" aria-label="Sort projects">
          <option value="age">Oldest first</option>
          <option value="fte">Most FTEs</option>
        </select>
      </nav>
      <p v-if="!visible.length" class="empty" role="status">No {{ tabs[tab].toLowerCase() }} projects for {{ labels[role] }}.</p>
      <article v-for="row in visible" :key="row.id" class="project" :style="{ '--accent': accent(row) }">
        <div>
          <h2>{{ row.title }}</h2>
          <p>{{ row.products.join(', ') }} · {{ row.countries.join(', ') || '—' }} → {{ row.projectApproval.pidSites.join(', ') || '—' }}</p>
          <small>{{ row.id }}</small>
          <small v-if="row.exceptionFte > 0" class="exception">{{ number(row.exceptionFte) }} exception FTE</small>
        </div>
        <div><span>FTEs</span><strong>{{ number(row.fte) }}</strong></div>
        <div><span>Region · Area</span><strong>{{ row.region }} · {{ row.areas.join(', ') || '—' }}</strong></div>
        <div>
          <div class="steps">
            <template v-for="(key, i) in row.finalOrder" :key="key">
              <span v-if="i" aria-hidden="true">→</span>
              <b :class="step(row, key)" :aria-label="step(row, key)">{{ step(row, key) === 'approved' ? '✓' : step(row, key) === 'returned' ? '↩' : i + 1 }}</b>
              {{ labels[key] }}
            </template>
          </div>
          <p :class="{ late: tab === 'pending' && row.days > 7 }">{{ statusText(row) }} · MM: {{ row.migrationManagers.join(', ') || 'Not assigned' }}</p>
        </div>
        <mc-button :label="canReview(row) ? 'Review' : 'View'" :variant="canReview(row) ? 'filled' : 'outlined'" @click="open(row)" />
      </article>
    </template>
    <dialog ref="dialog" aria-labelledby="review-title" @cancel.prevent="close" @close="active = null">
      <template v-if="active">
        <header>
          <div>
            <h2 id="review-title">{{ labels[role] }} review · {{ active.title }}</h2>
            <p>{{ active.finalOrder.map(key => labels[key]).join(' → ') }} · {{ active.beyondBudget ? 'Outside Budget' : 'Within Budget' }}</p>
          </div>
          <mc-button label="Close" appearance="neutral" variant="plain" :disabled="saving" @click="close" />
        </header>
        <div class="details">
          <ProjectApprovalSummary :row="active" />
          <p v-for="key in active.finalOrder" :key="key">
            <strong>{{ labels[key] }}</strong> · {{ active.decisions[key].status || 'Not decided' }}
            {{ active.decisions[key].approvedBy }} {{ active.decisions[key].comment }}
          </p>
        </div>
        <footer v-if="canReview(active)">
          <mc-notification v-if="decisionError" appearance="error" role="alert" :body="decisionError" />
          <label>Comment (required for return)
            <textarea v-model="comment" rows="2" :disabled="saving" />
          </label>
          <div class="actions">
            <span>{{ active.finalOrder[0] === role ? `Next: ${labels[active.finalOrder[1]]}` : 'Final review' }}</span>
            <mc-button label="Return for revision" appearance="neutral" variant="outlined" :disabled="saving" @click="decide('returned')" />
            <mc-button label="Approve" :disabled="saving" @click="decide('approved')" />
          </div>
        </footer>
      </template>
    </dialog>
  </main>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import ProjectApprovalSummary from '../components/ProjectApprovalSummary.vue'
import { azureAuthState } from '../auth/azureAuth.js'
import { useTopbarBackLink } from '../composables/useTopbarBackLink.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-notification'

useTopbarBackLink('/approvals', 'Back to Approvals')
const route = useRoute()
const labels = { gsc_head: 'GSC Head-1', elt: 'ELT' }
const role = computed(() => route.params.tray === 'elt' ? 'elt' : 'gsc_head')
const tabs = { pending: 'Pending', approved: 'Approved', returned: 'Returned' }
const tab = ref('pending'), sort = ref('age'), rows = ref([]), isSuperAdmin = ref(false)
const loading = ref(false), error = ref(''), notice = ref(''), today = ref(new Date())
const dialog = ref(), active = ref(null), comment = ref(''), saving = ref(false), decisionError = ref('')
const greeting = computed(() => {
  const hour = today.value.getHours()
  const name = azureAuthState.user?.name?.trim().split(/\s+/)[0]
  return `Good ${hour < 12 ? 'morning' : hour < 18 ? 'afternoon' : 'evening'}${name ? `, ${name}` : ''}`
})
const number = value => Number(value).toLocaleString('en-GB', { maximumFractionDigits: 4 })
const total = (items, key = 'fte') => number(items.reduce((sum, row) => sum + Number(row[key]), 0))
const groups = computed(() => Object.fromEntries(Object.keys(tabs).map(key => [key, rows.value.filter(r => r.trayStatus === key)])))
const pending = computed(() => groups.value.pending)
const metrics = computed(() => {
  const waiting = pending.value
  const late = waiting.filter(r => r.days > 7).length
  const approved = groups.value.approved
  return [
    { label: isSuperAdmin.value ? 'Awaiting approval' : 'Awaiting your approval', value: waiting.length, note: `${late} waiting more than 7 days`, color: '#d78b00' },
    { label: 'FTEs awaiting decision', value: total(waiting), note: 'Across pending projects', color: '#0073ab' },
    { label: 'Exception FTE in pending cases', value: waiting.some(r => r.exceptionFte == null) ? 'Unavailable' : total(waiting, 'exceptionFte'), note: 'Staying out of GSC', color: '#b42318' },
    { label: isSuperAdmin.value ? 'Approved' : 'Approved by you', value: approved.length, note: `${total(approved)} FTEs`, color: '#167a3e' }
  ]
})
const visible = computed(() => [...groups.value[tab.value]].sort((a, b) =>
  sort.value === 'fte' ? b.fte - a.fte : a.since - b.since))
function canReview(row) {
  return row.trayStatus === 'pending' && row.actionable && row.currentRole === role.value
}
function step(row, key) {
  return row.currentRole === key ? 'current' : row.decisions[key].status || 'waiting'
}
function accent(row) {
  if (row.trayStatus === 'approved') return '#167a3e'
  if (row.trayStatus === 'returned' || row.days > 14) return '#b42318'
  return row.days > 7 ? '#d78b00' : '#0073ab'
}
function statusText(row) {
  if (row.trayStatus !== 'pending') return tabs[row.trayStatus]
  return row.days == null ? 'Pending' : `Waiting ${row.days} ${row.days === 1 ? 'day' : 'days'}`
}

let requestId = 0
async function load() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  try {
    const { data } = await axios.get('/api/approval-cycle/queue/', { params: { scope: role.value } })
    if (id !== requestId) return
    today.value = new Date()
    isSuperAdmin.value = data.isSuperAdmin === true
    rows.value = data.rows.map(row => {
      const since = Date.parse(row.waitingSince)
      return {
        ...row, id: row.migration_request_id, title: row.project_name || row.migration_request_id,
        fte: Number(row.projectApproval.scopeLocked ? row.projectApproval.count : row.fte_number),
        since: Number.isFinite(since) ? since : Infinity,
        days: Number.isFinite(since) ? Math.max(0, Math.floor((today.value - since) / 86400000)) : null
      }
    })
  } catch (e) {
    if (id === requestId) error.value = e.response?.data?.error || 'Unable to load approvals. Refresh to retry.'
  } finally {
    if (id === requestId) loading.value = false
  }
}
watch(role, () => {
  dialog.value?.close()
  tab.value = 'pending'
  notice.value = ''
  load()
}, { immediate: true })
async function open(row) {
  active.value = row
  comment.value = decisionError.value = notice.value = ''
  await nextTick()
  dialog.value.showModal()
}
function close() {
  if (!saving.value) dialog.value.close()
}
async function decide(action) {
  if (saving.value) return
  if (action === 'returned' && !comment.value.trim()) {
    decisionError.value = 'Add a comment to return this case for revision.'
    return
  }
  const row = active.value
  saving.value = true
  decisionError.value = ''
  try {
    await axios.post('/api/approval-cycle/decision/', {
      migration_request_id: row.id, role: role.value, action, comment: comment.value.trim(),
      version: row.projectApproval.version
    })
    if (row !== active.value) return
    dialog.value.close()
    notice.value = `${row.title}: ${tabs[action]}.`
    await load()
  } catch (e) {
    decisionError.value = e.response?.data?.error || 'Unable to confirm the decision. Refresh the queue before retrying.'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.tray { min-height:calc(100vh - 42px); padding:24px; background:#f7f9fa; color:#00243d; font-size:14px; box-sizing:border-box }
header,nav,.steps,.actions { display:flex; align-items:center; gap:10px }
header { justify-content:space-between; margin-bottom:20px }
.date { text-align:right }
h1 { font-size:26px; margin:8px 0 0 }
h2 { font-size:17px; margin:0 }
p { margin:5px 0; line-height:1.45 }
p,.crumb,.date span,.project span,.metrics span { color:#526570; font-size:13px }
.date span,.project strong,.metrics b { display:block; margin-top:4px }
.metrics { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:20px }
article,.empty { background:white; border:1px solid #d9e1e5; border-radius:8px; padding:16px 18px }
article { border-left:4px solid var(--accent) }
.metrics b { font-size:28px; margin-bottom:6px }
nav { margin:16px 0 12px }
nav button,select { border:1px solid #cdd6db; color:#00243d; background:white; padding:9px 14px; border-radius:6px; font:inherit; cursor:pointer }
nav button[aria-pressed=true] { background:#00243d; color:white; border-color:#00243d }
nav span,small { background:#809bad22; border-radius:5px; padding:2px 7px; margin-left:6px }
select { margin-left:auto }
.project { display:grid; grid-template-columns: minmax(240px,2fr) .45fr 1fr minmax(245px,1.6fr) auto; gap:20px; align-items:center; margin-bottom:10px; overflow-wrap:anywhere }
.project small { display:inline-block; margin:2px 6px 0 0 }
.exception { background:#fce9e6 }
.late,.exception { color:#a32b1c }
.steps { font-weight:600; font-size:13px; gap:7px }
.steps b { display:grid; place-items:center; border-radius:50%; width:22px; height:22px; background:#e6ebed }
.steps .approved { background:#167a3e; color:white }
.steps .current { background:#ffce68 }
.steps .returned { background:#b42318; color:white }
.empty { text-align:center; padding:40px }
dialog { width:min(1120px,94vw); max-height:90vh; border:none; border-radius:10px; padding:0; color:inherit }
dialog[open] { display:flex; flex-direction:column }
dialog::backdrop { background:#00243d70 }
dialog header,footer { padding:16px 24px; margin:0; background:#f4f8fa }
.details { overflow:auto; padding:18px 24px }
textarea { width:100%; box-sizing:border-box; margin:6px 0; padding:8px; border:1px solid #8295a1; border-radius:4px; font:inherit }
.actions span { margin-right:auto }
</style>
