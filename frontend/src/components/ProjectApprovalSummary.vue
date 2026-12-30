<template>
  <section class="project-summary" aria-label="Project summary">
    <mc-accordion>
      <mc-accordion-item id="approval-project-summary" heading="Project summary" expanded
        @accordionitemtoggle="expanded = $event.detail.expanded">
        <div slot="body" class="summary-content" :aria-busy="loading">
          <p v-if="loading" role="status">Loading project summary…</p>
          <div v-else-if="error" class="summary-stack">
            <mc-notification appearance="error" :body="error" role="alert" />
            <mc-button appearance="neutral" variant="outlined" fit="small" label="Try again" @click="load" />
          </div>
          <template v-else-if="summary">
            <div class="summary-intro">
              <div>
                <mc-tag :appearance="caseTag.appearance" fit="small" :label="caseTag.label" />
                <h2>{{ row.title }}</h2>
                <p>{{ projectLine }}</p>
              </div>
              <router-link :to="`/migration-dashboard/${row.projectId}/business-case`">Open full Business Case</router-link>
            </div>

            <dl class="summary-metrics">
              <div v-for="[label, value] in metrics" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
            </dl>

            <div class="summary-cards">
              <mc-card variant="bordered" fit="small" padding="14px">
                <h3>Why this migration</h3>
                <p>{{ summary.details.rationale || 'No submitted rationale available.' }}</p>
                <h3>Scope</h3>
                <p>{{ summary.inScope || 'No scope recorded.' }}</p>
                <p v-if="summary.scopeAssumptions"><strong>Assumptions:</strong> {{ summary.scopeAssumptions }}</p>
              </mc-card>
              <mc-card variant="bordered" fit="small" padding="14px">
                <h3>Headcount <template v-if="summary.migratableFte != null">· {{ number(summary.migratableFte) }} FTE</template></h3>
                <dl v-if="summary.levels.length" class="job-levels">
                  <div v-for="level in summary.levels" :key="level.level">
                    <dt>{{ level.level }}</dt>
                    <dd>{{ number(level.fte) }} FTE ({{ percent(level.fte / summary.migratableFte * 100) }})</dd>
                  </div>
                </dl>
                <p v-else>No locked job-level breakdown available.</p>
              </mc-card>
              <mc-card variant="bordered" fit="small" padding="14px">
                <h3>Key risks</h3>
                <p>{{ summary.details.risks || 'No submitted risks available.' }}</p>
                <h3>Recommendation</h3>
                <p>{{ summary.details.recommendation || 'No submitted recommendation available.' }}</p>
              </mc-card>
            </div>

            <div class="scope-cards">
              <mc-card variant="bordered" fit="small" padding="14px">
                <h3>L3 processes in scope</h3>
                <p class="muted">Source: Opportunity Assessment. FTE estimates may differ from locked project headcount.</p>
                <mc-table v-if="processRows.length" :data.prop="processRows" :columns.prop="columns" datakey="id"
                  caption="L3 processes in scope" fit="small" height="auto" outerborderstyle="solid" horizontallinestyle="solid" />
                <p v-else>No process assessment available.</p>
              </mc-card>
              <mc-card variant="bordered" fit="small" padding="14px" class="exception-card">
                <p class="eyebrow">Scope reconciliation</p>
                <h3>Exceptions to migration</h3>
                <div class="exception-breakdown">
                  <h4>Exception breakdown by L2 / L3</h4>
                  <p class="exception-note">Opportunity Assessment rows marked Migratable to GSC = No.</p>
                  <div class="table-scroll" tabindex="0" role="region" aria-label="Opportunity Assessment exceptions by L2 and L3">
                    <table class="exception-table exception-table--l2l3">
                      <thead><tr><th scope="col">L2</th><th scope="col">L3</th><th scope="col">Tasks</th><th scope="col">Exception FTE</th></tr></thead>
                      <tbody>
                        <tr v-for="group in summary.exceptionL2L3Groups" :key="`${group.l2}::${group.l3}`">
                          <td>{{ group.l2 || empty }}</td>
                          <td class="exception-name">{{ group.l3 || empty }}</td>
                          <td>{{ group.tasks }}</td>
                          <td><span :class="{ 'exception-fte': Number(group.exceptionFte) > 0 }">{{ number(Number(group.exceptionFte)) }}</span></td>
                        </tr>
                        <tr v-if="!summary.exceptionL2L3Groups.length"><td colspan="4" class="exception-empty">No Opportunity Assessment tasks are marked No.</td></tr>
                      </tbody>
                      <tfoot v-if="summary.exceptionL2L3Groups.length">
                        <tr>
                          <th scope="row" colspan="2">Total</th>
                          <td>{{ exceptionTaskCount }}</td>
                          <td><span :class="{ 'exception-fte': exceptionTotal > 0 }">{{ number(exceptionTotal) }}</span></td>
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                </div>
                <p class="exception-note">Opportunity Assessment rows marked Migratable to GSC = No, grouped by Exception.</p>
                <div class="table-scroll" tabindex="0" role="region" aria-label="Exceptions to migration grouped by reason">
                  <table class="exception-table">
                    <thead><tr><th scope="col">Exception</th><th scope="col">FTE Calculation (Sum)</th></tr></thead>
                    <tbody>
                      <tr v-for="group in summary.exceptionGroups" :key="group.exception">
                        <td class="exception-name">{{ group.exception }}</td>
                        <td><span :class="{ 'exception-fte': Number(group.fteCalculation) > 0 }">{{ number(Number(group.fteCalculation)) }}</span></td>
                      </tr>
                      <tr v-if="!summary.exceptionGroups.length"><td colspan="2" class="exception-empty">No Opportunity Assessment tasks are marked No.</td></tr>
                    </tbody>
                    <tfoot v-if="summary.exceptionGroups.length">
                      <tr>
                        <th scope="row">Total</th>
                        <td><span :class="{ 'exception-fte': exceptionTotal > 0 }">{{ number(exceptionTotal) }}</span></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
                <div class="reconciliation" :class="{ 'reconciliation--balanced': reconciled, 'reconciliation--gap': reconciliationGap !== null && !reconciled }">
                  <mc-icon :icon="reconciled ? 'mi-check' : 'mi-chart-pie'" size="18" />
                  <div>
                    <strong>{{ reconciliationTitle }}</strong>
                    <span>{{ reconciliationGap === null ? 'Enter Migratable FTE in Scope Statement; exception FTE is calculated from Opportunity Assessment.'
                      : `${number(scopeMigratable)} migratable + ${number(exceptionTotal)} exceptions / ${number(ambition)} ambition` }}</span>
                  </div>
                </div>
                <router-link class="oa-link" :to="{ path: `/migration-dashboard/${row.projectId}/opportunity-assessment`, query: { from: 'toll-gates', project: row.projectId } }">
                  View Opportunity Assessment <span aria-hidden="true">↗</span>
                </router-link>
              </mc-card>
            </div>

            <div class="summary-meta">
              <p>{{ row.id }} · <strong>Business owner:</strong> {{ summary.businessOwner || 'Not assigned' }}
                · <strong>Migration Manager:</strong> {{ list(summary.migrationManagers, 'Not assigned') }}</p>
              <p v-if="history.length"><strong>Approval history:</strong> {{ history.join(' · ') }}</p>
            </div>
          </template>
        </div>
      </mc-accordion-item>
    </mc-accordion>
  </section>
</template>

<script setup>
import axios from 'axios'
import { computed, ref, watch } from 'vue'
import '@maersk-global/mds-components-core/mc-accordion'
import '@maersk-global/mds-components-core/mc-accordion-item'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-card'
import '@maersk-global/mds-components-core/mc-icon'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-table'
import '@maersk-global/mds-components-core/mc-tag'

const props = defineProps({ row: { type: Object, required: true } })
const expanded = ref(true)
const summary = ref(null)
const loading = ref(false)
const error = ref('')
let requestId = 0

async function load() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  try {
    const { data } = await axios.get(`/api/approval-cycle/projects/${props.row.projectId}/summary/`)
    if (id === requestId) summary.value = data
  } catch (e) {
    if (id === requestId) error.value = e?.response?.data?.error || 'Unable to load the project summary.'
  } finally {
    if (id === requestId) loading.value = false
  }
}
watch([expanded, () => props.row], ([open, row], previous) => {
  if (previous && row !== previous[1]) summary.value = null
  if (open && (!summary.value || error.value)) load()
}, { immediate: true })

const empty = '—'
const list = (values, fallback = empty) => (values || []).filter(Boolean).join(', ') || fallback
const formatNumber = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 })
const formatMoney = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 })
const number = value => value == null ? empty : formatNumber.format(value)
const money = value => value == null ? empty : formatMoney.format(value)
const percent = value => value == null ? empty : `${number(value)}%`
const date = value => value ? new Date(value).toLocaleDateString('en-GB', { timeZone: 'UTC' }) : ''
const caseTag = computed(() => ({
  approved: { appearance: 'success', label: 'Approved Business Case' },
  submitted: { appearance: 'info', label: 'Submitted Business Case' },
  needs_review: { appearance: 'warning', label: 'Business Case needs review' },
  legacy: { appearance: 'info', label: 'Business Case on file' }
})[summary.value.caseStatus] || { appearance: 'neutral-weak', label: 'Business Case not submitted' })
const projectLine = computed(() => {
  const s = summary.value
  const locations = s.sourceCountries?.length && s.sites?.length
    ? `${list(s.sourceCountries)} → ${list(s.sites)}`
    : list(s.sourceCountries?.length ? s.sourceCountries : s.sites, '')
  const dates = [date(s.targetStart), date(s.targetEnd)].filter(Boolean).join(' – ')
  return [locations, dates && `Target: ${dates}`, s.migratableFte != null ? `${number(s.migratableFte)} locked Migratable FTE` : ''].filter(Boolean).join(' · ')
})
const metrics = computed(() => {
  const { metrics: m, region, areas, sites, migratableFte } = summary.value
  return [
    ['Region', region || empty], ['Area', list(areas)], ['GSC site', list(sites)], ['Locked Migratable FTE', number(migratableFte)],
    ['Payback', m.paybackMonths == null ? empty : `${number(m.paybackMonths)} mo`],
    ['Current annual cost', money(m.currentAnnualCost)], ['Future annual cost', money(m.futureAnnualCost)],
    ['Annual gross benefit', money(m.annualGrossBenefit)], ['Benefit %', percent(m.benefitPercent)],
    ['Net first-year benefit', money(m.netFirstYearBenefit)]
  ]
})
const columns = [
  { id: 'l2', label: 'L2' }, { id: 'l3', label: 'L3 process' }, { id: 'tasks', label: 'Tasks' },
  { id: 'gscRoute', label: 'GSC eligibility' }, { id: 'migratableFte', label: 'Migratable FTE' },
  { id: 'exceptions', label: 'Exception' }, { id: 'exceptionFte', label: 'Exception FTE' }
]
const processRows = computed(() => summary.value.processes.map((item, index) => ({
  ...item, id: index + 1, l2: item.l2 || empty, l3: item.l3 || empty,
  exceptions: list(item.exceptions), migratableFte: number(item.migratableFte), exceptionFte: number(item.exceptionFte)
})))
const exceptionTaskCount = computed(() => summary.value.exceptionL2L3Groups.reduce((sum, group) => sum + Number(group.tasks || 0), 0))
const exceptionTotal = computed(() => summary.value.exceptionGroups.reduce((sum, group) => sum + Number(group.fteCalculation || 0), 0))
const ambition = computed(() => Number(summary.value.ambitionFte || 0))
const scopeMigratable = computed(() => summary.value.scopeMigratableFte == null ? null : Number(summary.value.scopeMigratableFte))
const reconciliationGap = computed(() => scopeMigratable.value == null ? null : scopeMigratable.value + exceptionTotal.value - ambition.value)
const reconciled = computed(() => reconciliationGap.value !== null && Math.abs(reconciliationGap.value) < 0.00005)
const reconciliationTitle = computed(() => {
  if (reconciled.value) return 'Ambition fully reconciled'
  if (reconciliationGap.value === null) return 'Complete the headcount picture'
  return `${number(Math.abs(reconciliationGap.value))} FTE ${reconciliationGap.value > 0 ? 'above' : 'below'} ambition`
})
const history = computed(() => {
  const { row } = props
  const names = { bpm: 'BPM', elt: 'ELT', gsc_head: 'GSC Head-1' }
  const items = ['bpm', ...row.finalOrder].flatMap(role => {
    const decision = row.decisions[role]
    return decision?.status === 'approved' ? [[`${names[role]} approved`, date(decision.date)].filter(Boolean).join(' ')] : []
  })
  if (row.projectApproval.manualApproval) {
    const { at } = row.projectApproval.manualApproval
    items.push(['Manual email approval recorded', date(at)].filter(Boolean).join(' '))
  }
  return items
})
</script>

<style scoped>
.project-summary { margin: 0 0 24px; color: #141414; }
.summary-content, .summary-stack { display: grid; gap: 12px; }
.summary-content { padding: 4px 0 12px; }
.summary-intro { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; background: #f4f9fc; border: 1px solid #c5dce7; border-radius: 8px; padding: 14px 16px; }
.summary-intro h2 { margin: 6px 0 2px; font-size: 19px; line-height: 1.25; }
.summary-intro a { color: #005b80; font-weight: 600; }
.summary-content h3 { margin: 0; font-size: 14px; line-height: 20px; }
.summary-content p { margin: 4px 0 0; white-space: pre-line; overflow-wrap: anywhere; }
.summary-content p + h3 { margin-top: 12px; }
.summary-metrics, .summary-cards, .scope-cards { display: grid; gap: 10px; }
.summary-metrics { grid-template-columns: repeat(5, minmax(0, 1fr)); margin: 0; }
.summary-metrics > div { background: white; border: 1px solid #dce1e5; border-radius: 6px; padding: 8px 12px; overflow-wrap: anywhere; }
.summary-metrics dt, .muted, .summary-meta { color: #546678; font-size: 13px; }
.summary-metrics dd { margin: 3px 0 0; font-size: 16px; font-weight: 600; }
.summary-cards { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.scope-cards { grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); align-items: start; }
.job-levels { margin: 4px 0 0; }
.job-levels > div { display: flex; justify-content: space-between; gap: 8px; border-bottom: 1px solid #dce1e5; padding: 4px 0; }
.job-levels dd { margin: 0; font-weight: 600; }
mc-table { display: block; margin-top: 8px; }
.exception-card { --muted: var(--mds_brand_appearance_neutral_weak_text-color, #4c4c4c); }
.summary-content .eyebrow { margin: 0 0 4px; color: var(--muted); font-size: 10px; font-weight: 700; letter-spacing: .13em; text-transform: uppercase; }
.exception-breakdown { margin-top: 12px; padding-bottom: 14px; border-bottom: 1px solid #e4ebf0; }
.exception-breakdown h4 { margin: 0; color: #173a53; font-size: 13px; }
.summary-content .exception-note { margin: 4px 0 10px; color: var(--muted); font-size: 12px; line-height: 1.5; }
.exception-breakdown + .exception-note { margin-top: 12px; }
.table-scroll { max-height: 320px; overflow: auto; overscroll-behavior: contain; }
.exception-table { width: 100%; min-width: 280px; table-layout: fixed; border-collapse: separate; border-spacing: 0; }
.exception-table th:first-child, .exception-table td:first-child { width: 62%; }
.exception-table th:last-child, .exception-table td:last-child { width: 38%; text-align: right; font-variant-numeric: tabular-nums; }
.exception-table--l2l3 { min-width: 360px; }
.exception-table--l2l3 th:nth-child(1), .exception-table--l2l3 td:nth-child(1),
.exception-table--l2l3 th:nth-child(2), .exception-table--l2l3 td:nth-child(2) { width: 29%; }
.exception-table--l2l3 th:nth-child(3), .exception-table--l2l3 td:nth-child(3) { width: 14%; text-align: center; }
.exception-table--l2l3 th:nth-child(4), .exception-table--l2l3 td:nth-child(4) { width: 28%; }
.exception-table thead th { position: sticky; top: 0; z-index: 1; background: var(--mds_brand_appearance_neutral_weakest_background-color, #f7f7f7); color: var(--muted); font-size: 10px; font-weight: 700; letter-spacing: .04em; padding: 9px 10px; text-align: left; text-transform: uppercase; }
.exception-table thead th:first-child { border-radius: 7px 0 0 7px; }
.exception-table thead th:last-child { border-radius: 0 7px 7px 0; text-align: right; }
.exception-table tbody td, .exception-table tfoot th, .exception-table tfoot td { padding: 8px 10px; border-bottom: 1px solid #e9eef2; color: #33495b; font-size: 12px; vertical-align: middle; overflow-wrap: anywhere; }
.exception-table tbody tr:hover { background: #fafcfd; }
.exception-table .exception-name { color: #183c56; font-weight: 650; }
.exception-table tfoot th, .exception-table tfoot td { background: var(--mds_brand_appearance_neutral_weakest_background-color, #f7f7f7); border-bottom: 0; color: #173a53; font-weight: 700; text-align: left; }
.exception-table tfoot th:first-child { border-radius: 0 0 0 7px; }
.exception-table tfoot td:last-child { border-radius: 0 0 7px 0; text-align: right; }
.exception-table .exception-fte { color: #bd3227; font-weight: 700; }
.exception-table .exception-empty { color: var(--muted); padding: 18px 10px; text-align: center; }
.reconciliation { display: flex; align-items: center; gap: 10px; background: #f5f8fa; border: 1px solid #e7edf2; border-radius: 7px; padding: 12px; margin-top: 16px; color: var(--muted); }
.reconciliation strong { display: block; font-size: 12px; font-weight: 600; }
.reconciliation span { display: block; font-size: 11px; line-height: 1.6; margin-top: 4px; }
.reconciliation--balanced { background: #f1f9f6; border-color: #dcefe7; color: #278571; }
.reconciliation--gap { background: #fffbf2; border-color: #f3e8d1; color: #9a7836; }
.oa-link { display: inline-flex; align-items: center; gap: 8px; margin-top: 14px; color: #247da3; font-size: 12px; font-weight: 600; text-decoration: none; }
.oa-link:hover { text-decoration: underline; }
@media (max-width: 1000px) {
  .scope-cards { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 730px) {
  .summary-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .summary-cards { grid-template-columns: minmax(0, 1fr); }
}
</style>
