<template>
  <div class="rules-guide">
    <mc-notification
      appearance="info"
      fit="medium"
      icon="mi-info-circle"
      heading="How the Gantt works"
      body="The Gantt is organised as Stage → Artefact → Milestone → Cohort. Each milestone has a Planned Start / End, a Responsible Owner, an Actual Completion Date and a Completion Status. Planned dates and Owners are maintained here in an edit session. Actual dates and Status are never typed in the Gantt – they come automatically from the artefact pages."
    />

    <div class="rules-cards">
      <mc-card variant="bordered" fit="small" heading="Scope" contentalignment="left">
        <div class="rules-card-body">
          <p><mc-tag appearance="info" fit="small" label="Project level" /> One milestone for the whole project.</p>
          <p>
            <mc-tag appearance="warning" fit="small" label="Per cohort" /> One milestone row per Resources cohort. Each cohort has
            its own Plan, Owner, Status and Actual date. Completing one cohort never completes another.
          </p>
          <p>Cohorts come from the Resources page. If cohorts are added or removed there, the cohort rows here follow automatically.</p>
        </div>
      </mc-card>
      <mc-card variant="bordered" fit="small" heading="Completion Status" contentalignment="left">
        <div class="rules-card-body">
          <p><mc-tag appearance="neutral-weak" fit="small" label="Not Started" /> Nothing has been entered on the source page yet.</p>
          <p><mc-tag appearance="warning" fit="small" label="In Progress" /> The user has started entering data on the source page.</p>
          <p>
            <mc-tag appearance="success" fit="small" label="Completed" /> Only after the explicit Complete / Submit / Lock action
            described below. Entering data alone never completes a milestone.
          </p>
        </div>
      </mc-card>
      <mc-card variant="bordered" fit="small" heading="Actual Completion Date" contentalignment="left">
        <div class="rules-card-body">
          <p>The time of the Complete action on the source page, with <em>Completed By</em> recorded.</p>
          <p>When completion needs several confirmations (e.g. every KPI, every process), the <strong>latest</strong> confirmation is the Actual date.</p>
          <p>If the source page is reopened / unlocked, the milestone returns to In Progress and its Actual date is cleared.</p>
        </div>
      </mc-card>
    </div>

    <mc-card variant="bordered" fit="small" heading="Completion types" contentalignment="left">
      <mc-table
        :data.prop="TYPE_ROWS"
        :columns.prop="TYPE_COLUMNS"
        datakey="id"
        fit="small"
        height="auto"
        verticalalign="top"
        sortdisabled
        disablerowhighlightonhover
        outerborderstyle="solid"
        horizontallinestyle="solid"
      >
        <mc-tag
          v-for="row in TYPE_ROWS"
          :key="row.id"
          :slot="`${row.id}_type`"
          :appearance="TYPE_APPEARANCE[row.id]"
          fit="small"
          :label="TYPE_LABELS[row.id]"
        />
      </mc-table>
    </mc-card>

    <mc-accordion>
      <mc-accordion-item
        v-for="stage in STAGES"
        :key="stage.id"
        :id="`gantt-rules-${stage.id}`"
        :heading="`${stage.name} · ${stage.rows.length} milestones`"
        icon="mi-flag"
        fit="medium"
        expanded
      >
        <div slot="body" class="rules-stage">
          <mc-notification v-if="stage.note" appearance="neutral" fit="small" :body="stage.note" />
          <mc-table
            :data.prop="stage.tableRows"
            :columns.prop="STAGE_COLUMNS"
            datakey="id"
            fit="small"
            height="auto"
            verticalalign="top"
            sortdisabled
            disablerowhighlightonhover
            outerborderstyle="solid"
            horizontallinestyle="solid"
          >
            <template v-for="row in stage.tableRows" :key="row.id">
              <strong :slot="`${row.id}_artefact`">{{ row.artefact }}</strong>
              <mc-tag
                :slot="`${row.id}_scope`"
                :appearance="row.cohort ? 'warning' : 'info'"
                fit="small"
                :label="row.cohort ? 'Per cohort' : 'Project level'"
              />
              <div :slot="`${row.id}_source`" class="rules-cell">
                <mc-tag :appearance="TYPE_APPEARANCE[row.type]" fit="small" :label="TYPE_LABELS[row.type]" />
                <span>{{ row.source }}</span>
              </div>
              <div :slot="`${row.id}_complete`" class="rules-cell">
                <span>{{ row.complete }}</span>
                <ul v-if="row.notes?.length">
                  <li v-for="note in row.notes" :key="note">{{ note }}</li>
                </ul>
              </div>
            </template>
          </mc-table>
        </div>
      </mc-accordion-item>

      <mc-accordion-item id="gantt-rules-planning" heading="Planning, Owner and editing" icon="mi-calendar" fit="medium" expanded>
        <ul slot="body" class="rules-list">
          <li>Project-level milestones can be edited before Resources is confirmed. For each cohort, select <strong>Complete Milestone</strong> in <strong>Resources → Execution</strong>, then refresh Gantt to see its milestones. The top-bar reminder links to Resources when cohort confirmation is pending. If the project does not use cohorts, select <strong>No cohorts required</strong> and confirm Resources to plan each milestone once at project level.</li>
          <li>Any signed-in user can edit Plans and Owners; the Gantt has no project-role restriction.</li>
          <li>Click <strong>Edit</strong> to take the edit session; only one person can edit the Gantt at a time. A session lasts up to 10 minutes and <strong>Finish editing</strong> releases it; a Super Admin can <strong>Override</strong> another user's session with a reason. Changes are kept locally until <strong>Save</strong>; <strong>Discard changes</strong> reloads the saved plan.</li>
          <li>Click a milestone name or its Gantt bar to open the side panel. Planned Start / End can be picked as exact dates or as calendar weeks (Monday to Sunday). Wk52 includes any extra week before the next year's Wk01. Planned End must be on or after Planned Start. <strong>Apply</strong> keeps the change in the page; <strong>Clear Plan</strong> removes it.</li>
          <li>In Edit mode, drag a blue Planned bar to move both dates by whole weeks without changing the duration, or drag its left / right edge to change only the Planned Start / End week. Actual and summary bars cannot be dragged.</li>
          <li>The first save of a Plan is free. Changing an already saved Plan requires a comment on Save; every change is kept in the comment history (From → To, who, when) and can be viewed from the milestone.</li>
          <li>Responsible Owner: type a name or email. Stakeholder Registration members are suggested first, then the people directory (at least 2 characters). A valid email can also be entered directly. Each milestone and each cohort can have a different Owner.</li>
          <li>Actual date, Completed By and Status cannot be edited in the Gantt; use the source page action described above. <strong>Refresh status</strong> reloads them from the artefact pages.</li>
        </ul>
      </mc-accordion-item>

      <mc-accordion-item id="gantt-rules-rollup" heading="Roll-up, statistics and display" icon="mi-chart-bars-vertical" fit="medium" expanded>
        <ul slot="body" class="rules-list">
          <li><strong>Collapse / Expand:</strong> expand a Stage to see its Artefacts, an Artefact to see its Milestones, a Milestone to see its Cohorts. By default Stages and Artefacts are expanded and cohort milestones are collapsed. <em>Expand all</em> opens every level; <em>Collapse all</em> keeps Stages open and collapses Artefacts and Milestones. A collapsed row shows a summary bar: the earliest Planned Start to the latest Planned End of everything inside it, plus its Actual points.</li>
          <li><strong>Roll-up status</strong> (cohort milestone, artefact, stage): Completed when every row inside is Completed; In Progress when any row is In Progress or Completed; otherwise Not Started.</li>
          <li><strong>Project Phases:</strong> a stage's Gantt artefact is Secured when every applicable milestone has Planned dates, including every cohort when the project uses cohorts. If Resources confirms <strong>No cohorts required</strong>, only the project-level rows count. While cohort planning is unconfirmed, the Gantt artefact cannot be Secured. With at least one milestone planned it is In Progress; otherwise it is Not Started.</li>
          <li><strong>Scrolling:</strong> scroll inside the Gantt table to move through the data rows while the column headers and week labels stay pinned.</li>
          <li><strong>Week display:</strong> the timeline shows Calendar weeks (ISO, Monday to Sunday) above Timeline weeks (relative to the project, starting at <code>wk01</code> in the week after intake). Scroll horizontally if not all weeks fit. Hover over a Planned or Actual bar for its exact dates, or open the milestone details to see its dates.</li>
          <li><strong>Total Milestones</strong> counts every milestone row (each cohort row counts once). <strong>Planned Milestones</strong> counts rows with a Planned Start. <strong>Completed Milestones</strong> counts rows with Status Completed.</li>
          <li><strong>Stage navigation:</strong> click a stage card to show only that stage; <em>All stages</em> shows everything. Each card shows completed / total and planned / total, based on the selected cohorts. The <em>All stages</em> card always shows the combined counts.</li>
          <li><strong>Project Phase filter:</strong> select one or more cohorts to show only their cohort rows; project-level milestones are always shown.</li>
          <li><strong>Timeline rows:</strong> the upper Planned row shows the weeks covered by the Planned dates. The lower Actual row is read-only: the completion date from the source page is automatically matched to its project week. The Actual bar fills the completion week and is green when completion is on or before Planned End (or no Plan is set), and red when after Planned End. Hover over the Actual bar for the exact date. The current week is highlighted and marked by the Today line.</li>
          <li><strong>Overdue:</strong> a milestone whose Planned End has passed without completion shows an <em>Overdue</em> flag next to its Status.</li>
          <li><strong>Milestone and cohort detail:</strong> when a milestone is tracked per cohort, each cohort has its own Planned and Actual rows. Cohort rows are collapsed by default; expand the milestone (▸) or use Expand all to see them. A project-level milestone has its own pair of rows directly. Parent rows are read-only summaries; editing a cohort's plan or completing it doesn't change any other cohort.</li>
          <li>Stage Planned dates, Actual dates and Completion Status are stored per milestone and cohort so they can be reused by the Dashboard.</li>
        </ul>
      </mc-accordion-item>
    </mc-accordion>
  </div>
</template>
<script setup>
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-card'
import '@maersk-global/mds-components-core/mc-tag'
import '@maersk-global/mds-components-core/mc-table'
import '@maersk-global/mds-components-core/mc-accordion'
import '@maersk-global/mds-components-core/mc-accordion-item'
const TYPE_LABELS = { page: 'Page lock', derived: 'Page action', manual: 'Manual Complete' }

const pageLock = (artefact, milestone, page) => ({
  artefact,
  milestone,
  cohort: false,
  type: 'page',
  source: `${page} page`,
  started: `${page} has saved data (Toll Gate phase In Progress).`,
  complete: `${page} is confirmed / locked. The lock time is the Actual date. Unlocking the page returns the milestone to In Progress.`,
})

const STAGES = [
  {
    id: 'initiate',
    name: '1. Initiate',
    color: '#2563eb',
    note: 'Access & Enablement is not shown in Initiate; it belongs to Execute.',
    rows: [
      {
        ...pageLock('Stakeholder Registration', 'Registration complete', 'Stakeholder Registration'),
        notes: ['Complete Artefact requires every role to be individually locked, including optional roles marked Not applicable. Unlocking a required role also unlocks the page.'],
      },
      pageLock('Opportunity Assessment', 'OA finalized', 'Opportunity Assessment'),
      pageLock('Scope Statement', 'Scope finalized', 'Scope Statement'),
      pageLock('Business Case', 'Business Case submitted', 'Business Case'),
      pageLock('Project Charter', 'Charter finalized', 'Project Charter'),
      pageLock('People Consultation & Compliance', 'Checklist confirmed and completed', 'People Consultation & Compliance'),
      {
        artefact: 'Resources / FTE',
        milestone: 'Execution hiring details provided & Requisition created',
        cohort: true,
        type: 'derived',
        source: 'Resources › Execution tab',
        started: 'The cohort has at least one position row.',
        complete: 'The user clicks Complete for this cohort in the Execution tab. The click time is the Actual date.',
        notes: [
          'Only this Resources milestone is shown in Initiate.',
          'A completed cohort is locked; a Migration Manager can Reopen it with a reason, which returns the milestone to In Progress.',
        ],
      },
      {
        artefact: 'Safety & Resilience',
        milestone: 'Area questionnaire submitted',
        cohort: false,
        type: 'derived',
        source: 'Safety & Resilience › questionnaire (10 questions)',
        started: 'The Safety & Resilience page has been started.',
        complete: 'The 10-question Area questionnaire is submitted for every process. The latest submission time is the Actual date.',
      },
      {
        ...pageLock('Approvals', 'Approvals and PID creation complete', 'Approvals'),
        notes: ['Project level – not split by cohort.'],
      },
    ],
  },
  {
    id: 'plan',
    name: '2. Plan',
    color: '#7c3aed',
    note: 'Access & Enablement is not shown in Plan. SOM Readiness is a future enhancement.',
    rows: [
      {
        artefact: 'Resources / FTE',
        milestone: 'HR/TAA: Resources mobilization',
        cohort: true,
        type: 'derived',
        source: 'Resources › HR / TAA tab',
        started: 'Any position in the cohort has a hiring status other than Pending / Not Applicable, or an Actual DOJ.',
        complete: 'The user clicks Complete for this cohort in the HR / TAA tab. The click time is the Actual date.',
        notes: ['Completed cohorts are locked; Reopen needs a reason.'],
      },
      {
        artefact: 'Knowledge Transfer',
        milestone: 'GSC foundational training plan ready for delivery',
        cohort: true,
        type: 'derived',
        source: 'Knowledge Transfer › GSC L&D — Foundational Training tab',
        started: 'Start date, Foundational days, L&D Trainer or details entered for the cohort.',
        complete: 'The user clicks Complete in the Plan completion column for this cohort. Start date, Foundational (days) and L&D Trainer must be saved first.',
        notes: [
          'Each cohort completes independently.',
          'A completed cohort is read-only; Reopen needs a reason and clears the Actual date.',
        ],
      },
      {
        artefact: 'Knowledge Transfer',
        milestone: 'Area training plan ready for delivery',
        cohort: true,
        type: 'derived',
        source: 'Knowledge Transfer › Area knowledge transfer tab',
        started: '"Training delivered by" is set for any process of the cohort.',
        complete: 'The user clicks Complete <cohort> in the Area tab. "Training delivered by" must be saved for every L3 / L4 process first.',
        notes: ['Independent of the GSC L&D plan – completing one never completes the other.'],
      },
      {
        artefact: 'Baseline & KPIs',
        milestone: 'KPI and baseline definition',
        cohort: true,
        type: 'derived',
        source: 'Baseline & KPIs › cohort KPI setup',
        started: 'The cohort has KPI data on Baseline & KPIs.',
        complete: 'Every KPI of the cohort is defined and the KPI setup is submitted and locked. Weekly results are not required.',
        notes: ['Completed means the KPIs and baseline are defined – not that KPI performance meets target.'],
      },
    ],
  },
  {
    id: 'execute',
    name: '3. Execute',
    color: '#0891b2',
    rows: [
      {
        ...pageLock('Access & Enablement', 'Systems access and GSC IT enablement confirmed', 'Access & Enablement'),
        notes: [
          'MVP: one project-level milestone (Systems Access and GSC IT Enablement are not split).',
          'Once completed, all cohorts are considered ready.',
        ],
      },
      {
        artefact: 'Knowledge Transfer',
        milestone: 'GSC training delivered and scores provided',
        cohort: true,
        type: 'derived',
        source: 'Knowledge Transfer › Training Scores tab',
        started: 'Any Foundational score is entered for the cohort.',
        complete: 'The user clicks Complete GSC scores for the cohort after every FTE has a Foundational score (N/A when the cohort goes straight to KT). The click time is the Actual date.',
        notes: ['Reopen (with a reason) clears the Actual date and unlocks the Foundational scores of the cohort.'],
      },
      {
        artefact: 'Knowledge Transfer',
        milestone: 'Area training delivered and scores provided',
        cohort: true,
        type: 'derived',
        source: 'Knowledge Transfer › Training Scores tab',
        started: 'Any KT score is entered for the cohort.',
        complete: 'The user clicks Complete Area scores for the cohort after every FTE has a KT score. The click time is the Actual date.',
        notes: ['Completing the GSC milestone never completes the Area milestone for the same cohort.'],
      },
    ],
  },
  {
    id: 'monitor_control',
    name: '4. Monitor & Control',
    color: '#d97706',
    rows: [
      {
        artefact: 'Baseline & KPIs',
        milestone: 'Hypercare performance closed',
        cohort: true,
        type: 'derived',
        source: 'Baseline & KPIs › Hypercare column (per KPI)',
        started: 'Any weekly result is entered or any KPI is closed for the cohort.',
        complete: 'The user clicks Close Hypercare next to the weekly results of every KPI in the cohort. The latest close time is the Actual date.',
        notes: [
          'Hypercare starts with 4 weeks but more weeks can be added, so filled weeks never complete it.',
          'Hypercare can be closed even if some KPIs missed target, once the business confirms.',
          'KPI performance colour (green after 4 consecutive weeks on target, red otherwise) is separate from milestone completion.',
          'A closed KPI can be reopened, which returns the milestone to In Progress.',
        ],
      },
      {
        artefact: 'Safety & Resilience',
        milestone: 'BCP review and sign-off',
        cohort: false,
        type: 'derived',
        source: 'Safety & Resilience › Assess / Mitigate / Review',
        started: 'Any review has been recorded.',
        complete: 'Reviewed is confirmed at the bottom of Assess / Mitigate / Review for every process. The latest review time is the Actual date.',
        notes: ['Project level – not split by cohort.'],
      },
    ],
  },
  {
    id: 'close_realize_value',
    name: '5. Close & Realise Value',
    color: '#059669',
    rows: [
      {
        artefact: 'Resources / FTE',
        milestone: 'Area PIDs provided',
        cohort: true,
        type: 'derived',
        source: 'Resources › Area tab',
        started: 'Any position in the cohort has an Area PID entered or submitted.',
        complete: 'Area details of every position in the cohort are submitted (Submit Area). The latest submission time is the Actual date.',
        notes: ['The proposed 1:1-only business scope is still to be confirmed.'],
      },
      {
        artefact: 'Lessons Learnt',
        milestone: 'Lessons Learnt closed',
        cohort: false,
        type: 'derived',
        source: 'Lessons Learnt page',
        started: 'No In Progress state – Not Started until the lesson is submitted.',
        complete: 'The project lesson is submitted on Lessons Learnt. The submission time and submitter are the Actual date and Completed By.',
      },
      pageLock('Decisions & Agreements', 'BAU Control Agreement finalized', 'Decisions & Agreements'),
    ],
  },
]

const TYPE_APPEARANCE = { page: 'neutral-weak', derived: 'info', manual: 'warning' }
const TYPE_COLUMNS = [
  { id: 'type', label: 'Type', width: '160px', sortDisabled: true },
  { id: 'when', label: 'Completed when', sortDisabled: true },
  { id: 'usedBy', label: 'Used by', width: '32%', sortDisabled: true },
]
const TYPE_ROWS = [
  { id: 'page', when: 'The whole artefact page is confirmed / locked (its Toll Gate phase becomes Secured). Unlocking the page reverts the milestone.', usedBy: 'Single-milestone, project-level artefacts.' },
  { id: 'derived', when: 'A specific Complete / Submit / Close / Reviewed action on a tab or section of the artefact page, per cohort where applicable.', usedBy: 'Resources, Knowledge Transfer plans and training scores, Baseline & KPIs, Safety & Resilience, Lessons Learnt.' },
]
const STAGE_COLUMNS = [
  { id: 'artefact', label: 'Artefact', width: '14%', sortDisabled: true },
  { id: 'milestone', label: 'Milestone', width: '14%', sortDisabled: true },
  { id: 'scope', label: 'Scope', width: '110px', sortDisabled: true },
  { id: 'source', label: 'Source', width: '17%', sortDisabled: true },
  { id: 'started', label: 'In Progress when', width: '17%', sortDisabled: true },
  { id: 'complete', label: 'Completed when / notes', sortDisabled: true },
]
for (const stage of STAGES) {
  stage.tableRows = stage.rows.map((row, index) => ({ ...row, id: `${stage.id}-${index}` }))
}</script>

<style scoped>
.rules-guide {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.rules-cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.rules-card-body p {
  margin: 0 0 10px;
  font-size: 14px;
  line-height: 1.5;
}

.rules-card-body mc-tag {
  margin-right: 4px;
}

.rules-stage {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.rules-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  white-space: normal;
}

.rules-cell ul {
  margin: 4px 0 0;
  padding-left: 18px;
  color: #545454;
}

.rules-list {
  margin: 0;
  padding-left: 20px;
  font-size: 14px;
  line-height: 1.6;
}

.rules-list li + li {
  margin-top: 6px;
}
</style>