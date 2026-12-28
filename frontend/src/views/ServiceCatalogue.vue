<template>
  <div class="sc-page">
    <div class="sc-page-inner">
      <header class="sc-toolbar">
        <div class="toolbar-left">
          <router-link class="back-link" to="/project-attributes">
            <mc-button
              appearance="neutral"
              variant="plain"
              fit="small"
              label="Back"
              icon="mi-arrow-left"
            />
          </router-link>
          <mc-tag appearance="info" fit="small" label="Service Catalogue" />
          <h1 class="page-title">Service Catalogue</h1>
          <span v-if="hotReady" class="meta-pill">{{ rowCount }} rows</span>
          <button
            type="button"
            class="meta-pill meta-pill--help"
            @click="helpDialogOpen = true"
          >
            How to use
          </button>
          <span v-if="loading" class="meta-pill meta-pill--loading">Loading…</span>
          <span v-else-if="error" class="meta-pill meta-pill--error" role="alert" :title="error">{{ error }}</span>
        </div>
        <div class="toolbar-right">
          <span v-if="pendingCount" class="meta-pill meta-pill--pending">
            {{ pendingCount }} pending
          </span>
          <mc-button
            appearance="neutral"
            fit="small"
            label="Download Template"
            icon="mi-tray-arrow-down"
            :disabled="downloadingTemplate"
            @click="downloadTemplate"
          />
          <mc-button
            appearance="neutral"
            fit="small"
            :label="uploading ? 'Uploading…' : 'Batch Upload'"
            icon="mi-tray-arrow-up"
            :disabled="busy || filtersLoading || pendingCount > 0"
            :title="pendingCount ? 'Save your grid changes before uploading.' : 'Append rows from an Excel template'"
            @click="uploadInput?.click()"
          />
          <input ref="uploadInput" type="file" accept=".xlsx" hidden @change="uploadCatalogue" />
          <mc-button
            appearance="primary"
            fit="small"
            :label="saving ? 'Saving…' : 'Save'"
            icon="mi-floppy-disk"
            :disabled="busy || pendingCount === 0"
            :title="saving ? saveProgressMessage : 'Ctrl + S'"
            @click="saveData"
          />
          <mc-button
            appearance="neutral"
            variant="plain"
            fit="small"
            label="Reload"
            icon="mi-arrow-clockwise"
            :disabled="busy || !appliedFilters"
            @click="reloadResults"
          />
        </div>
      </header>
      <p v-if="uploadNotice" class="sc-upload-notice" role="status">{{ uploadNotice }}</p>

      <section class="sc-filters" aria-label="Service Catalogue filters">
        <mc-multi-select
          v-for="column in FILTER_COLUMNS"
          :key="column.key"
          :label="column.label"
          :value.prop="draftFilters[column.key]"
          :disabled="busy || filtersLoading"
          fit="small"
          width="full-width"
          optionsheight="280px"
          placeholder="All"
          listsearch
          @optionselected="setFilter(column.key, $event)"
        >
          <mc-option
            v-for="value in filterOptions[column.key]"
            :key="value"
            :value="value"
          >{{ value }}</mc-option>
        </mc-multi-select>
        <mc-button
          appearance="primary"
          fit="small"
          label="Search"
          icon="mi-magnifying-glass"
          :disabled="busy || filtersLoading || !!filtersError"
          @click="searchCatalogue"
        />
        <div v-if="filtersError" class="sc-filter-error" role="alert">
          {{ filtersError }}
          <mc-button variant="plain" appearance="neutral" fit="small" label="Retry" @click="loadFilterOptions" />
        </div>
      </section>

      <div v-if="loading && !hotReady" class="table-loading">
        <mc-loading-indicator size="large" />
        <span>Loading service catalogue…</span>
      </div>
      <div v-else-if="!hotReady" class="table-loading" role="status">
        {{ filtersLoading ? 'Loading filter options…' : 'Choose filters and click Search to load the service catalogue.' }}
      </div>
      <p v-if="hotReady && rowCount === 0" class="sc-no-results" role="status">
        No matching rows. Adjust your filters or enter a new row below.
      </p>

      <div
        id="sc-handsontable"
        ref="hotContainer"
        class="ht-theme-horizon handsontable-host"
        :class="{ 'is-hidden': !hotReady }"
      />

      <mc-dialog
        :open="helpDialogOpen"
        heading="Service Catalogue — User Guide"
        dimension="medium"
        showclosebutton
        @closing="helpDialogOpen = false"
      >
        <div class="help-dialog-body">
          <section class="help-section">
            <h3>What this table is for</h3>
            <p>
              Maintain the <strong>Service Catalogue</strong> activities (Product, L1-L4, ownership).
              Edit cells, add or remove rows, then click
              <strong>Save</strong>.
            </p>
          </section>
          <section class="help-section">
            <h3>Search the catalogue</h3>
            <p>
              Search or select multiple values in each filter, then click <strong>Search</strong>.
              Leaving a filter on <strong>All</strong> applies no restriction for that column.
              Rows must match at least one selected value in every filtered column.
            </p>
          </section>
          <section class="help-section">
            <h3>Edit and save</h3>
            <ul>
              <li>Edit any cell directly. Pending changes are tracked until you Save.</li>
              <li>Use the context menu to insert or remove rows.</li>
              <li>Press <strong>Ctrl + S</strong> (Cmd + S on Mac) to save.</li>
              <li>Use column filters via the ⋮ menu on each header.</li>
            </ul>
          </section>
          <section class="help-section">
            <h3>Batch upload</h3>
            <p>
              Use <strong>Download Template</strong> and enter text values below the headers.
              Keep the headers unchanged and save the file as .xlsx. Blank rows are ignored.
              <strong>Batch Upload</strong> checks the workbook, then appends new rows after confirmation;
              it does not overwrite existing records. Uploading the same file again adds those rows again.
            </p>
          </section>
        </div>
      </mc-dialog>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import axios from 'axios'
import Handsontable from 'handsontable'
import 'handsontable/styles/handsontable.min.css'
import 'handsontable/styles/ht-theme-horizon.min.css'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-tag'
import '@maersk-global/mds-components-core/mc-loading-indicator'
import '@maersk-global/mds-components-core/mc-dialog'
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import {
  hasStoredColumnWidths,
  loadColumnWidths,
  persistColumnWidths,
  resolveColumnWidth
} from '../utils/handsontableColumnWidths.js'
import {
  buildCatalogueTemplate, CATALOGUE_COLUMNS as ALL_COLUMNS, MAX_UPLOAD_BYTES, readCatalogueSheet
} from '../utils/serviceCatalogueExcel.mjs'

const ALL_KEYS = ALL_COLUMNS.map((c) => c.key)
const FILTER_COLUMNS = ALL_COLUMNS.slice(0, 6)
const COLUMN_WIDTH_STORAGE_ID = 'service-catalogue'

const hotContainer = ref(null)
const hotInstance = shallowRef(null)
const hotReady = ref(false)
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const uploadInput = ref(null)
const uploading = ref(false)
const downloadingTemplate = ref(false)
const uploadNotice = ref('')
const error = ref('')
const rowCount = ref(0)
const allChanges = ref([])
const saveProgressMessage = ref('')
const helpDialogOpen = ref(false)
const draftFilters = ref(Object.fromEntries(FILTER_COLUMNS.map(({ key }) => [key, []])))
const appliedFilters = shallowRef(null)
const filterOptions = shallowRef({})
const filtersLoading = ref(false)
const filtersError = ref('')
const requests = new AbortController()

const pendingCount = computed(() => allChanges.value.length)
const busy = computed(() => loading.value || saving.value || deleting.value || uploading.value)

function setFilter(key, event) {
  if (Array.isArray(event.detail)) {
    draftFilters.value[key] = event.detail.map(({ value }) => value)
  }
}

function emptyRow() {
  const row = { id: null, _cid: crypto.randomUUID() }
  ALL_KEYS.forEach((key) => {
    row[key] = ''
  })
  return row
}

function normalizeCellValue(value) {
  if (value === null || value === undefined) return ''
  return String(value).replace(/\r\n/g, '\n').trim()
}

function isBlankRow(item) {
  return ALL_KEYS.every((key) => !normalizeCellValue(item[key]))
}

function trackChangedRow(hot, visualRow) {
  const physicalRow =
    typeof hot.toPhysicalRow === 'function' ? hot.toPhysicalRow(visualRow) : visualRow
  const src = hot.getSourceDataAtRow(physicalRow)
  if (!src) return

  if (!src._cid && (src.id == null || src.id === '')) {
    src._cid = crypto.randomUUID()
  }

  const snapshot = {
    id: src.id ?? null,
    _cid: src._cid
  }
  ALL_KEYS.forEach((key) => {
    snapshot[key] = normalizeCellValue(src[key])
  })

  const key = snapshot.id != null && snapshot.id !== '' ? `id:${snapshot.id}` : `cid:${snapshot._cid}`
  const next = allChanges.value.filter((item) => {
    const itemKey = item.id != null && item.id !== '' ? `id:${item.id}` : `cid:${item._cid}`
    return itemKey !== key
  })
  next.push(snapshot)
  allChanges.value = next
}

function buildColumns() {
  const storedWidths = loadColumnWidths(COLUMN_WIDTH_STORAGE_ID)
  return ALL_COLUMNS.map((col) => ({
    data: col.key,
    type: 'text',
    width: resolveColumnWidth(col.width, col.key, storedWidths)
  }))
}

function destroyHot() {
  if (hotInstance.value && !hotInstance.value.isDestroyed) {
    hotInstance.value.destroy()
  }
  hotInstance.value = null
  hotReady.value = false
}

function syncTableHeight() {
  const el = hotContainer.value
  if (!el) return 480

  const wasHidden = el.classList.contains('is-hidden')
  if (wasHidden) el.classList.remove('is-hidden')
  el.style.height = ''

  void el.offsetHeight
  let height = Math.floor(el.clientHeight || 0)

  if (height < 280) {
    const top = el.getBoundingClientRect().top || 120
    height = Math.max(Math.floor(window.innerHeight - top - 24), 280)
  }

  height = Math.max(height - 2, 280)
  el.style.height = `${height}px`
  if (wasHidden) el.classList.add('is-hidden')
  return height
}

function initHot(rows) {
  if (!hotContainer.value) return
  destroyHot()
  allChanges.value = []

  const data = rows.map((r) => {
    const row = emptyRow()
    ALL_KEYS.forEach((k) => {
      row[k] = r[k] ?? ''
    })
    row.id = r.id ?? null
    return row
  })

  for (let i = 0; i < 5; i += 1) {
    data.push(emptyRow())
  }

  const tableHeight = syncTableHeight()
  // Prefer saved widths over stretch-to-fill once the user has customized columns.
  const stretchH = hasStoredColumnWidths(COLUMN_WIDTH_STORAGE_ID) ? 'none' : 'all'

  const hot = new Handsontable(hotContainer.value, {
    data,
    columns: buildColumns(),
    colHeaders: ALL_COLUMNS.map((c) => c.label),
    rowHeaders: false,
    height: tableHeight,
    width: '100%',
    stretchH,
    autoWrapRow: false,
    autoWrapCol: false,
    textEllipsis: true,
    wordWrap: false,
    autoRowSize: false,
    manualColumnResize: true,
    manualRowResize: true,
    filters: true,
    dropdownMenu: ['filter_by_condition', 'filter_by_value', 'filter_action_bar'],
    multiColumnSorting: true,
    copyPaste: {
      copyColumnHeaders: true,
      copyColumnHeadersOnly: true
    },
    afterColumnResize() {
      persistColumnWidths(this, COLUMN_WIDTH_STORAGE_ID, ALL_KEYS)
      if (this.getSettings()?.stretchH !== 'none') {
        this.updateSettings({ stretchH: 'none' })
      }
    },
    contextMenu: {
      items: {
        row_above: { name: 'Insert row above' },
        row_below: { name: 'Insert row below' },
        remove_row: { name: 'Remove row' },
        sp1: '---------',
        copy: {
          name: 'Copy',
          callback() {
            this.getPlugin('copyPaste')?.copyCellsOnly()
          }
        },
        copy_with_column_headers: {
          name: 'Copy with headers',
          callback() {
            this.getPlugin('copyPaste')?.copyWithColumnHeaders()
          },
          disabled() {
            return !this.getSelectedLast()
          }
        },
        cut: {
          name: 'Cut',
          callback() {
            this.getPlugin('copyPaste')?.cut()
          }
        },
        sp2: '---------',
        undo: { name: 'Undo' },
        redo: { name: 'Redo' }
      }
    },
    minSpareRows: 1,
    licenseKey: 'non-commercial-and-evaluation',
    themeName: 'ht-theme-horizon',
    className: 'htLeft htMiddle',
    headerClassName: 'htLeft',
    beforeChange() {
      if (busy.value) return false
    },
    beforeCreateRow(_index, _amount, source) {
      if (busy.value && source === 'ContextMenu.rowAbove') return false
      if (busy.value && source === 'ContextMenu.rowBelow') return false
    },
    afterChange(changes, source) {
      if (!changes || source === 'loadData' || source === 'api') return
      if (!['edit', 'Autofill.fill', 'CopyPaste.paste', 'UndoRedo.undo', 'UndoRedo.redo'].includes(source)) {
        return
      }
      const touchedRows = new Set()
      changes.forEach(([visualRow]) => touchedRows.add(visualRow))
      touchedRows.forEach((visualRow) => trackChangedRow(this, visualRow))
    },
    beforeRemoveRow(index, amount, physicalRows) {
      if (busy.value) return false

      const idsToRemove = []
      for (let i = 0; i < amount; i += 1) {
        const rowData = this.getSourceDataAtRow(physicalRows[i])
        const rowId = rowData?.id
        if (rowId != null && rowId !== '') {
          idsToRemove.push(rowId)
        }
      }

      const confirmed = confirm(
        'The rows will be deleted permanently and can not be restored. Continue?'
      )
      if (!confirmed) return false
      if (idsToRemove.length === 0) return true

      void runDeleteRows(idsToRemove)
      return false
    },
    afterInit() {
      requestAnimationFrame(() => {
        if (!this.isDestroyed) this.refreshDimensions()
      })
    }
  })

  hotInstance.value = hot
  hotReady.value = true
}

function onResize() {
  if (!hotInstance.value || hotInstance.value.isDestroyed) return
  const height = syncTableHeight()
  hotInstance.value.updateSettings({ height })
  hotInstance.value.refreshDimensions()
}

async function downloadTemplate() {
  if (downloadingTemplate.value) return
  downloadingTemplate.value = true
  error.value = ''
  try {
    const { default: ExcelJS } = await import('exceljs')
    const buffer = await buildCatalogueTemplate(ExcelJS).xlsx.writeBuffer()
    const url = URL.createObjectURL(new Blob([buffer], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'Service Catalogue Template.xlsx'
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (e) {
    console.error(e)
    error.value = 'Could not download the Excel template.'
  } finally {
    downloadingTemplate.value = false
  }
}

async function readCatalogueFile(file) {
  if (!/\.xlsx$/i.test(file.name)) throw new Error('Choose an Excel .xlsx file.')
  if (file.size > MAX_UPLOAD_BYTES) throw new Error('Choose an Excel file of 2 MB or less.')
  const { default: ExcelJS } = await import('exceljs')
  const workbook = new ExcelJS.Workbook()
  try {
    await workbook.xlsx.load(await file.arrayBuffer())
  } catch {
    throw new Error('Could not read this workbook. Save it as .xlsx using the downloaded template.')
  }
  if (workbook.worksheets.length !== 1) throw new Error('The workbook must contain exactly one worksheet.')
  return readCatalogueSheet(workbook.worksheets[0])
}

async function uploadCatalogue(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file || busy.value || filtersLoading.value || pendingCount.value) return
  uploading.value = true
  uploadNotice.value = ''
  error.value = ''
  try {
    const { rows, rowNumbers } = await readCatalogueFile(file)
    const body = JSON.stringify({ rows })
    if (new Blob([body]).size > MAX_UPLOAD_BYTES) {
      throw new Error('The data exceeds 2 MB. Split the workbook into smaller files.')
    }
    if (requests.signal.aborted ||
        !confirm(`Append ${rows.length} new row(s) to the Service Catalogue? Existing rows will not be changed.`)) return

    try {
      const { data } = await axios.post('/api/service-catalogue/data/batch-upload/', body, {
        headers: { 'Content-Type': 'application/json' }, signal: requests.signal
      })
      uploadNotice.value = `Added ${data.created_count} row(s). ${
        appliedFilters.value ? 'The table still shows results for the last search.' : 'Click Search to view the results.'
      }`
    } catch (e) {
      const result = e?.response?.data
      if (result?.error) {
        const rowNumber = rowNumbers[result.index]
        throw new Error(rowNumber ? `Row ${rowNumber}: ${result.error}` : result.error)
      }
      if (!e.response) throw new Error('Upload result could not be confirmed. Check the catalogue before retrying.')
      throw e
    }
    await Promise.all([loadFilterOptions(), appliedFilters.value && loadData(appliedFilters.value)])
  } catch (e) {
    if (requests.signal.aborted) return
    error.value = `Upload failed: ${e.message}`
  } finally {
    uploading.value = false
  }
}

async function saveData() {
  if (busy.value || !hotReady.value) return
  if (allChanges.value.length === 0) {
    alert('No changes to save.')
    return
  }

  const deduped = new Map()
  allChanges.value.forEach((item) => {
    const key = item.id != null && item.id !== '' ? `id:${item.id}` : `cid:${item._cid}`
    deduped.set(key, item)
  })

  const uniqueData = [...deduped.values()]
    .filter((item) => !isBlankRow(item))
    .map((item) => {
      const payload = { id: item.id ?? null }
      ALL_KEYS.forEach((k) => {
        payload[k] = item[k] ?? ''
      })
      return payload
    })

  if (uniqueData.length === 0) {
    alert('No valid rows to save.')
    return
  }

  saving.value = true
  saveProgressMessage.value = `Saving ${uniqueData.length} row(s)…`
  error.value = ''
  try {
    const { data } = await axios.post('/api/service-catalogue/data/', { uniqueData })
    const created = data.created_count || 0
    const updated = data.updated_count || 0
    const errCount = data.error_count || 0
    if (errCount > 0) {
      alert(`Saved with errors: created ${created}, updated ${updated}, errors ${errCount}.`)
    } else {
      alert(`Saved: created ${created}, updated ${updated}.`)
    }
    allChanges.value = []
    await Promise.all([loadData(appliedFilters.value), loadFilterOptions()])
  } catch (e) {
    console.error(e)
    const msg =
      e?.response?.data?.error ||
      e?.response?.data?.detail ||
      e.message ||
      'Save failed'
    error.value = msg
    alert(`Save failed: ${msg}`)
  } finally {
    saving.value = false
    saveProgressMessage.value = ''
  }
}

async function runDeleteRows(idsToRemove) {
  if (deleting.value) return
  deleting.value = true
  error.value = ''
  try {
    const { data } = await axios.delete('/api/service-catalogue/data/delete/', {
      data: { removedIds: idsToRemove }
    })
    const deletedCount = data.deleted_count || 0
    const errCount = data.error_count || 0
    if (errCount > 0) {
      alert(`Delete done: deleted ${deletedCount}, errors ${errCount}.`)
    } else {
      alert(`Delete done: deleted ${deletedCount} row(s).`)
    }
    allChanges.value = []
    await Promise.all([loadData(appliedFilters.value), loadFilterOptions()])
  } catch (e) {
    console.error(e)
    const msg =
      e?.response?.data?.error ||
      e?.response?.data?.detail ||
      e.message ||
      'Delete failed'
    error.value = msg
    alert(`Delete failed: ${msg}`)
  } finally {
    deleting.value = false
  }
}

async function loadFilterOptions() {
  if (filtersLoading.value) return
  filtersLoading.value = true
  filtersError.value = ''
  try {
    const { data } = await axios.get('/api/service-catalogue/filters/', { signal: requests.signal })
    filterOptions.value = Object.fromEntries(FILTER_COLUMNS.map(({ key }) => [
      key, [...new Set([...data.options[key], ...draftFilters.value[key]])]
    ]))
  } catch (e) {
    if (requests.signal.aborted) return
    filtersError.value = e?.response?.data?.error || e?.response?.data?.detail || 'Failed to load filter options.'
  } finally {
    filtersLoading.value = false
  }
}

function canReplaceResults() {
  return !busy.value && (!pendingCount.value || confirm('Discard unsaved changes and load results?'))
}

function searchCatalogue() {
  if (filtersLoading.value || filtersError.value || !canReplaceResults()) return
  const filters = Object.fromEntries(FILTER_COLUMNS.map(({ key }) => [key, [...draftFilters.value[key]]]))
  void loadData(filters)
}

function reloadResults() {
  if (appliedFilters.value && canReplaceResults()) void loadData(appliedFilters.value)
}

async function loadData(filters) {
  loading.value = true
  error.value = ''
  try {
    const { data } = await axios.post('/api/service-catalogue/', { filters }, { signal: requests.signal })
    initHot(data.rows)
    rowCount.value = data.count
    appliedFilters.value = filters
  } catch (e) {
    if (requests.signal.aborted) return
    console.error(e)
    error.value = e?.response?.data?.error || e?.response?.data?.detail || e.message || 'Failed to load service catalogue'
  } finally {
    loading.value = false
    await nextTick()
    onResize()
  }
}

function handleGlobalKeydown(event) {
  if (!(event.ctrlKey || event.metaKey)) return
  if (event.key !== 's' && event.key !== 'S') return
  event.preventDefault()
  saveData()
}

onMounted(() => {
  void loadFilterOptions()
  window.addEventListener('resize', onResize)
  document.addEventListener('keydown', handleGlobalKeydown)
})

onBeforeUnmount(() => {
  requests.abort()
  window.removeEventListener('resize', onResize)
  document.removeEventListener('keydown', handleGlobalKeydown)
  destroyHot()
})
</script>

<style scoped>
.sc-page {
  background: #f3f4f6;
  box-sizing: border-box;
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

.sc-page-inner {
  box-sizing: border-box;
  display: flex;
  flex: 1;
  flex-direction: column;
  margin: 0;
  max-width: none;
  min-height: 0;
  padding: 10px 12px 12px;
  width: 100%;
}

.sc-toolbar {
  align-items: center;
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  display: flex;
  flex-shrink: 0;
  gap: 8px;
  justify-content: space-between;
  margin-bottom: 8px;
  min-height: 0;
  padding: 4px 10px;
}

.sc-filters {
  align-items: end;
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  display: grid;
  flex-shrink: 0;
  gap: 8px;
  grid-template-columns: repeat(6, minmax(0, 1fr)) auto;
  margin-bottom: 8px;
  padding: 10px;
}

.sc-filter-error {
  align-items: center;
  color: #c4000a;
  display: flex;
  gap: 8px;
  grid-column: 1 / -1;
}

.sc-no-results {
  color: #425466;
  font-size: 13px;
  margin: 0 0 8px;
}

.sc-upload-notice {
  color: #21643b;
  font-size: 13px;
  margin: 0 0 8px;
}

@media (max-width: 1050px) {
  .sc-filters {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

.toolbar-left,
.toolbar-right {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px 10px;
}

.back-link {
  display: inline-flex;
  text-decoration: none;
}

.page-title {
  color: #161616;
  font-family: 'Maersk Headline', 'Maersk Text', sans-serif;
  font-size: 16px;
  font-weight: 400;
  letter-spacing: -0.01em;
  margin: 0;
}

.meta-pill {
  background: #f6f7f9;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  color: #425466;
  font-size: 11px;
  font-weight: 500;
  padding: 2px 8px;
}

.meta-pill--help {
  background: #eef6fb;
  border-color: #b8d9eb;
  color: #0077b8;
  cursor: pointer;
  font-family: 'Maersk Text', sans-serif;
}

.meta-pill--help:hover {
  background: #dceef8;
  border-color: #0077b8;
}

.meta-pill--loading {
  color: #0077b8;
}

.meta-pill--error {
  background: #fdecec;
  border-color: #f5c2c2;
  color: #c4000a;
  max-width: 360px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.meta-pill--pending {
  background: #fff6e8;
  border-color: #f5d5a6;
  color: #b35c00;
}

.help-dialog-body {
  color: #161616;
  font-size: 14px;
  line-height: 1.55;
  max-height: 60vh;
  overflow-y: auto;
  padding: 4px 0;
}

.help-section {
  margin-bottom: 20px;
}

.help-section:last-child {
  margin-bottom: 0;
}

.help-section h3 {
  font-size: 15px;
  font-weight: 600;
  margin: 0 0 8px;
}

.help-section p,
.help-section ul {
  margin: 0;
}

.help-section ul {
  padding-left: 20px;
}

.table-loading {
  align-items: center;
  color: #6c757d;
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
  justify-content: center;
  min-height: 240px;
}

.handsontable-host {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  width: 100%;
}

.handsontable-host.is-hidden {
  display: none;
}
</style>
