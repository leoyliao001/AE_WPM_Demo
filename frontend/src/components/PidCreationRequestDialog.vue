<template>
  <dialog ref="dialog" :class="{ 'fte-dialog': step === 1 }" aria-labelledby="pid-request-title" @cancel.prevent="$emit('close')">
    <header>
      <div>
        <h2 id="pid-request-title">PID Creation Request</h2>
        <p>{{ row.id }} · {{ row.title }} · {{ site }}</p>
        <p>Request Number: <strong>{{ record.request || 'Generated on submission' }}</strong></p>
      </div>
      <mc-button appearance="neutral" variant="plain" label="Close" :disabled="busy" @click="$emit('close')" />
    </header>

    <nav aria-label="PID request steps">
      <ol class="steps">
        <li v-for="(label, index) in steps" :key="label">
          <button type="button" :aria-current="step === index ? 'step' : undefined"
            :disabled="busy" @click="go(index)">
            <span aria-hidden="true">{{ index + 1 }}</span>{{ label }}
          </button>
        </li>
      </ol>
    </nav>

    <p v-if="!viewOnly && leaseError" role="alert">{{ leaseError }}</p>
    <p v-else-if="!viewOnly && remaining > 0" class="lease-time" role="status">
      Editing · {{ Math.floor(remaining / 60) }}:{{ String(remaining % 60).padStart(2, '0') }} remaining
    </p>
    <form ref="form" novalidate @submit.prevent="advance">
      <fieldset :disabled="readOnly" @input="markDirty" @change="markDirty">
        <div v-if="step === 0" class="fields">
          <template v-for="field in organisation" :key="field.key">
            <mc-select v-if="field.options && !viewOnly"
              :name="field.key" :label="field.label + (field.required ? ' *' : '')"
              :placeholder="field.search ? 'Select standard customer' : 'Select'" fit="medium"
              width="full-width" :listsearch="Boolean(field.search)"
              :listsearchplaceholder="field.search ? 'Search customers' : undefined" optionsheight="260px"
              :value.prop="details[field.key]" :disabled="readOnly" :invalid="issue?.key === field.key"
              :errormessage="issue?.key === field.key ? issue.message : undefined"
              @input.stop @change.stop @optionselected="selectChoice(field.key, $event)">
              <mc-option v-for="option in field.options" :key="option" :value="option">{{ option }}</mc-option>
            </mc-select>
            <mc-typeahead v-else-if="field.key === 'unit' && !viewOnly" name="unit"
              label="Organisation Level Unit 3 *" placeholder="Select or enter a unit" fit="medium" width="full-width"
              :data.prop="unitOptions" :value.prop="details.unit" :disabled="readOnly" :maxlength="field.max"
              :minchars="0" :showlistonfocus="unitOptions.length > 0" :invalid="issue?.key === 'unit'"
              :errormessage="issue?.key === 'unit' ? issue.message : undefined"
              @input.stop="setChoice('unit', $event.currentTarget.value)" @change.stop
              @optionselected="selectChoice('unit', $event)" />
            <label v-else :class="{ wide: field.multiline }">
              {{ field.label }}{{ field.required ? ' *' : '' }}
              <textarea v-if="field.multiline" v-model.trim="details[field.key]" rows="2" :maxlength="field.max" />
              <input v-else v-model.trim="details[field.key]" :name="field.key" :type="field.type || 'text'"
                :required="field.required && !field.locked" :aria-invalid="issue?.key === field.key || undefined"
                :maxlength="field.max" :readonly="field.locked">
            </label>
          </template>
        </div>
        <template v-else-if="step === 1">
          <div class="fte-toolbar">
            <p class="fte-note">
              <strong>{{ positions.length }} / {{ levels.length }} approved FTE · {{ site }}</strong><br>
              All fields are required. Rows and Job Levels come from the locked Scope Statement.
            </p>
            <mc-button v-if="!viewOnly" appearance="neutral" variant="outlined" fit="small" label="Add FTE Row" disabled />
          </div>
          <div class="positions" role="region" aria-label="FTE details table" tabindex="0">
            <table>
              <thead>
                <tr>
                  <th scope="col">FTE #</th>
                  <th v-for="column in columns" :key="column.key" :class="column.key" scope="col"
                    :title="column.heading ? column.label : undefined">
                    {{ column.heading || column.label }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(position, index) in positions" :key="index">
                  <th scope="row">{{ index + 1 }}</th>
                  <td v-for="column in columns" :key="column.key">
                    <strong v-if="column.key === 'jobLevel'">{{ position.jobLevel }}</strong>
                    <mc-select v-else-if="column.key === 'country' && !viewOnly"
                      :name="`fte-${index}-country`" :label="`FTE ${index + 1}: Country`" hiddenlabel fit="small"
                      width="full-width" placeholder="Select country" listsearch listsearchplaceholder="Search countries"
                      optionswidth="240px" optionsheight="240px"
                      :data.prop="countryOptionsByRow[index]" :value.prop="position.country"
                      :disabled="readOnly" :invalid="issue?.key === `fte-${index}-country`"
                      @input.stop @change.stop @optionselected="selectCountry(position, $event)" />
                    <input v-else-if="column.key === 'pidNumber'" v-model.trim="numbers[index]"
                      required :name="`fte-${index}-${column.key}`" :aria-invalid="issue?.key === `fte-${index}-${column.key}` || undefined"
                      maxlength="100" :aria-label="`FTE ${index + 1}: ${column.label}`">
                    <input v-else v-model.trim="position[column.key]" :type="column.type || 'text'"
                      required :name="`fte-${index}-${column.key}`" :aria-invalid="issue?.key === `fte-${index}-${column.key}` || undefined"
                      maxlength="255" :aria-label="`FTE ${index + 1}: ${column.label}`">
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
        <template v-else>
          <dl class="summary">
            <div v-for="(value, label) in summary" :key="label"><dt>{{ label }}</dt><dd>{{ value || '—' }}</dd></div>
          </dl>
          <p v-if="!viewOnly">Submitting generates a request number in WPM Pulse. It does not submit to RTM.</p>
          <p v-if="!viewOnly && !canSubmit">Complete final approval before submitting. You can save a draft now.</p>
        </template>
      </fieldset>
      <mc-notification v-if="issue || error" appearance="error" :body="issue?.message || error" role="alert" />
      <mc-notification v-else-if="notice" appearance="success" :body="notice" role="status" />
      <footer>
        <mc-button v-if="step > 0" appearance="neutral" variant="outlined" label="Previous" :disabled="busy" @click="go(step - 1)" />
        <div class="actions">
          <mc-button v-if="!viewOnly" appearance="neutral" variant="outlined" label="Save Draft"
            :disabled="readOnly" @click="save('request_draft')" />
          <mc-button v-if="!viewOnly || step < 2" appearance="primary" :label="step === 2 ? 'Submit Request' : 'Next'"
            :disabled="viewOnly ? busy : readOnly || (step === 2 && !canSubmit)" @click="advance" />
        </div>
      </footer>
    </form>
  </dialog>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { getCountriesForAreas } from '../data/areaCountryMapping'
import { loadIntakeOptions } from '../data/intakeOptions'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-select'
import '@maersk-global/mds-components-core/mc-typeahead'

const props = defineProps({
  row: { type: Object, required: true },
  site: { type: String, required: true },
  levels: { type: Array, required: true },
  record: { type: Object, default: () => ({}) },
  busy: Boolean, readOnly: Boolean, viewOnly: Boolean, canSubmit: Boolean,
  remaining: Number, leaseError: String, error: String, notice: String,
})
const emit = defineEmits(['close', 'dirty', 'save'])
const dialog = ref(null)
const form = ref(null)
const issue = ref(null)
const steps = ['Organisation Details', 'FTE Details', 'Review & Submit']
const step = ref(props.viewOnly ? 2 : 0)
const units = {
  'Damco L&S Regions': ['Damco L&S Regions'], 'Maersk Line': ['Agencies', 'HQ', 'LOC/OpsCom'],
  'Damco L&S HQ': ['Damco L&S HQ'], MLL: ['MLL'], 'MCC HQ': ['MCC HQ'], Global: ['1'],
}
const customers = Object.keys(units)
const yesNo = ['Yes', 'No']
const organisation = [
  { key: 'project', label: 'Project Name', max: 255 },
  { key: 'customer', label: 'Standard Customer', options: customers, search: true },
  { key: 'unit', label: 'Organisation Level Unit 3', max: 150 },
  { key: 'function', label: 'Function', max: 255 },
  { key: 'product', label: 'Product', max: 500 },
  { key: 'area', label: 'Area', max: 500 },
  { key: 'site', label: 'Offshore to GSC', locked: true },
  { key: 'fte', label: 'Number of FTEs needed at GSC', locked: true },
  { key: 'migrationType', label: 'Migration Type', locked: true },
  { key: 'subProcess', label: 'Sub Process to be offshored', max: 255 },
  { key: 'activity', label: 'Activity to be offshored', max: 255 },
  { key: 'manager', label: 'Manager [JL6 equivalent]', max: 255 },
  { key: 'releaseDate', label: 'Expected date of release', type: 'date' },
  { key: 'nature', label: 'Nature of Business', options: ['Permanent', 'Temporary'] },
  { key: 'budgeted', label: 'Budgeted', options: yesNo },
  { key: 'confidential', label: 'Is Confidential', options: yesNo },
  { key: 'comments', label: 'Additional Comments', max: 2000, multiline: true },
].map(field => ({ ...field, required: field.key !== 'comments' }))
const columns = [
  { key: 'country', label: 'Country' }, { key: 'jobRole', label: 'Job Role' }, { key: 'jobLevel', label: 'Job Level' },
  { key: 'businessUnit', label: 'Business Unit' }, { key: 'hireDate', label: 'Earliest Hire Date', type: 'date' },
  { key: 'l1Manager', label: 'L1 Manager Name' }, { key: 'workerType', label: 'Worker Type' },
  { key: 'costCenter', label: 'Cost Center' }, { key: 'company', label: 'Company Name' },
  { key: 'postingTitle', label: 'Job Posting Title' }, { key: 'jobProfile', label: 'Job Profile' },
  { key: 'frontlinePid', label: 'Frontline PID to be Released', heading: 'Frontline PID' },
  { key: 'pidNumber', label: 'New GSC PID' },
]
const defaults = {
  project: props.row.title, function: props.row.functionName, product: props.row.product,
  area: props.row.area, migrationType: props.row.type,
  nature: props.viewOnly ? '' : 'Permanent', budgeted: props.viewOnly ? '' : props.row.beyondBudget ? 'No' : 'Yes',
}
const details = ref({
  ...Object.fromEntries(organisation.map(({ key }) => [key, props.record[key] ?? defaults[key] ?? ''])),
  customer: props.viewOnly || customers.includes(props.record.customer) ? props.record.customer ?? '' : '',
  product: props.record.products?.join(', ') ?? defaults.product ?? '',
  area: props.record.areas?.join(', ') ?? defaults.area ?? '',
  migrationType: (props.viewOnly ? props.record.migrationType ?? defaults.migrationType : defaults.migrationType) ?? '',
  site: props.site, fte: props.levels.length,
})
const unitOptions = computed(() => (units[details.value.customer] || []).map(unit => ({ label: unit, value: unit })))
const positions = ref(props.levels.map((jobLevel, index) => ({
  ...Object.fromEntries(columns.filter(({ key }) => key !== 'pidNumber')
    .map(({ key }) => [key, props.record.fteDetails?.[index]?.[key] ?? ''])),
  jobLevel,
})))
const numbers = ref(props.levels.map((_, index) => props.record.numbers?.[index] || ''))
const countryOptions = computed(() => {
  const mapped = getCountriesForAreas(props.row.areas || [])
  return [...new Set([...mapped, ...(props.row.countries || [])])].sort()
    .map(country => ({ label: country, value: country }))
})
const countryOptionsByRow = computed(() => positions.value.map(({ country }) =>
  country && !countryOptions.value.some(option => option.value === country)
    ? [...countryOptions.value, { label: country, value: country }]
    : countryOptions.value
))
const summary = computed(() => ({
  Project: details.value.project, 'Standard Customer': details.value.customer,
  'Organisation Level Unit 3': details.value.unit, Function: details.value.function,
  Product: details.value.product, Area: details.value.area, 'GSC Site': props.site,
  'Approved FTE': props.levels.length, 'FTE Rows': positions.value.length,
  Status: props.viewOnly ? 'Submitted' : 'Draft',
}))

onMounted(async () => {
  try {
    await loadIntakeOptions({ force: true })
  } catch (requestError) {
    issue.value = { step: 0, message: requestError.message || 'Unable to load Intake country choices.' }
  }
  dialog.value.showModal()
})
onBeforeUnmount(() => dialog.value.close())

function selectChoice(key, event) {
  setChoice(key, event.detail?.value ?? event.currentTarget.value)
}

function selectCountry(position, event) {
  const country = event.detail?.value ?? event.currentTarget.value
  if (props.readOnly || position.country === country) return
  position.country = country
  markDirty()
}

function setChoice(key, value) {
  if (props.readOnly || details.value[key] === value) return
  details.value[key] = value
  if (key === 'customer') details.value.unit = ''
  markDirty()
}

function markDirty() {
  issue.value = null
  emit('dirty')
}

function firstIssue(target) {
  const missing = organisation.find(field => field.required && !String(details.value[field.key] ?? '').trim())
  if (missing) {
    const message = missing.locked ? `${missing.label} is missing from the project.`
      : `Complete ${missing.label} in Organisation Details.`
    return { step: 0, key: missing.key, message }
  }
  if (target < 2) return null
  const seen = new Set()
  for (const [index, position] of positions.value.entries()) {
    for (const { key, label } of columns) {
      const value = key === 'pidNumber' ? numbers.value[index] : position[key]
      if (!String(value ?? '').trim()) {
        return { step: 1, key: `fte-${index}-${key}`, message: `FTE ${index + 1}: complete ${label}.` }
      }
    }
    const pid = numbers.value[index].trim().toLowerCase()
    if (seen.has(pid)) {
      return { step: 1, key: `fte-${index}-pidNumber`, message: `FTE ${index + 1}: use a different New GSC PID.` }
    }
    seen.add(pid)
  }
  return null
}

function validateProgress(target) {
  issue.value = firstIssue(target)
  if (!issue.value) return true
  const { step: invalidStep, key } = issue.value
  step.value = invalidStep
  nextTick(() => form.value?.querySelector(`[name="${key}"]`)?.focus())
  return false
}

function go(index) {
  if (props.busy) return
  if (!props.viewOnly && index > step.value && (props.readOnly || !validateProgress(index))) return
  issue.value = null
  step.value = index
}

function advance() {
  if (step.value < 2) go(step.value + 1)
  else if (!props.viewOnly && props.canSubmit) save('request')
}

function save(action) {
  if (props.readOnly || (action === 'request' && !props.canSubmit)) return
  if (action === 'request' && !validateProgress(2)) return
  issue.value = null
  const { fte, migrationType, ...request } = details.value
  emit('save', action, { ...request, unit: request.unit.trim(), fteDetails: positions.value, numbers: numbers.value })
}
</script>

<style scoped>
dialog {
  box-sizing: border-box; width: min(1120px, 94vw); max-height: 92vh; padding: 24px;
  border: 0; border-radius: 12px; color: #141414; background: white; font: 14px/20px 'Maersk Text', Arial, sans-serif;
}
dialog::backdrop { background: #00243daa; }
dialog.fte-dialog { width: min(1560px, 97vw); max-width: 97vw; max-height: 96vh; padding: 18px; }
header, footer, .actions { display: flex; align-items: flex-start; gap: 12px; }
header, footer { justify-content: space-between; }
footer { align-items: center; margin-top: 20px; }
.actions { margin-left: auto; }
h2 { font: 600 26px/32px 'Maersk Headline', Arial, sans-serif; margin: 0 0 6px; }
p { margin: 4px 0; color: #545454; }
.lease-time { font-size: 13px; }
.steps { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0; padding: 0; border-bottom: 1px solid #dce1e5; list-style: none; }
.steps button { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 4px 12px; background: white; border: 0; border-bottom: 3px solid transparent; font: inherit; color: #545454; cursor: pointer; }
.steps button[aria-current] { border-color: #0073ab; color: #005487; font-weight: 700; }
.steps button span { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; background: #e6f5fb; color: #005487; }
fieldset { margin: 12px 0 0; border: 0; padding: 0; min-width: 0; }
.fields, .summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px 16px; }
.wide { grid-column: 1 / -1; }
label, dt { font-weight: 600; }
input, textarea {
  display: block; box-sizing: border-box; width: 100%; min-height: 36px; margin-top: 4px;
  padding: 6px 10px; border: 1px solid #aeb8bf; border-radius: 4px; background: white; color: #141414; font: inherit; font-weight: 400;
}
input[readonly], fieldset:disabled :is(input, textarea) { opacity: 1; background: #f2f4f5; color: #41474d; }
:is(input, textarea, select, .positions, .steps button):focus-visible { outline: 3px solid #b5e0f5; outline-offset: 1px; }
.summary { margin: 0 0 16px; padding: 16px; background: #f4f9fc; border-radius: 6px; }
dd { margin: 4px 0 0; overflow-wrap: anywhere; }
.fte-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
.fte-note { margin: 0; }
.positions { max-height: 55vh; overflow: auto; border: 1px solid #dce1e5; border-radius: 6px; }
table { width: 100%; min-width: 1160px; table-layout: fixed; border-collapse: separate; border-spacing: 0; text-align: left; font-size: 13px; line-height: 17px; }
th, td { padding: 4px; border-bottom: 1px solid #dce1e5; }
thead th:first-child { width: 44px; text-align: center; white-space: nowrap; }
thead .country { width: 130px; }
thead .jobLevel { width: 64px; }
thead .hireDate { width: 112px; }
thead th {
  position: sticky; top: 0; z-index: 1; vertical-align: top; padding: 8px 6px;
  background: #edf5f9; color: #264c61; font-weight: 600; text-wrap: balance;
}
tbody th { background: #f7f8f9; text-align: center; }
td input { min-width: 0; min-height: 32px; margin: 0; padding: 4px; }
mc-notification { margin-top: 12px; }
@media (max-width: 800px) { .fields, .summary { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
