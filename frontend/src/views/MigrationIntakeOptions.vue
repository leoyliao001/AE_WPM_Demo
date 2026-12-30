<template>
  <PageShell
    title="Migration Intake Options"
    subtitle="Update the words people see on Migration Intake forms."
    tag="Super Admin"
    back-label="Back to Project Attributes"
    back-link-to-topbar
    full-width
  >
    <mc-notification
      v-if="error"
      appearance="error"
      fit="medium"
      heading="Unable to save these choices"
      :body="error"
    />
    <mc-notification
      v-if="success"
      appearance="success"
      fit="medium"
      heading="Choices updated"
      :body="success"
    />

    <section class="options-workspace" aria-label="Migration Intake choice editor">
      <nav class="group-tabs" aria-label="Choice groups">
        <button
          v-for="group in groups"
          :key="group.id"
          type="button"
          :aria-current="activeGroup === group.id ? 'page' : undefined"
          :class="{ 'is-active': activeGroup === group.id }"
          @click="activeGroup = group.id"
        >{{ group.label }}</button>
      </nav>

      <p class="editor-note">
        Enter the text exactly as it should appear in forms. Removing a choice and saving deactivates it for new forms;
        saved project values are not changed.
      </p>

      <p v-if="loading" class="options-state" role="status">Loading choices…</p>
      <p v-else-if="error && !allRows.length" class="options-state" role="alert">
        Choices could not be loaded. Reload before making changes.
      </p>
      <template v-else>
        <section v-if="activeGroup === 'geography'" class="choice-group" aria-labelledby="geography-title">
          <header class="group-heading">
            <div>
              <h2 id="geography-title">Regions, areas and countries</h2>
              <p>Each area keeps its countries and default locations together.</p>
            </div>
            <button type="button" class="add-button" :disabled="saving" @click="addRegion">Add region</button>
          </header>

          <details v-for="region in geography" :key="entryKey(region)" class="region-card">
            <summary>{{ region.text || 'New region' }}</summary>
            <div class="region-content">
              <div class="entry-heading">
                <label class="text-field">
                  Region
                  <input v-model.trim="region.text" maxlength="255" placeholder="Enter region" />
                </label>
                <button type="button" class="remove-button" :disabled="saving" @click="removeEntry(geography, region)">
                  Remove region and its choices
                </button>
              </div>

              <div class="child-heading">
                <h3>Areas</h3>
                <button type="button" class="add-button" :disabled="saving" @click="addArea(region)">Add area</button>
              </div>

              <details v-for="area in region.areas" :key="entryKey(area)" class="area-card">
                <summary>{{ area.text || 'New area' }}</summary>
                <div class="area-content">
                  <div class="entry-heading">
                    <label class="text-field">
                      Area
                      <input v-model.trim="area.text" maxlength="255" placeholder="Enter area" />
                    </label>
                    <button type="button" class="remove-button" :disabled="saving" @click="removeEntry(region.areas, area)">
                      Remove area and its choices
                    </button>
                  </div>

                  <div class="related-lists">
                    <fieldset class="text-list">
                      <legend>Countries</legend>
                      <div v-for="(country, index) in area.countries" :key="entryKey(country)" class="choice-row">
                        <input
                          v-model.trim="country.text"
                          maxlength="255"
                          :aria-label="`Country ${index + 1}`"
                          placeholder="Enter country"
                        />
                        <button type="button" class="remove-button" :disabled="saving" @click="removeEntry(area.countries, country)">Remove</button>
                      </div>
                      <button type="button" class="add-button" :disabled="saving" @click="addChoice(area.countries, 'country')">Add country</button>
                    </fieldset>

                    <fieldset class="text-list">
                      <legend>Default locations</legend>
                      <div v-for="(site, index) in area.sites" :key="entryKey(site)" class="choice-row">
                        <input
                          v-model.trim="site.text"
                          maxlength="255"
                          :aria-label="`Default location ${index + 1}`"
                          placeholder="Enter location"
                        />
                        <button type="button" class="remove-button" :disabled="saving" @click="removeEntry(area.sites, site)">Remove</button>
                      </div>
                      <button type="button" class="add-button" :disabled="saving" @click="addChoice(area.sites, 'default_site')">Add location</button>
                    </fieldset>
                  </div>
                </div>
              </details>
            </div>
          </details>

          <p v-if="!geography.length" class="empty-state">No regions yet. Add one to start building the location choices.</p>
          <footer class="save-row">
            <mc-button appearance="primary" variant="filled" fit="medium" :label="saveLabel('geography')" :disabled="!canSaveGeography" @click="saveGroup('geography')" />
          </footer>
        </section>

        <section v-else-if="activeGroup === 'functions'" class="choice-group" aria-labelledby="functions-title">
          <header class="group-heading">
            <div>
              <h2 id="functions-title">Functions and products</h2>
              <p>Products stay linked to their function. Save the list together.</p>
            </div>
            <button type="button" class="add-button" :disabled="saving" @click="addFunction">Add function</button>
          </header>

          <details v-for="item in functionGroups" :key="entryKey(item)" class="region-card">
            <summary>{{ item.text || 'New function' }}</summary>
            <div class="region-content">
              <div class="entry-heading">
                <label class="text-field">
                  Function
                  <input v-model.trim="item.text" maxlength="255" placeholder="Enter function" />
                </label>
                <button type="button" class="remove-button" :disabled="saving" @click="removeEntry(functionGroups, item)">
                  Remove function and its products
                </button>
              </div>
              <fieldset class="text-list">
                <legend>Products</legend>
                <div v-for="(product, index) in item.products" :key="entryKey(product)" class="choice-row">
                  <input
                    v-model.trim="product.text"
                    maxlength="255"
                    :aria-label="`Product ${index + 1}`"
                    placeholder="Enter product"
                  />
                  <button type="button" class="remove-button" :disabled="saving" @click="removeEntry(item.products, product)">Remove</button>
                </div>
                <button type="button" class="add-button" :disabled="saving" @click="addChoice(item.products, 'product')">Add product</button>
              </fieldset>
            </div>
          </details>

          <p v-if="!functionGroups.length" class="empty-state">No functions yet. Add one to start building the product choices.</p>
          <footer class="save-row">
            <mc-button appearance="primary" variant="filled" fit="medium" :label="saveLabel('functions')" :disabled="!canSaveFunctions" @click="saveGroup('functions')" />
          </footer>
        </section>

        <section v-else class="choice-group" aria-labelledby="independent-title">
          <header class="group-heading">
            <div>
              <h2 id="independent-title">Other choices</h2>
              <p>These lists are independent of each other.</p>
            </div>
          </header>

          <div class="independent-grid">
            <fieldset v-for="list in independentLists" :key="list.category" class="text-list">
              <legend>{{ list.label }}</legend>
              <div v-for="(item, index) in independent[list.category]" :key="entryKey(item)" class="choice-row">
                <input
                  v-model.trim="item.text"
                  maxlength="255"
                  :aria-label="`${list.label} ${index + 1}`"
                  :placeholder="`Enter ${list.singular}`"
                />
                <button type="button" class="remove-button" :disabled="saving" @click="removeEntry(independent[list.category], item)">Remove</button>
              </div>
              <button type="button" class="add-button" :disabled="saving" @click="addChoice(independent[list.category], list.category)">Add {{ list.singular }}</button>
            </fieldset>
          </div>

          <footer class="save-row">
            <mc-button appearance="primary" variant="filled" fit="medium" :label="saveLabel('independent')" :disabled="!canSaveIndependent" @click="saveGroup('independent')" />
          </footer>
        </section>
      </template>

      <button v-if="error && !loading" type="button" class="reload-button" :disabled="saving" @click="loadRows">
        Reload choices
      </button>
    </section>
  </PageShell>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import { loadIntakeOptions } from '../data/intakeOptions'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-notification'

const API_URL = '/api/migration-intake/options/admin/'
const GROUP_CATEGORIES = {
  geography: ['region', 'area', 'country', 'default_site'],
  functions: ['function', 'product'],
  independent: ['migration_type', 'program', 'custom_site', 'language']
}
const groups = [
  { id: 'geography', label: 'Regions and locations' },
  { id: 'functions', label: 'Functions and products' },
  { id: 'independent', label: 'Other choices' }
]
const independentLists = [
  { category: 'migration_type', label: 'Migration types', singular: 'migration type' },
  { category: 'program', label: 'Programs', singular: 'program' },
  { category: 'custom_site', label: 'Custom locations', singular: 'location' },
  { category: 'language', label: 'Languages', singular: 'language' }
]
const allRows = ref([])
const geography = ref([])
const functionGroups = ref([])
const independent = reactive({
  migration_type: [],
  program: [],
  custom_site: [],
  language: []
})
const activeGroup = ref('geography')
const loading = ref(true)
const saving = ref(false)
const savingGroup = ref('')
const error = ref('')
const success = ref('')

function rowToChoice(row) {
  return {
    id: row.id,
    revision: row.revision,
    category: row.category,
    value: row.value,
    text: row.category === 'migration_type' ? row.label : row.value
  }
}

function newChoice(category) {
  return { id: null, revision: 0, category, value: '', text: '' }
}

function entryKey(item) {
  return item.id ?? item
}

function choicesFor(category, parentValue) {
  return allRows.value
    .filter((row) => row.category === category && row.parentValue === parentValue && row.isActive)
    .map(rowToChoice)
}

function replaceList(target, values) {
  target.splice(0, target.length, ...values)
}

async function loadRows() {
  loading.value = true
  error.value = ''
  success.value = ''
  try {
    const { data } = await axios.get(API_URL)
    allRows.value = data.rows
    const regions = data.rows.filter((row) => row.category === 'region' && row.isActive)
    geography.value = regions.map((row) => {
      const region = rowToChoice(row)
      region.areas = choicesFor('area', row.value).map((area) => ({
        ...area,
        countries: choicesFor('country', area.value),
        sites: choicesFor('default_site', area.value)
      }))
      return region
    })
    functionGroups.value = data.rows
      .filter((row) => row.category === 'function' && row.isActive)
      .map((row) => ({
        ...rowToChoice(row),
        products: choicesFor('product', row.value)
      }))
    for (const list of independentLists) {
      replaceList(
        independent[list.category],
        data.rows
          .filter((row) => row.category === list.category && row.isActive)
          .map(rowToChoice)
      )
    }
  } catch (requestError) {
    error.value = requestError?.response?.data?.error || requestError.message || 'Unable to load Intake choices.'
  } finally {
    loading.value = false
  }
}

function addChoice(list, category) {
  list.push(newChoice(category))
  error.value = ''
  success.value = ''
}

function addRegion() {
  geography.value.push({ ...newChoice('region'), areas: [] })
  error.value = ''
  success.value = ''
}

function addArea(region) {
  region.areas.push({
    ...newChoice('area'),
    countries: [],
    sites: []
  })
  error.value = ''
  success.value = ''
}

function addFunction() {
  functionGroups.value.push({ ...newChoice('function'), products: [] })
  error.value = ''
  success.value = ''
}

function removeEntry(list, item) {
  const index = list.indexOf(item)
  if (index >= 0) list.splice(index, 1)
  error.value = ''
  success.value = ''
}

function flattenGeography() {
  const options = []
  for (const region of geography.value) {
    options.push({ ...region, category: 'region', parentValue: '' })
    for (const area of region.areas) {
      options.push({ ...area, category: 'area', parentValue: region.text })
      for (const country of area.countries) {
        options.push({ ...country, category: 'country', parentValue: area.text })
      }
      for (const site of area.sites) {
        options.push({ ...site, category: 'default_site', parentValue: area.text })
      }
    }
  }
  return options
}

function flattenFunctions() {
  const options = []
  for (const item of functionGroups.value) {
    options.push({ ...item, category: 'function', parentValue: '' })
    for (const product of item.products) {
      options.push({ ...product, category: 'product', parentValue: item.text })
    }
  }
  return options
}

function flattenIndependent() {
  return independentLists.flatMap(({ category }) =>
    independent[category].map((item) => ({ ...item, category, parentValue: '' }))
  )
}

function hasBlankText(items) {
  return items.some((item) => !item.text?.trim())
}

const canSaveGeography = computed(() => !saving.value && !hasBlankText(flattenGeography()))
const canSaveFunctions = computed(() => !saving.value && !hasBlankText(flattenFunctions()))
const canSaveIndependent = computed(() => !saving.value && !hasBlankText(flattenIndependent()))

function saveLabel(group) {
  return savingGroup.value === group ? 'Saving…' : 'Save these choices'
}

async function saveGroup(group) {
  const options = group === 'geography'
    ? flattenGeography()
    : group === 'functions'
      ? flattenFunctions()
      : flattenIndependent()
  if (hasBlankText(options)) {
    error.value = 'Fill in each text entry or remove the empty row before saving.'
    return
  }

  error.value = ''
  success.value = ''
  saving.value = true
  savingGroup.value = group
  try {
    await axios.post(API_URL, {
      action: 'save_group',
      group,
      knownRows: allRows.value
        .filter((row) => GROUP_CATEGORIES[group].includes(row.category))
        .map(({ id, revision }) => ({ id, revision })),
      options: options.map(({ id, revision, category, text, parentValue }) => ({
        id,
        revision,
        category,
        text,
        parentValue
      }))
    })
    await loadRows()
    await loadIntakeOptions({ force: true })
    success.value = 'The related choices were saved together. Existing project values were left unchanged.'
  } catch (requestError) {
    error.value = requestError?.response?.data?.error || requestError.message || 'Unable to save these choices.'
  } finally {
    saving.value = false
    savingGroup.value = ''
  }
}

onMounted(loadRows)
</script>

<style scoped>
.options-workspace { display: grid; gap: 1.15rem; padding: 1.25rem; background: #fff; border: 1px solid #d5dce2; border-radius: .75rem; }
.group-tabs { display: flex; flex-wrap: wrap; gap: .5rem; border-bottom: 1px solid #d5dce2; }
.group-tabs button { padding: .7rem .95rem; border: 0; border-bottom: 3px solid transparent; background: transparent; color: #33434e; font: inherit; cursor: pointer; }
.group-tabs button.is-active { border-bottom-color: #0077b8; color: #005b8c; font-weight: 700; }
.group-tabs button:focus-visible, .add-button:focus-visible, .remove-button:focus-visible, .reload-button:focus-visible { outline: 3px solid #63b3e8; outline-offset: 2px; }
.editor-note, .group-heading p { margin: 0; color: #52616b; }
.choice-group { display: grid; gap: 1rem; }
.group-heading, .entry-heading, .child-heading { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; }
.group-heading h2, .child-heading h3 { margin: 0; color: #172b3a; }
.group-heading p { margin-top: .3rem; }
.region-card, .area-card { border: 1px solid #d5dce2; border-radius: .6rem; background: #fff; }
.region-card > summary, .area-card > summary { padding: .85rem 1rem; color: #172b3a; font-weight: 700; cursor: pointer; }
.region-card[open] > summary, .area-card[open] > summary { border-bottom: 1px solid #e0e5e8; background: #f7f9fa; }
.region-content, .area-content { display: grid; gap: 1rem; padding: 1rem; }
.area-card { margin-left: .5rem; }
.text-field { display: grid; flex: 1; gap: .35rem; max-width: 34rem; color: #33434e; font-weight: 600; }
.text-field input, .choice-row input { min-height: 2.5rem; padding: .45rem .6rem; border: 1px solid #aeb9c1; border-radius: .35rem; font: inherit; background: #fff; }
.related-lists, .independent-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
.text-list { display: grid; align-content: start; gap: .65rem; min-width: 0; margin: 0; padding: 1rem; border: 1px solid #d5dce2; border-radius: .55rem; }
.text-list legend { padding: 0 .35rem; color: #263b47; font-weight: 700; }
.choice-row { display: flex; align-items: center; gap: .5rem; }
.choice-row input { flex: 1; min-width: 0; }
.add-button, .remove-button, .reload-button { padding: .45rem .7rem; border: 1px solid #aeb9c1; border-radius: .35rem; background: #fff; color: #005b8c; font: inherit; cursor: pointer; }
.add-button { border-color: #8abbd4; }
.remove-button { color: #9c2b23; white-space: nowrap; }
.add-button:disabled, .remove-button:disabled, .reload-button:disabled { opacity: .55; cursor: not-allowed; }
.save-row { display: flex; justify-content: flex-end; padding-top: .4rem; }
.empty-state, .options-state { padding: 1.25rem; color: #667780; text-align: center; }
.reload-button { justify-self: start; }
@media (max-width: 800px) { .related-lists, .independent-grid { grid-template-columns: 1fr; } }
@media (max-width: 600px) { .group-heading, .entry-heading, .child-heading { align-items: stretch; flex-direction: column; } .area-card { margin-left: 0; } }
</style>
