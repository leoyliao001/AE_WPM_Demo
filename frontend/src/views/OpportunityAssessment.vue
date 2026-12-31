<template>
  <section class="oa-page">
    <div v-if="loading || saving" class="oa-status" role="status">{{ saving ? 'Saving assessment…' : 'Loading opportunity assessment…' }}</div>
    <div v-if="lockFeedback" class="oa-error" role="alert">{{ lockFeedback }}</div>
    <div v-if="error" class="oa-error" role="alert">
      <p>{{ error }}</p>
      <button type="button" @click="loadAssessment().catch(() => {})">Retry</button>
    </div>
    <div v-if="documentSource" class="oa-frame-wrap">
    <iframe ref="scopeFrame" :key="frameKey" :srcdoc="documentSource" :inert="loading" title="Opportunity Assessment task-level scoping" class="oa-frame" @load="onFrameLoad" />
    <header ref="actionRow" class="oa-session-row compact-actions" :style="actionRowStyle" aria-label="Opportunity Assessment actions">
      <span v-if="dirty" class="oa-unsaved" role="status">Unsaved changes</span>
      <ProjectEditSessionBar :session="session" inline />
      <template v-if="canUseCsvActions">
        <mc-button appearance="neutral" variant="outlined" fit="small" icon="arrow-down" label="Download template" @click="triggerFrameAction('tplBtn')" />
        <mc-button appearance="neutral" variant="outlined" fit="small" icon="arrow-up" label="Bulk upload" @click="triggerFrameAction('upBtn')" />
        <mc-button appearance="neutral" variant="outlined" fit="small" icon="arrow-down" label="Export" @click="triggerFrameAction('expBtn')" />
      </template>
      <mc-button appearance="neutral" variant="outlined" fit="small" icon="arrow-clockwise" label="Reload" :disabled="loading || saving" @click="reloadAssessment" />
      <mc-button v-if="!assessmentLocked" appearance="neutral" variant="outlined" fit="small" label="Save Draft" :disabled="!canSaveDraft" @click="saveDraft" />
      <mc-button v-if="assessmentLocked && assessmentLockPermissions.unlock" appearance="neutral" variant="outlined" fit="small" icon="lock-unlocked" label="Unlock" :disabled="!leaseCanEdit || loading || saving" @click="openUnlockReason" />
      <mc-button v-else-if="!assessmentLocked && assessmentLockPermissions.lock" appearance="primary" fit="small" icon="lock" label="Complete Artefacts" :disabled="!leaseCanEdit || loading || saving" @click="submitLockAction('lock')" />
    </header>
    </div>
    <mc-dialog
      :open="deleteGroupOpen"
      heading="Delete country group?"
      dimension="small"
      showclosebutton
      hasfooterslot
      @closing="closeDeleteGroup(false)"
    >
      <div class="oa-dialog-copy">
        <p>This removes the complete {{ deleteGroupLabel }} country sheet and all assessment data entered for {{ deleteGroupCountries }}.</p>
        <strong>This action cannot be undone.</strong>
      </div>
      <mc-button
        slot="secondaryAction"
        appearance="neutral"
        variant="outlined"
        fit="medium"
        label="Cancel"
        @click="closeDeleteGroup(false)"
      />
      <mc-button
        slot="primaryAction"
        appearance="error"
        variant="filled"
        fit="medium"
        label="Delete group"
        :disabled="!leaseCanEdit"
        @click="closeDeleteGroup(true)"
      />
    </mc-dialog>
    <mc-dialog
      :open="modeSwitchOpen"
      heading="Switch scoping method?"
      dimension="small"
      showclosebutton
      hasfooterslot
      @closing="closeModeSwitch(false)"
    >
      <div class="oa-dialog-copy">
        <p>Only one method can be selected for an Opportunity Assessment.</p>
        <p>
          Continue with <strong>{{ modeSwitchTo }}</strong>? When you save, its assessment rows will replace the current active rows.
          Data from <strong>{{ modeSwitchFrom }}</strong> will not be included in the active submission.
        </p>
        <p>Use Save Draft or Complete Artefacts to save your changes to the database.</p>
      </div>
      <mc-button
        slot="secondaryAction"
        appearance="neutral"
        variant="outlined"
        fit="medium"
        label="Cancel"
        @click="closeModeSwitch(false)"
      />
      <mc-button
        slot="primaryAction"
        appearance="primary"
        variant="filled"
        fit="medium"
        label="Continue"
        :disabled="!leaseCanEdit"
        @click="closeModeSwitch(true)"
      />
    </mc-dialog>
    <mc-dialog
      :open="restoreCatalogueOpen"
      heading="Restore catalogue defaults?"
      dimension="small"
      showclosebutton
      hasfooterslot
      @closing="closeRestoreCatalogue(false)"
    >
      <div class="oa-dialog-copy">
        <p>Continue restoring <strong>{{ restoreCatalogueGroup }}</strong> to the default catalogue?</p>
        <p>All assessment data entered for this country group will be cleared. This action cannot be undone.</p>
        <p>Use Save Draft or Complete Artefacts to save the reset to the database.</p>
      </div>
      <mc-button
        slot="secondaryAction"
        appearance="neutral"
        variant="outlined"
        fit="medium"
        label="Cancel"
        @click="closeRestoreCatalogue(false)"
      />
      <mc-button
        slot="primaryAction"
        appearance="error"
        variant="filled"
        fit="medium"
        label="Restore defaults"
        :disabled="!leaseCanEdit"
        @click="closeRestoreCatalogue(true)"
      />
    </mc-dialog>
    <mc-dialog
      :open="unlockReasonOpen"
      heading="Unlock Opportunity Assessment?"
      dimension="small"
      showclosebutton
      hasfooterslot
      @closing="closeUnlockReason(false)"
    >
      <div class="oa-dialog-copy">
        <p>Explain why this submitted Opportunity Assessment needs to be reopened.</p>
        <label class="oa-dialog-label">
          Unlock reason
          <textarea v-model="unlockReason" rows="4" maxlength="2000" placeholder="Enter the reason for reopening..." :disabled="!leaseCanEdit" />
        </label>
      </div>
      <mc-button
        slot="secondaryAction"
        appearance="neutral"
        variant="outlined"
        fit="medium"
        label="Cancel"
        @click="closeUnlockReason(false)"
      />
      <mc-button
        slot="primaryAction"
        appearance="primary"
        variant="filled"
        fit="medium"
        label="Unlock"
        :disabled="!leaseCanEdit || !unlockReason.trim()"
        @click="closeUnlockReason(true)"
      />
    </mc-dialog>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import axios from 'axios'
import { useTopbarBackLink } from '../composables/useTopbarBackLink.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import scopeTemplate from '../../../refer doc/WPM_Pulse_OA_Task_Scoping.html?raw'
import oaCsvSource from '../utils/opportunityAssessmentCsv.js?raw'
import { OA_FIELD_GUIDE } from '../utils/opportunityAssessmentFieldGuide.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-dialog'

const route = useRoute()
const router = useRouter()
const scopeFrame = ref(null)
const documentSource = ref('')
const frameKey = ref(0)
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const lockFeedback = ref('')
const dirty = ref(false)
const deleteGroupOpen = ref(false)
const deleteGroupLabel = ref('')
const deleteGroupCountries = ref('')
const modeSwitchOpen = ref(false)
const modeSwitchFrom = ref('')
const modeSwitchTo = ref('')
const restoreCatalogueOpen = ref(false)
const restoreCatalogueGroup = ref('')
const unlockReasonOpen = ref(false)
const unlockReason = ref('')
const assessmentLocked = ref(false)
const assessmentLockedBy = ref('')
const assessmentBlockers = ref([])
const migrationManagerEmails = ref([])
const assessmentMigrationRequestId = ref('')
const assessmentLockPermissions = ref({ edit: true, lock: true, unlock: false })
let frameDialogRequest = null
let frameModeSwitchRequest = null
let frameRestoreCatalogueRequest = null
let frameStateRequestSeq = 0
let frameUnlockRequest = null
let revision = 0
let loadSequence = 0
const endpoint = computed(() => `/api/migration-dashboard/projects/${route.params.id}/opportunity-assessment/task-scope/`)
const backTo = computed(() => `/toll-gates?project=${route.query.project || route.params.id}`)
const backLabel = 'Back to Toll Gates'
useTopbarBackLink(backTo, backLabel)
useTopbarNotice(computed(() => {
  if (!documentSource.value || loading.value) return null
  const warnings = []
  if (assessmentLocked.value) {
    const owner = assessmentLockedBy.value ? ` by ${assessmentLockedBy.value}` : ''
    const action = assessmentLockPermissions.value.unlock
      ? 'Unlock it with a reason before making changes.'
      : 'Ask an authorised user to unlock it before making changes.'
    warnings.push({ key: 'locked', message: `The assessment is locked${owner}. ${action}` })
    warnings.push({
      key: 'migration-managers',
      message: migrationManagerEmails.value.length
        ? `Migration Manager: ${migrationManagerEmails.value.join(', ')}`
        : 'No Migration Manager is assigned in the saved Stakeholder Registration. Contact a Super Admin.'
    })
  } else if (!assessmentLockPermissions.value.edit) {
    warnings.push({ key: 'permission', message: 'You do not have permission to edit this assessment.' })
  }
  const blockers = assessmentLocked.value ? [] : assessmentBlockers.value
  return warnings.length || blockers.length
    ? { heading: 'Opportunity Assessment needs attention', blockersHeading: 'Before locking', blockers, warnings }
    : null
}))

function buildDocument(data) {
  const config = JSON.stringify({
    ...data,
    lockedAt: data.lockedAt || '',
    fieldGuide: OA_FIELD_GUIDE,
  }).replace(/</g, '\\u003c')
  const catalogueAdditions = JSON.stringify(data.catalogue_additions || []).replace(/</g, '\\u003c')
  const fpoApprover = escapeHtml(data.fpo_approver_email || 'Not assigned')
  let source = scopeTemplate
    .replace(/<header class="top">[\s\S]*?<\/header>/, '')
    .replace(
      '<span id="fpoApprover">Not assigned</span>',
      `<span id="fpoApprover">${fpoApprover}</span>`
    )
    .replace('<script>', `<script>window.OA_CONFIG=${config};`)
    .replace(/const MIGRATION_ID=.*?;/, 'const MIGRATION_ID=window.OA_CONFIG.migration_request_id;')
    .replace(/const CAT=([^\r\n]*);/, (_match, catalogue) => `const CAT=${catalogue}.concat(${catalogueAdditions});`)
    .replace(/const INTAKE=.*?;\r?\n/, 'const INTAKE=window.OA_CONFIG.intake;\n')
    .replace('From project intake', 'Owner from Stakeholder Registration')
    .replace('textContent=INTAKE.owner;', 'textContent=INTAKE.owner || "Unassigned";')
    .replace('<input type="file" id="file" accept=".csv" hidden>', '<div id="csvFeedback" class="csv-feedback" role="alert" hidden><button type="button" id="csvFeedbackClose" aria-label="Dismiss upload errors">×</button><strong>Upload failed. No changes were applied.</strong><pre id="csvFeedbackDetails"></pre></div><input type="file" id="file" accept=".csv,.xlsx" hidden>')
    .replace(/function load\(\)\{[^\r\n]*/, 'function load(){S=JSON.parse(JSON.stringify(window.OA_CONFIG.state));S.task=S.task||[]}')
    .replace('opt([INTAKE.product])', 'opt(INTAKE.catalogue_products.length?INTAKE.catalogue_products:[INTAKE.product])')
    .replace('$("bP").value=INTAKE.product;', '$("bP").selectedIndex=0;')
    .replace('<select id="bP" hidden></select>', '<div class="f" id="productField" hidden><label>Product</label><select id="bP"></select><div class="hint"></div></div>')
    .replace(
      '<section class="builder hidden" id="builder">',
      `<section class="catcountry" id="catCountry">
        <div class="f"><label>Select country <em>*</em></label><button type="button" class="fbtn" id="catCountryBtn">Add country(s)</button><div class="hint">Select one or multiple countries and click Add to create a group.</div></div>
        <div class="countryStats selectorStats" id="countryStats">
          <div><b>Total Countries :</b> <span id="csTotal">0</span></div>
          <div><b>OA Started :</b> <span id="csStarted">0</span></div>
          <div><b>OA Completed :</b> <span id="csDone">0</span></div>
          <div><b>OA Pending :</b> <span id="csPending">0</span></div>
        </div>
      </section>
      <div class="tabrow"><div class="ctabs" id="catTabs"></div></div>
      <section class="builder hidden" id="builder">`
    )
    .replace(
      '<section class="gfilters">',
      '<div id="catGroupNote" class="hidden" role="status"></div><section class="gfilters">'
    )
    .replace(/<button class="btn" onclick="history\.back\(\)">[\s\S]*?<\/button>/, '')
    .replace(/<footer class="foot">[\s\S]*?<\/footer>/, '')
    .replace(/<div class="bar-actions">([^\r\n]*?)<\/div>/, '<div class="bar-right"><div class="bar-actions hidden" id="csvActions">$1</div><div id="hostActionsSlot" aria-hidden="true"></div></div>')
    .replace(/function setDirty\(v\)\{[^\r\n]*/, 'function setDirty(v){dirty=v}')
    .replace('setDirty(ok>0);render();', 'if(ok)setDirty(true);render();')
    .replace('$("save").onclick=()=>{localStorage.setItem(STORE,JSON.stringify(S));setDirty(false);toast("Saved")};', '')
    .replace('$("reload").onclick=()=>{if(dirty&&!confirm("Discard unsaved changes?"))return;load();setDirty(false);if(mode)setMode(mode)};', '')
  const integration = `
const HOST_ORIGIN=parent.location.origin,requests=new Map();let requestSeq=0;
${oaCsvSource}
function requestParent(action,payload){return new Promise((resolve,reject)=>{const id=++requestSeq;requests.set(id,{resolve,reject});parent.postMessage({type:"oa-scope-request",id,action,payload},HOST_ORIGIN)})}
addEventListener("message",event=>{if(event.source!==parent||event.origin!==HOST_ORIGIN||event.data?.type!=="oa-scope-response")return;const pending=requests.get(event.data.id);if(!pending)return;requests.delete(event.data.id);event.data.error?pending.reject(new Error(event.data.error)):pending.resolve(event.data.data)});
const OA_LOCKED=Boolean(window.OA_CONFIG.lockedAt);
let sessionEditable=false;
addEventListener("message",event=>{
  if(event.source!==parent||event.origin!==HOST_ORIGIN||event.data?.type!=="oa-state-request")return;
  parent.postMessage({type:"oa-state-response",id:event.data.id,state:S},HOST_ORIGIN);
});
const viewingControls="#visibleRows,#csvFeedbackClose,.gfilters button,.gfilters input,.gfilters select,.ctab";
function canEditAssessment(){return sessionEditable&&!OA_LOCKED&&window.OA_CONFIG.permissions?.edit}
function enforceAssessmentLock(){
  const readOnly=!canEditAssessment();
  $("csvActions").classList.toggle("hidden",readOnly);
  document.querySelectorAll("button,input,select,textarea,.mcard,.ctabx").forEach(control=>{
    const blocked=readOnly&&!control.matches(viewingControls);
    control.toggleAttribute("inert",blocked);
    if(blocked)control.setAttribute("aria-disabled","true");
    else control.removeAttribute("aria-disabled");
  });
}
addEventListener("message",event=>{
  if(event.source!==parent||event.origin!==HOST_ORIGIN||event.data?.type!=="oa-edit-session")return;
  sessionEditable=event.data.editable===true;
  enforceAssessmentLock();
});
new MutationObserver(enforceAssessmentLock).observe(document.body,{childList:true,subtree:true});
const CATALOGUE_COUNTRIES=[...(window.OA_CONFIG.intake.catalogue_countries?.length?window.OA_CONFIG.intake.catalogue_countries:INTAKE.countries||[])];
const SELECTED_CATALOGUE_PRODUCTS=new Set((INTAKE.catalogue_products?.length?INTAKE.catalogue_products:INTAKE.products?.length?INTAKE.products:[INTAKE.product]).map(product=>String(product||"").replace(/^General\s+/i,"").trim()).filter(Boolean));
const baseRender=render;
const catalogueRows=group=>CAT.flatMap((item,index)=>SELECTED_CATALOGUE_PRODUCTS.has(String(item[0]||"").trim())?[{id:\`\${group.id}_\${index}\`,...rowFromCat(index),ctry:group.countries.join("; ")}]:[]);
function filterCatalogueRows(rows){return (rows||[]).filter(row=>SELECTED_CATALOGUE_PRODUCTS.has(String(row.p??row.product??"").trim()))}
function catalogueGroups(){if(!Array.isArray(S.catGroups))S.catGroups=[];return S.catGroups}
function usedCatalogueCountries(){return new Set(catalogueGroups().flatMap(group=>group.countries||[]))}
function activeCatalogueGroup(){return catalogueGroups().find(group=>group.id===S.activeCatGroup)}
function migrateCatalogueState(){
  const groups=catalogueGroups();
  if(groups.length){groups.forEach(group=>{group.rows=filterCatalogueRows(group.rows)});return}
  if(!Array.isArray(S.cat)||!S.cat.length)return;
  S.cat=filterCatalogueRows(S.cat);
  const countries=[...new Set(S.cat.flatMap(row=>row.ctry&&row.ctry!=="All"?splitC(row.ctry):INTAKE.countries||[]))];
  const group={id:"cg_legacy_1",label:countries.length===1?countries[0]:"Group 1",countries,rows:S.cat};
  S.catGroups=[group];S.activeCatGroup=group.id;
}
function normalizeCatalogueGroupLabels(){
  let sequence=Number(S.catGroupSeq)||0;
  catalogueGroups().forEach((group,index)=>{
    const match=String(group.label||"").match(/^Group\s*(\d+)$/i);
    const number=match?Number(match[1]):index+1;
    group.rows=filterCatalogueRows(group.rows);
    group.label=group.countries?.length===1?group.countries[0]:"Group"+number;
    sequence=Math.max(sequence,number);
  });
  S.catGroupSeq=sequence;
  if(!activeCatalogueGroup()&&catalogueGroups().length)S.activeCatGroup=catalogueGroups()[0].id;
  syncActiveCatalogueRows();
}
function availableCatalogueCountries(){const used=usedCatalogueCountries();return CATALOGUE_COUNTRIES.filter(country=>!used.has(country))}
function openCountryAddPicker(anchor,available,callback){
  pk.innerHTML=\`<label class="all"><input type="checkbox" id="pkAll"> Select all</label><div class="pklist">\${available.map(country=>\`<label><input type="checkbox" value="\${esc(country)}"> \${esc(country)}</label>\`).join("")}</div><div class="pkf"><button type="button" class="btn pri" id="pkOk" disabled>Add</button></div>\`;
  const boxes=[...pk.querySelectorAll(".pklist input")],all=pk.querySelector("#pkAll"),ok=pk.querySelector("#pkOk");
  const sync=()=>{all.checked=boxes.every(box=>box.checked);all.indeterminate=!all.checked&&boxes.some(box=>box.checked);ok.disabled=!boxes.some(box=>box.checked)};
  all.onchange=()=>{boxes.forEach(box=>box.checked=all.checked);sync()};
  boxes.forEach(box=>box.onchange=sync);
  sync();
  pk.classList.remove("hidden");
  const rect=anchor.getBoundingClientRect(),height=pk.offsetHeight;
  pk.style.left=Math.max(8,Math.min(rect.left,innerWidth-262))+"px";
  pk.style.top=(rect.bottom+height+8>innerHeight?Math.max(8,rect.top-height-4):rect.bottom+4)+"px";
  ok.onclick=()=>{callback(boxes.filter(box=>box.checked).map(box=>box.value));closePicker()};
}
function commitCatalogueCountries(selected){
  const countries=[...new Set(selected)].filter(country=>availableCatalogueCountries().includes(country));
  if(!countries.length)return toast("Select at least one country");
  const sequence=Number(S.catGroupSeq||0)+1;S.catGroupSeq=sequence;
  const group={id:\`cg_\${Date.now()}_\${sequence}\`,label:countries.length===1?countries[0]:\`Group\${sequence}\`,countries};
  group.rows=catalogueRows(group);
  catalogueGroups().push(group);S.activeCatGroup=group.id;syncActiveCatalogueRows();
  $("catCountryBtn").textContent="Add country(s)";
  renderCatalogueGroups();render();setDirty(true);toast(group.label+" created");
}
function updateCatalogueStats(){
  const started=usedCatalogueCountries().size;
  $("csTotal").textContent=CATALOGUE_COUNTRIES.length;$("csStarted").textContent=started;$("csDone").textContent=0;$("csPending").textContent=Math.max(0,CATALOGUE_COUNTRIES.length-started);
  $("countryStats").classList.toggle("show",mode==="cat");
}
function syncActiveCatalogueRows(){
  const group=activeCatalogueGroup();S.cat=group?group.rows:[];
}
function updateCatalogueVisibility(){
  const show=mode==="cat"&&!!activeCatalogueGroup();
  $("restoreCatDefaults").classList.toggle("hidden",!show);
  const countryBulkOption=[...$("bulkField").options].find(option=>option.value==="ctry");
  if(countryBulkOption){countryBulkOption.hidden=mode==="cat";if(mode==="cat"&&$("bulkField").value==="ctry"&&BULK[0]){$("bulkField").value=BULK[0].k;fillBulk()}}
  document.querySelector(".gfilters")?.classList.toggle("hidden",mode==="cat"&&!show);
  document.querySelector(".grid")?.classList.toggle("hidden",mode==="cat"&&!show);
  document.querySelector(".pager")?.classList.toggle("hidden",mode==="cat"&&!show);
  $("selbar").classList.toggle("hidden",mode==="cat"&&!show);
  updateCatalogueStats();
}
function renderCatalogueGroups(){
  updateCatalogueStats();
  const tabs=$("catTabs"),groups=catalogueGroups();
  if(!groups.length){tabs.classList.remove("show");tabs.innerHTML="";$("catGroupNote").classList.add("hidden");syncActiveCatalogueRows();return}
  if(!activeCatalogueGroup())S.activeCatGroup=groups[0].id;
  tabs.innerHTML=groups.map(group=>\`<button type="button" class="ctab \${group.id===S.activeCatGroup?"on":""}" data-group="\${esc(group.id)}">\${esc(group.label)} <span class="ctabx" data-delete="\${esc(group.id)}" role="button" aria-label="Delete \${esc(group.label)}">×</span></button>\`).join("");
  tabs.classList.add("show");
  tabs.querySelectorAll("[data-group]").forEach(button=>button.onclick=event=>{
    if(event.target.dataset.delete)return;
    S.activeCatGroup=button.dataset.group;syncActiveCatalogueRows();renderCatalogueGroups();baseRender();updateCatalogueVisibility();setDirty(true);
  });
  tabs.querySelectorAll("[data-delete]").forEach(button=>button.onclick=async event=>{
    event.stopPropagation();const group=catalogueGroups().find(item=>item.id===event.currentTarget.dataset.delete);if(!group)return;
    try{const confirmed=await requestParent("confirm-delete-catalogue-group",{label:group.label,countries:group.countries});if(!confirmed)return;S.catGroups=catalogueGroups().filter(item=>item.id!==group.id);if(S.activeCatGroup===group.id)S.activeCatGroup=S.catGroups[0]?.id||"";syncActiveCatalogueRows();$("catCountryBtn").textContent="Add country(s)";renderCatalogueGroups();baseRender();updateCatalogueVisibility();setDirty(true);toast(group.label+" country sheet deleted")}catch(error){toast(error.message)}
  });
  const group=activeCatalogueGroup();
  $("catGroupNote").innerHTML=\`<b>Note:</b> Countries included in \${esc(group.label)}: \${esc(group.countries.join(", "))}\`;
  $("catGroupNote").classList.remove("hidden");
}
render=function(){
  baseRender();
  updateCatalogueVisibility();
};
function hierarchyKey(row){return [row.product??row.p,row.l1,row.l2,row.l3,row.l4].map(value=>String(value||"").trim().toLowerCase()).join("|")}
let pendingCatalogueRows=[];
function queueCatalogueAcknowledgement(rows){pendingCatalogueRows.push(...(rows||[]))}
function addCatalogueEntries(entries){const known=new Set(CAT.map(row=>row.slice(0,5).map(value=>String(value||"").trim().toLowerCase()).join("|")));let changed=false;(entries||[]).forEach(row=>{const key=hierarchyKey({product:row[0],l1:row[1],l2:row[2],l3:row[3],l4:row[4]});if(!known.has(key)){CAT.push(row);known.add(key);changed=true}});if(changed){if(mode==="cat"){ensureCat();buildFilters();render()}else if(mode==="task"){const selected=$("bL1").value;onBP();if(selected)$("bL1").value=selected;onBL1()}}}
async function refreshCatalogueRequests(){try{const data=await requestParent("fpo-catalogue-refresh");catalogueRequests=data.catalogue_requests||[];addCatalogueEntries(data.catalogue_additions);renderCatalogueReminders();return catalogueRequests}catch(error){toast(error.message||"Unable to refresh FPO request status.");return catalogueRequests}}
async function acknowledgeCatalogueRows(rows){await refreshCatalogueRequests();const candidates=rows||[];for(const item of [...catalogueRequests]){if(item.status!=="approved"||!candidates.some(row=>hierarchyKey(row)===hierarchyKey(item)))continue;try{await requestParent("fpo-catalogue-acknowledge",{request_id:item.id,product:item.product,l1:item.l1,l2:item.l2,l3:item.l3,l4:item.l4});catalogueRequests=catalogueRequests.filter(request=>request.id!==item.id)}catch(error){toast(error.message||"Unable to update the approved catalogue request.")}}renderCatalogueReminders()}
const originalSetDirty=setDirty;
setDirty=function(value){originalSetDirty(value);parent.postMessage({type:"oa-scope-dirty",dirty:value},HOST_ORIGIN)};
renderCatalogueReminders();
$("fpoCancel").onclick=closeFpoRequest;
$("fpoAddEntry").onclick=()=>{if(document.querySelectorAll("#fpoEntries .fpo-entry").length>=100){toast("A request can include up to 100 entries.");return}addFpoEntry()};
$("fpoRequestModal").addEventListener("click",event=>{if(event.target.id==="fpoRequestModal")closeFpoRequest()});
$("fpoRequestForm").addEventListener("submit",event=>{const entries=[...document.querySelectorAll("#fpoEntries .fpo-entry")];const seen=new Map();for(const [index,entry] of entries.entries()){const hierarchy=[...entry.querySelectorAll("[data-field]")].map(input=>input.value.trim().toLowerCase());const key=JSON.stringify(hierarchy);if(seen.has(key)){event.preventDefault();event.stopImmediatePropagation();toast("Hierarchy "+(index+1)+" duplicates Hierarchy "+seen.get(key)+". Change or remove the duplicate.");const field=entry.querySelector('[data-field="l1"]');field.focus();field.scrollIntoView({block:"center"});return}seen.set(key,index+1)}},true);
$("fpoRequestForm").addEventListener("submit",async event=>{event.preventDefault();const button=$("fpoSubmit");button.disabled=true;try{const entries=[...document.querySelectorAll("#fpoEntries .fpo-entry")].map(entry=>Object.fromEntries([...entry.querySelectorAll("[data-field]")].map(input=>[input.dataset.field,input.value.trim()])));const payload={product:$("fpoProduct").value,entries,request_comment:$("fpoReason").value.trim()};const created=await requestParent("fpo-catalogue-request",payload);for(const row of created.entries||[])catalogueRequests.unshift({id:row.id,batch_id:created.batch_id,...row,request_comment:payload.request_comment,status:created.status,decision_comment:"",created_at:new Date().toISOString()});renderCatalogueReminders();closeFpoRequest();const count=created.count||entries.length;toast(count+" FPO request entr"+(count===1?"y":"ies")+" submitted")}catch(error){toast(error?.response?.data?.error||error.message||"Unable to submit the FPO request.")}finally{button.disabled=false}});
if(INTAKE.products.length>1){$("productField").hidden=false;document.querySelector(".bbody").classList.add("multi-product")}
$("bP").onchange=onBP;
ensureCat=syncActiveCatalogueRows;
migrateCatalogueState();
normalizeCatalogueGroupLabels();
$("catCountryBtn").onclick=event=>{
  const available=availableCatalogueCountries();
  if(!available.length)return toast("All countries have already been added");
  openCountryAddPicker(event.currentTarget,available,selected=>commitCatalogueCountries(selected));
};
$("restoreCatDefaults").onclick=async()=>{
  const group=mode==="cat"?activeCatalogueGroup():null;
  if(!group)return;
  try{
    const confirmed=await requestParent("confirm-restore-catalogue",{label:group.label,countries:group.countries});
    if(!confirmed)return;
    const countries=(group.countries||[]).join("; ");
    const resetRows=(group.rows||[]).map(row=>{
      const ref=Number(row.ref);
      if(!Number.isInteger(ref)||!CAT[ref])throw new Error("Catalogue defaults are unavailable for one or more rows.");
      return {...row,...rowFromCat(ref),id:row.id,ctry:countries};
    });
    const changed=group.rows.some((row,index)=>Object.keys(resetRows[index]).some(key=>row[key]!==resetRows[index][key]));
    group.rows=resetRows;
    syncActiveCatalogueRows();
    sel.clear();
    clearFilters(false);
    page=1;
    render();
    if(changed)setDirty(true);
    toast(changed?"Current country group restored to catalogue defaults":"This country group is already at its defaults");
  }catch(error){toast(error.message||"Unable to restore catalogue defaults.")}
};
const originalSetMode=setMode;
setMode=function(value){
  originalSetMode(value);S.mode=value;
  $("catCountry").classList.toggle("show",value==="cat");
  if(value==="cat"){syncActiveCatalogueRows();renderCatalogueGroups()}
  else{$("catTabs").classList.remove("show");$("catGroupNote").classList.add("hidden")}
  render();setDirty(true);
};
if(S.mode){originalSetMode(S.mode);$("catCountry").classList.toggle("show",S.mode==="cat");if(S.mode==="cat"){syncActiveCatalogueRows();renderCatalogueGroups()}render();document.querySelectorAll(".mcard").forEach(button=>{const on=button.dataset.mode===S.mode;button.classList.toggle("on",on);button.setAttribute("aria-checked",String(on))});setDirty(false)}
let modeSwitchPending=false;
document.querySelectorAll(".mcard").forEach(card=>card.onclick=async()=>{
if(modeSwitchPending)return;
const nextMode=card.dataset.mode;
if(nextMode===mode)return;
if(mode){
  modeSwitchPending=true;
  try{
    const confirmed=await requestParent("confirm-mode-switch",{from:mode,to:nextMode});
    if(!confirmed)return;
  }catch(error){toast(error.message);return}
  finally{modeSwitchPending=false}
}
document.querySelectorAll(".mcard").forEach(button=>{
  const on=button===card;
  button.classList.toggle("on",on);
  button.setAttribute("aria-checked",String(on));
});
setMode(nextMode);
});
addEventListener("message",async event=>{
  if(event.source!==parent||event.origin!==HOST_ORIGIN||event.data?.type!=="oa-save-draft")return;
  if(!canEditAssessment()||!dirty||document.body.inert)return;
  document.body.inert=true;
  try{
    S.mode=mode;
    const result=await requestParent("save",{migration_request_id:MIGRATION_ID,state:S});
    S=result.state;setDirty(false);render();
    const queued=pendingCatalogueRows;pendingCatalogueRows=[];await acknowledgeCatalogueRows(queued);
    toast("Saved to database");
  }catch(error){toast(error.message)}finally{document.body.inert=false}
});
document.querySelectorAll(".mcard").forEach(button=>{button.setAttribute("aria-label",button.querySelector("b").textContent)});
document.querySelectorAll(".f select").forEach(select=>{const label=select.closest(".f").querySelector("label");if(label)select.setAttribute("aria-label",label.textContent.replace("*","").trim())});
$("prev").setAttribute("aria-label","Previous page");$("next").setAttribute("aria-label","Next page");
const originalCell=cell;cell=function(row,column){
  if(column.k==="ctry"&&mode==="cat"&&activeCatalogueGroup())return '<td><span class="countryLocked" title="'+esc(activeCatalogueGroup().countries.join(", "))+'">'+esc(ctryLabel(activeCatalogueGroup().countries.join("; ")))+'</span></td>';
  const html=originalCell(row,column).replace(/<input data-id/g,'<input aria-label="'+esc(column.h)+'" data-id').replace(/<select data-id/g,'<select aria-label="'+esc(column.h)+'" data-id');
  return column.k==="exc"&&row.mgsc==="Yes"?html.replace('<select ','<select disabled title="'+EXC_NA+'" '):html
};
const EXC_NA="Not applicable when Migratable to GSC is Yes";
function clearYesExceptions(list){(list||[]).forEach(row=>{if(row&&row.mgsc==="Yes")row.exc=""})}
const originalOnEdit=onEdit;onEdit=function(event){
  const el=event.target;
  if(el.dataset.k==="mgsc"){
    const row=rows().find(item=>item.id===el.dataset.id),exc=el.closest("tr")?.querySelector('select[data-k="exc"]'),yes=el.value==="Yes";
    if(row&&yes)row.exc="";
    if(exc){exc.disabled=yes;exc.value=row?.exc||"";if(yes)exc.title=EXC_NA;else exc.removeAttribute("title")}
  }
  return originalOnEdit(event)
};
const originalBulkApply=$("bulkApply").onclick;$("bulkApply").onclick=()=>{originalBulkApply();clearYesExceptions(rows());render()};
function catalogueExportRows(){return catalogueGroups().flatMap(group=>group.rows||[])}
function csvRows(){return mode==="cat"?catalogueExportRows():rows()}
function csvText(exported){return OACsv.exportFile({rows:exported,columns:COLS,migrationId:MIGRATION_ID,fte})}
$("csvFeedbackClose").onclick=()=>{$("csvFeedback").hidden=true};
$("expBtn").onclick=()=>{
  if(!mode)return toast("Select a scoping method first");
  const exported=csvRows();
  download("OA_Scope_"+MIGRATION_ID+".csv",csvText(exported));
  toast("Exported all "+exported.length+" rows"+(mode==="cat"?" from all country groups":""));
};
$("tplBtn").onclick=async()=>{
  if(!mode)return toast("Select a scoping method first");
  try{
    const templateRows=csvRows();
    await requestParent("download-xlsx-template",{rows:templateRows,columns:COLS,migrationId:MIGRATION_ID,countries:COUNTRIES,products:[...SELECTED_CATALOGUE_PRODUCTS],catalogue:CAT,mode});
    toast("Excel template downloaded with "+templateRows.length+" scope rows");
  }catch(error){toast(error.message||"Unable to generate the Excel template")}
};
$("file").onchange=async event=>{
  const file=event.target.files[0];if(!file)return;
  const showError=error=>{$("csvFeedbackDetails").textContent=error.message||"Unable to read the upload file.";$("csvFeedback").hidden=false;$("csvFeedback").scrollIntoView({block:"nearest"})};
  try{
    if(!canEditAssessment())throw new Error("Start an edit session and unlock the assessment before uploading");
    const isExcel=/\.xlsx$/i.test(file.name);
    if(!isExcel&&!/\.csv$/i.test(file.name))throw new Error("Choose a .csv or .xlsx file.");
    const content=isExcel
      ? await requestParent("parse-xlsx",{buffer:await file.arrayBuffer()})
      : await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=()=>reject(new Error("Unable to read CSV file."));reader.readAsText(file)});
    if(!canEditAssessment())throw new Error("The assessment is no longer editable. No changes were applied.");
    const result=OACsv.prepareUpload(String(content),{mode,migrationId:MIGRATION_ID,catalogue:CAT,groups:catalogueGroups(),tasks:S.task,countries:COUNTRIES,columns:COLS,editFields:EDIT,rowFromCat,seq:S.seq});
    result.updates.forEach(({target,values})=>Object.assign(target,values));
    S.task.push(...result.additions);S.seq=result.nextSeq;
    clearYesExceptions(result.updates.map(item=>item.target).concat(result.additions));
    $("csvFeedback").hidden=true;
    setDirty(true);render();
    toast("Bulk upload: "+(result.updates.length+result.additions.length)+" rows updated/added. Use Save Draft to persist.");
  }catch(error){showError(error)}finally{event.target.value=""}
};
if(mode)render();
enforceAssessmentLock();
`
  const styles = `
<style>
html,body{height:100%;letter-spacing:0}main{padding-bottom:82px}.mcard,.builder,.placeholder{border-radius:8px}.bbody.multi-product{grid-template-columns:repeat(5,minmax(0,1fr)) auto}.bbody .f{min-width:0}.foot{flex-wrap:wrap}.bar h1{font-size:30px}.mcard:focus-visible,.btn:focus-visible{outline:2px solid #0073ab;outline-offset:3px}.toast{max-width:calc(100vw - 24px);white-space:normal;overflow-wrap:anywhere}.gfilters .f{min-width:0}.f select,.ctry,.fbtn{max-width:100%}.mbody{min-width:0}.mbody b{overflow-wrap:anywhere}.csv-feedback:not([hidden]){margin:12px 0;padding:12px;border:1px solid #d92d20;border-radius:6px;background:#fff3f2;color:#912018}.csv-feedback button{float:right;border:0;background:transparent;color:inherit;cursor:pointer;font-size:20px}.csv-feedback pre{max-height:200px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;margin:8px 0 0}
.field-help{display:inline-flex;align-items:center;justify-content:center;width:15px;height:15px;margin-left:5px;padding:0;border:1px solid #667085;border-radius:50%;background:#fff;color:#344054;font:600 10px/1 Arial,sans-serif;cursor:help;vertical-align:middle}.field-help:focus-visible{outline:2px solid #0073ab;outline-offset:2px}
.catcountry{display:none;align-items:flex-end;gap:10px;flex-wrap:wrap;margin:10px 0;padding:10px 12px;border:1px solid var(--l);border-radius:8px;background:#fbfcfd}.catcountry.show{display:flex}.catcountry .fbtn{width:260px}.catcountry .btn{height:40px;margin:0 0 19px}.countryStats{display:none;color:#344054}.selectorStats{margin-left:auto;padding:0 12px 19px 24px;grid-template-columns:repeat(4,max-content);gap:8px 22px;align-items:center;font-size:12px}.selectorStats.show{display:grid}.countryStats b{color:#101828}.tabrow{display:flex;align-items:flex-end;margin:0 0 10px;border-bottom:1px solid var(--l)}.ctabs{display:none;gap:4px;min-width:0;overflow:auto}.ctabs.show{display:flex}.ctab{border:0;background:#fff;border-bottom:3px solid transparent;padding:8px 14px;font-weight:700;color:var(--mut);cursor:pointer;white-space:nowrap}.ctab.on{color:var(--b);border-bottom-color:var(--b)}.ctabx{margin-left:8px;border:0;background:transparent;color:#667085;font-weight:800;cursor:pointer;padding:0 2px}.ctabx:hover{color:var(--err)}.countryLocked{display:block;background:var(--ro);color:#667085;padding:8px;min-height:32px}#catGroupNote{margin:0 0 10px;padding:9px 12px;background:#f7f9fb;border:1px solid var(--l);border-radius:7px;color:#475467;font-size:12px}
.picker .all{font-weight:700;border-bottom:1px solid var(--l);border-radius:0;margin-bottom:4px;padding-bottom:7px}
td select:disabled{background:var(--ro);color:#98a2b3;cursor:not-allowed}
.bar{align-items:flex-start}.bar-copy{flex:0 0 auto}.bar-right{display:flex;align-items:center;gap:6px;margin-left:auto}#hostActionsSlot{flex:none}
#csvActions{display:none!important}
@media(max-width:1000px){main{padding:12px 14px 90px}.tiles{grid-template-columns:repeat(3,minmax(0,1fr))}.bbody,.bbody.multi-product{grid-template-columns:repeat(2,minmax(0,1fr))}.ctx .src{margin-left:0}.bar{gap:8px}.bar .spacer{flex-basis:100%}}
@media(max-width:600px){.bar{align-items:flex-start;flex-direction:column}.bar-actions{justify-content:flex-start;width:100%}.method{grid-template-columns:minmax(0,1fr);gap:10px}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.tile{min-width:0;padding:9px}.tile .lbl{overflow-wrap:anywhere}.ctx{gap:8px 14px}.ctx span{overflow-wrap:anywhere;max-width:100%}.gfilters{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.gfilters .f select{width:100%}.selbar{flex-wrap:wrap}.bbody,.bbody.multi-product{grid-template-columns:minmax(0,1fr)}.foot{padding:10px 14px}.lock{overflow-wrap:anywhere}.bar .chip{max-width:100%;overflow-wrap:anywhere}.pager{flex-wrap:wrap}.mcard{padding:12px}.mnum{width:26px;height:26px}.mbody b{font-size:13px}}
</style>`
  return source.replace('</head>', `${styles}</head>`).replace('<\/script></body>', `${integration}<\/script></body>`)
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function respondToFrameDialog(data) {
  const pending = frameDialogRequest
  frameDialogRequest = null
  if (!pending) return
  pending.target.postMessage({ type: 'oa-scope-response', id: pending.id, data }, location.origin)
}

function openDeleteGroup(message) {
  frameDialogRequest = { target: message.target, id: message.id }
  deleteGroupLabel.value = message.payload?.label || 'this group'
  deleteGroupCountries.value = (message.payload?.countries || []).join(', ')
  deleteGroupOpen.value = true
}

function closeDeleteGroup(confirmed) {
  if (!deleteGroupOpen.value && !frameDialogRequest) return
  deleteGroupOpen.value = false
  respondToFrameDialog(Boolean(confirmed))
}

function modeLabel(mode) {
  return mode === 'cat' ? 'Select Complete Catalogue' : 'Add at Task level'
}

function openModeSwitch(message) {
  frameModeSwitchRequest = { target: message.target, id: message.id }
  modeSwitchFrom.value = modeLabel(message.payload?.from)
  modeSwitchTo.value = modeLabel(message.payload?.to)
  modeSwitchOpen.value = true
}

function closeModeSwitch(confirmed) {
  const pending = frameModeSwitchRequest
  frameModeSwitchRequest = null
  modeSwitchOpen.value = false
  if (!pending) return
  pending.target.postMessage({
    type: 'oa-scope-response',
    id: pending.id,
    data: Boolean(confirmed)
  }, location.origin)
}

function openRestoreCatalogue(message) {
  frameRestoreCatalogueRequest = { target: message.target, id: message.id }
  restoreCatalogueGroup.value = message.payload?.label || 'the current country group'
  restoreCatalogueOpen.value = true
}

function closeRestoreCatalogue(confirmed) {
  const pending = frameRestoreCatalogueRequest
  frameRestoreCatalogueRequest = null
  restoreCatalogueOpen.value = false
  if (!pending) return
  pending.target.postMessage({
    type: 'oa-scope-response',
    id: pending.id,
    data: Boolean(confirmed)
  }, location.origin)
}

function closeUnlockReason(confirmed) {
  if (!confirmed) {
    unlockReasonOpen.value = false
    unlockReason.value = ''
    return
  }
  if (!unlockReason.value.trim()) return
  unlockReasonOpen.value = false
  void submitLockAction('unlock', unlockReason.value.trim())
  unlockReason.value = ''
}

function openUnlockReason() {
  if (!leaseCanEdit.value || !assessmentLocked.value || !assessmentLockPermissions.value.unlock || loading.value || saving.value) return
  unlockReason.value = ''
  unlockReasonOpen.value = true
}

async function submitLockAction(action, reason = '') {
  if (!session.canEdit.value || loading.value || saving.value || !assessmentLockPermissions.value[action]) return
  saving.value = true
  error.value = ''
  lockFeedback.value = ''
  try {
    const payload = {
      action,
      revision,
      migration_request_id: assessmentMigrationRequestId.value,
    }
    if (action === 'unlock') payload.reason = reason
    if (action === 'lock' && assessmentLockPermissions.value.edit) payload.state = await getFrameState()
    const { data } = await session.write('post', endpoint.value, payload)
    revision = data.revision
    assessmentLocked.value = Boolean(data.lockedAt)
    assessmentLockedBy.value = data.lockedBy || ''
    migrationManagerEmails.value = data.migrationManagerEmails
    assessmentMigrationRequestId.value = data.migration_request_id || ''
    assessmentLockPermissions.value = data.permissions || { edit: true, lock: true, unlock: false }
    assessmentBlockers.value = data.blockers || []
    dirty.value = false
    documentSource.value = buildDocument(data)
    frameKey.value += 1
  } catch (failure) {
    if (failure.response?.data?.blockers) {
      assessmentBlockers.value = failure.response.data.blockers
      lockFeedback.value = 'Complete the missing information listed in the top-bar reminders before locking.'
    } else {
      error.value = failure.response?.data?.error || failure.message || 'Unable to update the assessment lock.'
    }
  } finally {
    saving.value = false
  }
}

async function getFrameState() {
  return new Promise((resolve, reject) => {
    const frame = scopeFrame.value?.contentWindow
    if (!frame) {
      reject(new Error('Assessment is not ready.'))
      return
    }
    const id = ++frameStateRequestSeq
    const timeout = window.setTimeout(() => {
      window.removeEventListener('message', handler)
      reject(new Error('Unable to read the assessment state.'))
    }, 3000)
    const handler = event => {
      if (event.source !== frame || event.data?.type !== 'oa-state-response' || event.data.id !== id) return
      window.clearTimeout(timeout)
      window.removeEventListener('message', handler)
      resolve(event.data.state)
    }
    window.addEventListener('message', handler)
    frame.postMessage({ type: 'oa-state-request', id }, location.origin)
  })
}

async function loadAssessment() {
  const sequence = ++loadSequence
  loading.value = true
  error.value = ''
  lockFeedback.value = ''
  try {
    const { data } = await axios.get(endpoint.value)
    if (sequence !== loadSequence) return false
    closeDeleteGroup(false)
    closeModeSwitch(false)
    closeRestoreCatalogue(false)
    closeUnlockReason(false)
    revision = data.revision
    assessmentMigrationRequestId.value = data.migration_request_id || ''
    assessmentLocked.value = Boolean(data.lockedAt)
    assessmentLockedBy.value = data.lockedBy || ''
    migrationManagerEmails.value = data.migrationManagerEmails
    assessmentLockPermissions.value = data.permissions || { edit: true, lock: true, unlock: false }
    assessmentBlockers.value = data.blockers || []
    dirty.value = false
    documentSource.value = buildDocument(data)
    frameKey.value += 1
    return true
  } catch (failure) {
    if (sequence === loadSequence) error.value = failure.response?.data?.error || 'Unable to load opportunity assessment.'
    return false
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

async function onMessage(event) {
  if (event.source !== scopeFrame.value?.contentWindow || event.origin !== location.origin) return
  const message = event.data
  if (message?.type === 'oa-scope-dirty') {
    dirty.value = Boolean(message.dirty)
    return
  }
  if (message?.type !== 'oa-scope-request') return
  const target = event.source
  const readOnly = ['fpo-catalogue-refresh', 'back', 'download-xlsx-template', 'parse-xlsx'].includes(message.action)
  if (!readOnly && (!session.canEdit.value || assessmentLocked.value || !assessmentLockPermissions.value.edit || loading.value || saving.value)) {
    target.postMessage({ type: 'oa-scope-response', id: message.id, error: 'Start an edit session before changing the assessment.' }, location.origin)
    return
  }
  if (message.action === 'confirm-delete-catalogue-group') {
    openDeleteGroup({ ...message, target })
    return
  }
  if (message.action === 'confirm-mode-switch') {
    openModeSwitch({ ...message, target })
    return
  }
  if (message.action === 'confirm-restore-catalogue') {
    openRestoreCatalogue({ ...message, target })
    return
  }
  if (!readOnly) saving.value = true
  try {
    let data
    if (message.action === 'save') {
      const response = await session.write('post', endpoint.value, { ...message.payload, revision })
      revision = response.data.revision
      data = response.data
      assessmentBlockers.value = data.blockers || []
      lockFeedback.value = ''
    } else if (message.action === 'fpo-catalogue-request') {
      const response = await session.write('post',
        `/api/migration-dashboard/projects/${route.params.id}/opportunity-assessment/catalogue-requests/`,
        message.payload
      )
      data = response.data
    } else if (message.action === 'fpo-catalogue-refresh') {
      const response = await axios.get(endpoint.value)
      data = { catalogue_requests: response.data.catalogue_requests || [], catalogue_additions: response.data.catalogue_additions || [] }
    } else if (message.action === 'fpo-catalogue-acknowledge') {
      const { request_id, ...payload } = message.payload
      const response = await session.write('post',
        `/api/migration-dashboard/projects/${route.params.id}/opportunity-assessment/catalogue-requests/${request_id}/acknowledge/`,
        payload
      )
      data = response.data
    } else if (message.action === 'download-xlsx-template') {
      const { default: ExcelJS } = await import('exceljs')
      const { buildOpportunityAssessmentWorkbook } = await import('../utils/opportunityAssessmentExcel.js')
      const { workbook, fileType } = await buildOpportunityAssessmentWorkbook(ExcelJS, message.payload)
      const buffer = await workbook.xlsx.writeBuffer()
      const url = URL.createObjectURL(new Blob([buffer], { type: fileType }))
      const link = document.createElement('a')
      link.href = url
      link.download = `OA_Scope_template_${message.payload.migrationId}.xlsx`.replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_')
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      data = true
    } else if (message.action === 'parse-xlsx') {
      const { default: ExcelJS } = await import('exceljs')
      const { readOpportunityAssessmentWorkbook } = await import('../utils/opportunityAssessmentExcel.js')
      data = await readOpportunityAssessmentWorkbook(ExcelJS, message.payload.buffer)
    } else if (message.action === 'back') {
      await router.push(backTo.value)
    } else {
      return
    }
    target.postMessage({ type: 'oa-scope-response', id: message.id, data }, location.origin)
  } catch (failure) {
    target.postMessage({ type: 'oa-scope-response', id: message.id, error: failure.response?.data?.error || failure.message || 'Unable to save. Your changes have been kept.' }, location.origin)
  } finally {
    if (!readOnly) saving.value = false
  }
}

function beforeUnload(event) {
  if (dirty.value || saving.value) {
    event.preventDefault()
    event.returnValue = ''
  }
}

onBeforeRouteLeave(() => !saving.value && (!dirty.value || window.confirm('Discard unsaved assessment changes?')))
onBeforeRouteUpdate((to, from) => to.params.id === from.params.id || (!saving.value && (!dirty.value || window.confirm('Discard unsaved assessment changes?'))))
const session = useArtefactEditSession('opportunity-assessment', {
  reload: loadAssessment,
  dirty: computed(() => dirty.value || Boolean(unlockReason.value.trim())),
  pending: computed(() => saving.value || loading.value),
})
const leaseCanEdit = session.canEdit
const canUseCsvActions = computed(() => leaseCanEdit.value && !assessmentLocked.value && assessmentLockPermissions.value.edit !== false && !loading.value && !saving.value)
function triggerFrameAction(id) {
  scopeFrame.value?.contentDocument?.getElementById(id)?.click()
}
const canSaveDraft = computed(() => dirty.value && leaseCanEdit.value && !assessmentLocked.value
  && assessmentLockPermissions.value.edit && !loading.value && !saving.value)

function saveDraft() {
  if (!canSaveDraft.value) return
  scopeFrame.value?.contentWindow?.postMessage({ type: 'oa-save-draft' }, location.origin)
}

function reloadAssessment() {
  if (loading.value || saving.value || (dirty.value && !window.confirm('Discard unsaved changes?'))) return
  return loadAssessment()
}

function syncFrameSession() {
  scopeFrame.value?.contentWindow?.postMessage({ type: 'oa-edit-session', editable: session.canEdit.value }, location.origin)
}
watch(session.canEdit, syncFrameSession)

// The action row lives in the host page but is kept on the same line as the iframe title and scrolls with it.
const actionRow = ref(null)
const actionRowStyle = ref({ visibility: 'hidden' })
let actionRowObserver = null
let hostRowObserver = null
function positionActionRow() {
  const frameDoc = scopeFrame.value?.contentDocument
  const row = actionRow.value
  const slot = frameDoc?.getElementById('hostActionsSlot')
  const title = frameDoc?.querySelector('.bar h1')
  if (!row || !slot || !title) return
  const buttonHeight = row.querySelector('mc-button')?.getBoundingClientRect().height || 32
  const width = Math.ceil(row.getBoundingClientRect().width)
  if (slot.style.width !== `${width}px`) {
    slot.style.width = `${width}px`
    slot.style.height = `${buttonHeight}px`
  }
  const titleRect = title.getBoundingClientRect()
  const right = slot.parentElement
  const naturalTop = right.getBoundingClientRect().top - (parseFloat(right.style.marginTop) || 0)
  // When the actions wrap below the title, keep them in their own row instead of pulling them over the title.
  const offset = naturalTop >= titleRect.bottom ? 0 : Math.round(titleRect.top + (titleRect.height - buttonHeight) / 2 - naturalTop)
  if (right.style.marginTop !== `${offset}px`) right.style.marginTop = `${offset}px`
  const slotRect = slot.getBoundingClientRect()
  actionRowStyle.value = { left: `${Math.round(slotRect.left)}px`, top: `${Math.round(slotRect.top)}px` }
}
function onFrameLoad() {
  syncFrameSession()
  actionRowObserver?.disconnect()
  const frameWindow = scopeFrame.value?.contentWindow
  if (!frameWindow) return
  frameWindow.addEventListener('scroll', positionActionRow, { passive: true })
  frameWindow.addEventListener('resize', positionActionRow)
  // Elements inside the iframe must be observed with the iframe's own ResizeObserver.
  actionRowObserver = new frameWindow.ResizeObserver(positionActionRow)
  const titleBar = frameWindow.document.querySelector('.bar')
  if (titleBar) actionRowObserver.observe(titleBar)
  actionRowObserver.observe(frameWindow.document.documentElement)
  hostRowObserver?.disconnect()
  hostRowObserver = new ResizeObserver(positionActionRow)
  if (actionRow.value) hostRowObserver.observe(actionRow.value)
  positionActionRow()
}
onMounted(() => {
  window.addEventListener('message', onMessage)
  window.addEventListener('beforeunload', beforeUnload)
})
onBeforeUnmount(() => {
  loadSequence += 1
  actionRowObserver?.disconnect()
  hostRowObserver?.disconnect()
  window.removeEventListener('message', onMessage)
  window.removeEventListener('beforeunload', beforeUnload)
})
watch(() => route.params.id, () => {
  documentSource.value = ''
  assessmentBlockers.value = []
  void loadAssessment().catch(() => {})
}, { immediate: true })
</script>

<style scoped>
.oa-page { position: relative; display: flex; flex: 1; flex-direction: column; min-height: 0; background: #fff; }
.oa-frame-wrap { position: relative; flex: 1; min-height: 0; display: flex; overflow: hidden; }
.oa-session-row { position: absolute; z-index: 2; flex-wrap: nowrap; white-space: nowrap; }
.oa-unsaved { color: #915100; font-size: 12px; }
.oa-frame { flex: 1; width: 100%; min-height: 0; border: 0; }
.oa-dialog-label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; font-weight: 600; }
.oa-dialog-label textarea { border: 1px solid #cbd5df; border-radius: 6px; font: inherit; padding: 10px; resize: vertical; }
.oa-status { padding: 10px 24px; background: #e1effa; color: #005a87; font-size: 13px; }
.oa-error { padding: 20px 24px; color: #b42318; }
.oa-error button { margin-right: 16px; padding: 6px 12px; cursor: pointer; }
.oa-dialog-copy { margin: 0 0 16px; color: #475467; line-height: 1.5; }
.oa-dialog-actions { display: flex; justify-content: flex-end; gap: 8px; }
</style>