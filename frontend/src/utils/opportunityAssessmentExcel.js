import { OA_FIELD_GUIDE } from './opportunityAssessmentFieldGuide.js'

const MONTHLY_FREQUENCY = { Daily: 21, Weekly: 4.33, Monthly: 1, Quarterly: 1 / 3, Yearly: 1 / 12, 'Ad hoc': 1 }
const USER_EDITABLE = new Set(['ctry', 'task', 'desc', 'cx', 'sop', 'freq', 'uom', 'vol', 'tpu', 'hrs', 'mgsc', 'exc'])
const NEW_TASK_EDITABLE = new Set(['p', 'ctry', 'l1', 'l2', 'l3', 'l4', ...USER_EDITABLE])
const HEADER_FILL = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF164B69' } }
const HEADER_FONT = { bold: true, color: { argb: 'FFFFFFFF' } }
const FILE_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

function headersFor(columns) {
  return [
    'migration_request_id',
    ...columns.map(column => column.k === 'l4' ? 'L4' : column.h),
    'Direction',
    'Scope row ID',
    'Catalogue reference',
  ]
}

function unique(values) {
  return [...new Set(values.map(value => String(value ?? '').trim()).filter(Boolean))]
    .sort((left, right) => left.localeCompare(right, undefined, { numeric: true }))
}

function catalogueKey(product, l1, l2, l3, l4) {
  return [product, l1, l2, l3, l4].map(value => String(value ?? '').trim().toLowerCase()).join('\u001f')
}

function numericValue(value) {
  if (value == null || value === '') return ''
  const parsed = Number(String(value).replace(/,/g, ''))
  return Number.isFinite(parsed) ? parsed : value
}

function calculateFte(row) {
  const volume = Number(String(row?.vol ?? '').replace(/,/g, ''))
  const minutes = Number(String(row?.tpu ?? '').replace(/,/g, ''))
  const hours = Number(String(row?.hrs ?? '').replace(/,/g, ''))
  const frequency = MONTHLY_FREQUENCY[row?.freq]
  if (!(volume > 0 && minutes > 0 && hours > 0 && frequency)) return null
  const result = volume * frequency * minutes / 60 / hours
  return Number.isFinite(result) ? result : null
}

function setHeaderStyle(row) {
  row.height = 32
  row.eachCell(cell => {
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL
    cell.alignment = { vertical: 'middle', wrapText: true }
  })
}

function addNamedList(workbook, sheet, name, columnNumber, values) {
  const options = values.length ? values : ['']
  options.forEach((value, index) => { sheet.getCell(index + 2, columnNumber).value = value })
  const letter = sheet.getColumn(columnNumber).letter
  workbook.definedNames.add(`_Options!$${letter}$2:$${letter}$${options.length + 1}`, name)
}

function cellFormulaForCatalogue(columnLetter, rowNumber, catalogueEnd) {
  const key = `B${rowNumber}&CHAR(31)&D${rowNumber}&CHAR(31)&E${rowNumber}&CHAR(31)&F${rowNumber}&CHAR(31)&G${rowNumber}`
  return `IFERROR(INDEX('_Catalogue'!$${columnLetter}$2:$${columnLetter}$${catalogueEnd},MATCH(${key},'_Catalogue'!$I$2:$I$${catalogueEnd},0)),"")`
}

function fteFormula(rowNumber, letters) {
  const { vol, freq, tpu, hrs } = letters
  return `IFERROR(IF(OR(${vol}${rowNumber}="",${freq}${rowNumber}="",${tpu}${rowNumber}="",${hrs}${rowNumber}="",${vol}${rowNumber}<=0,${tpu}${rowNumber}<=0,${hrs}${rowNumber}<=0),"",${vol}${rowNumber}*CHOOSE(MATCH(${freq}${rowNumber},{"Daily","Weekly","Monthly","Quarterly","Yearly","Ad hoc"},0),21,4.33,1,1/3,1/12,1)*${tpu}${rowNumber}/60/${hrs}${rowNumber}),"")`
}

export async function buildOpportunityAssessmentWorkbook(ExcelJS, payload) {
  const columns = Array.isArray(payload?.columns) ? payload.columns : []
  const rows = Array.isArray(payload?.rows) ? payload.rows : []
  const catalogue = Array.isArray(payload?.catalogue) ? payload.catalogue : []
  const countries = Array.isArray(payload?.countries) ? payload.countries : []
  const projectProducts = new Set((Array.isArray(payload?.products) ? payload.products : [])
    .map(product => String(product || '').replace(/^General\s+/i, '').trim()).filter(Boolean))
  const projectCatalogue = projectProducts.size
    ? catalogue.map((item, index) => ({ item, index })).filter(({ item }) => projectProducts.has(String(item[0] || '').replace(/^General\s+/i, '').trim()))
    : catalogue.map((item, index) => ({ item, index }))
  if (!columns.length) throw new Error('Assessment columns are unavailable.')

  const workbook = new ExcelJS.Workbook()
  workbook.creator = 'WPM'
  workbook.calcProperties.fullCalcOnLoad = true
  workbook.calcProperties.forceFullCalc = true

  const headers = headersFor(columns)
  const scope = workbook.addWorksheet('Scope', { views: [{ state: 'frozen', ySplit: 1 }] })
  scope.columns = headers.map(header => ({ width: header.length > 32 ? 30 : Math.max(16, Math.ceil(header.length * 0.9)), style: { numFmt: '@' } }))
  const header = scope.addRow(headers)
  setHeaderStyle(header)
  headers.forEach((name, index) => {
    const field = OA_FIELD_GUIDE.find(item => item.column === name)
    if (field) header.getCell(index + 1).note = field.guidance
  })
  scope.autoFilter = { from: 'A1', to: `${scope.getColumn(headers.length).letter}1` }

  const catalogueSheet = workbook.addWorksheet('_Catalogue')
  catalogueSheet.state = 'hidden'
  catalogueSheet.addRow(['Product', 'L1', 'L2', 'L3', 'L4', 'Direction', 'Catalogue reference', 'Migratable', 'Lookup key'])
  projectCatalogue.forEach(({ item, index }, cataloguePosition) => {
    const rowNumber = cataloguePosition + 2
    catalogueSheet.addRow([
      item[0] || '', item[1] || '', item[2] || '', item[3] || '', item[4] || '',
      item[5] || '', index, item[6] || '',
      { formula: `A${rowNumber}&CHAR(31)&B${rowNumber}&CHAR(31)&C${rowNumber}&CHAR(31)&D${rowNumber}&CHAR(31)&E${rowNumber}` },
    ])
  })
  const catalogueEnd = Math.max(2, projectCatalogue.length + 1)

  const optionsSheet = workbook.addWorksheet('_Options')
  optionsSheet.state = 'hidden'
  const optionLists = [
    { key: 'ctry', name: 'CountryOptions', values: unique(['All', ...countries, ...rows.map(row => row.ctry)]) },
    { key: 'p', name: 'ProductOptions', values: unique(projectCatalogue.map(({ item }) => item[0])) },
    { key: 'l1', name: 'L1Options', values: unique(projectCatalogue.map(({ item }) => item[1])) },
    { key: 'l2', name: 'L2Options', values: unique(projectCatalogue.map(({ item }) => item[2])) },
    { key: 'l3', name: 'L3Options', values: unique(projectCatalogue.map(({ item }) => item[3])) },
    { key: 'l4', name: 'L4Options', values: unique(projectCatalogue.map(({ item }) => item[4])) },
    ...columns.filter(column => Array.isArray(column.o) && column.o.length).map((column, index) => ({
      key: column.k,
      name: `Dropdown${index + 1}`,
      values: column.o,
    })),
  ]
  const optionByKey = new Map(optionLists.map(list => [list.key, list]))
  optionLists.forEach((list, index) => {
    optionsSheet.getCell(1, index + 1).value = list.name
    addNamedList(workbook, optionsSheet, list.name, index + 1, list.values)
  })

  const rowCount = Math.max(200, rows.length)
  const columnIndex = Object.fromEntries(headers.map((name, index) => [name, index + 1]))
  const fieldColumn = Object.fromEntries(columns.map(column => [column.k, columnIndex[column.k === 'l4' ? 'L4' : column.h]]))
  const letters = Object.fromEntries(Object.entries(fieldColumn).map(([key, index]) => [key, scope.getColumn(index).letter]))
  const directionColumn = columnIndex.Direction
  const catalogueReferenceColumn = columnIndex['Catalogue reference']
  const migrationColumn = columnIndex['Migratable to GSC as per service catalogue']
  const dataRows = rows.slice()

  for (let index = 0; index < rowCount; index += 1) {
    const row = dataRows[index]
    const values = row
      ? [
          payload.migrationId,
          ...columns.map(column => {
            if (column.k === 'fte') return ''
            if (column.k === 'ctry') return row.ctry || 'All'
            if (column.k === 'hrs') return row.hrs ?? '0'
            if (['vol', 'tpu'].includes(column.k)) return numericValue(row[column.k])
            return row[column.k] ?? ''
          }),
          row.dir ?? '',
          row.id ?? '',
          row.ref ?? '',
        ]
      : headers.map(name => name === 'migration_request_id' ? payload.migrationId : '')
    const worksheetRow = scope.addRow(values)
    const rowNumber = worksheetRow.number

    const formulaCell = worksheetRow.getCell(fieldColumn.fte)
    const result = calculateFte(row)
    const formula = fteFormula(rowNumber, letters)
    formulaCell.value = result == null ? { formula } : { formula, result }
    formulaCell.numFmt = '0.00'
    formulaCell.protection = { locked: true }

    if (catalogue.length) {
      const directionCell = worksheetRow.getCell(directionColumn)
      const refCell = worksheetRow.getCell(catalogueReferenceColumn)
      const migCell = worksheetRow.getCell(migrationColumn)
      if (!row) {
        directionCell.value = { formula: cellFormulaForCatalogue('F', rowNumber, catalogueEnd) }
        refCell.value = { formula: cellFormulaForCatalogue('G', rowNumber, catalogueEnd) }
        migCell.value = { formula: cellFormulaForCatalogue('H', rowNumber, catalogueEnd) }
      }
      directionCell.protection = { locked: true }
      refCell.protection = { locked: true }
      migCell.protection = { locked: true }
    }

    columns.forEach(column => {
      const cell = worksheetRow.getCell(fieldColumn[column.k])
      const isEditable = row
        ? USER_EDITABLE.has(column.k) && !(payload.mode === 'cat' && column.k === 'ctry')
        : payload.mode !== 'cat' && NEW_TASK_EDITABLE.has(column.k)
      cell.protection = { locked: !isEditable }
      if (['vol', 'tpu', 'hrs'].includes(column.k)) cell.numFmt = '0.##'
      if (column.k === 'fte') cell.numFmt = '0.00'
    })
    worksheetRow.getCell(1).protection = { locked: true }
    worksheetRow.getCell(directionColumn).protection = { locked: true }
    worksheetRow.getCell(columnIndex['Scope row ID']).protection = { locked: true }
    worksheetRow.getCell(catalogueReferenceColumn).protection = { locked: true }
  }

  const lastDataRow = rowCount + 1
  columns.forEach(column => {
    const option = optionByKey.get(column.k)
    if (!option || !option.values.length) return
    const field = OA_FIELD_GUIDE.find(item => item.key === column.k)
    const letter = scope.getColumn(fieldColumn[column.k]).letter
    scope.dataValidations.add(`${letter}2:${letter}${lastDataRow}`, {
      type: 'list',
      allowBlank: true,
      formulae: [`=${option.name}`],
      showErrorMessage: true,
      errorStyle: column.k === 'ctry' ? 'warning' : 'stop',
      errorTitle: `Invalid ${field?.column || column.h}`,
      error: column.k === 'ctry'
        ? 'Choose All or a project country. For multiple countries, enter country names separated by a semicolon (;).'
        : `Select a ${field?.column || column.h} from the dropdown list.`,
    })
  })
  await scope.protect('', {
    selectLockedCells: true,
    selectUnlockedCells: true,
    autoFilter: true,
    sort: true,
  })

  const example = workbook.addWorksheet('Example', { views: [{ state: 'frozen', ySplit: 3 }] })
  const exampleTitle = example.addRow(['EXAMPLE ONLY - DO NOT UPLOAD'])
  exampleTitle.font = { bold: true, color: { argb: 'FFB42318' }, size: 14 }
  example.mergeCells(1, 1, 1, headers.length)
  example.addRow(['This worksheet is illustrative only. Upload reads data from the Scope worksheet and ignores Example.'])
  example.mergeCells(2, 1, 2, headers.length)
  example.addRow(headers)
  setHeaderStyle(example.getRow(3))
  headers.forEach((name, index) => {
    const field = OA_FIELD_GUIDE.find(item => item.column === name)
    if (field) example.getRow(3).getCell(index + 1).note = field.guidance
  })
  const exampleValues = {
    migration_request_id: 'EXAMPLE-ONLY',
    Product: 'Example Product',
    Country: 'Example Country',
    L1: 'Example L1',
    L2: 'Example L2',
    L3: 'Example L3',
    L4: 'Example L4',
    'Task Name': 'Example invoice reconciliation',
    'Task Description': 'Reconcile invoices and record the outcome.',
    'Migratable to GSC as per service catalogue': 'Example catalogue value',
    'Business Criticality': 'Medium',
    'SOP/IOP Exists?': 'Y',
    'Task Frequency': 'Weekly',
    'Unit of measure': 'Invoices',
    Volume: 25,
    'Task time per unit (min)': 5,
    'Productive hrs / FTE / month': 140,
    'FTE Calculation': '',
    'Migratable to GSC': 'Yes',
    Exceptions: '',
    Direction: 'Example direction',
    'Scope row ID': 'EXAMPLE-ONLY',
    'Catalogue reference': 'EXAMPLE-ONLY',
  }
  const exampleRow = example.addRow(headers.map(name => exampleValues[name] ?? ''))
  const exampleFteColumn = columnIndex['FTE Calculation']
  const exampleLetters = {
    vol: example.getColumn(fieldColumn.vol).letter,
    freq: example.getColumn(fieldColumn.freq).letter,
    tpu: example.getColumn(fieldColumn.tpu).letter,
    hrs: example.getColumn(fieldColumn.hrs).letter,
  }
  exampleRow.getCell(exampleFteColumn).value = { formula: fteFormula(exampleRow.number, exampleLetters), result: 25 * 4.33 * 5 / 60 / 140 }
  exampleRow.getCell(exampleFteColumn).numFmt = '0.00'
  example.columns = headers.map((name, index) => ({ width: scope.getColumn(index + 1).width }))

  const guide = workbook.addWorksheet('Field Guide', { views: [{ state: 'frozen', ySplit: 1 }], })
  guide.columns = [
    { header: 'Column', key: 'column', width: 38 },
    { header: 'Guidance', key: 'guidance', width: 88 },
    { header: 'Allowed values', key: 'allowedValues', width: 62 },
    { header: 'Filled by', key: 'filledBy', width: 34 },
  ]
  setHeaderStyle(guide.getRow(1))
  guide.addRows(OA_FIELD_GUIDE.map(({ column, guidance, allowedValues, filledBy }) => ({ column, guidance, allowedValues, filledBy })))
  guide.eachRow((row, rowNumber) => {
    if (rowNumber > 1) row.alignment = { vertical: 'top', wrapText: true }
  })
  return { workbook, fileType: FILE_TYPE }
}

function textValue(cell, { allowFormula = false } = {}) {
  const value = cell.value
  if (value == null) return ''
  if (typeof value === 'object') {
    if ('formula' in value || 'sharedFormula' in value) {
      if (!allowFormula) throw new Error(`Scope!${cell.address}: formulas are not allowed in input fields.`)
      return value.result ?? ''
    }
    if (Array.isArray(value.richText)) return value.richText.map(part => part.text || '').join('')
    throw new Error(`Scope!${cell.address}: use plain cell values, not links or embedded objects.`)
  }
  if (typeof value === 'number' && !Number.isFinite(value)) throw new Error(`Scope!${cell.address}: enter a finite number.`)
  if (typeof value === 'string' && value.includes('\0')) throw new Error(`Scope!${cell.address}: contains an invalid character.`)
  return String(value)
}

function csvCell(value) {
  return `"${String(value ?? '').replace(/"/g, '""')}"`
}

export async function readOpportunityAssessmentWorkbook(ExcelJS, buffer) {
  const workbook = new ExcelJS.Workbook()
  try {
    await workbook.xlsx.load(buffer)
  } catch {
    throw new Error('Could not read this workbook. Save it as .xlsx using the downloaded template.')
  }
  const scope = workbook.getWorksheet('Scope')
  if (!scope) throw new Error('The workbook must contain a Scope worksheet from the downloaded template.')

  const headers = headersFor([
    { k: 'p', h: 'Product' }, { k: 'ctry', h: 'Country' },
    { k: 'l1', h: 'L1' }, { k: 'l2', h: 'L2' }, { k: 'l3', h: 'L3' }, { k: 'l4', h: 'L4' },
    { k: 'task', h: 'Task Name' }, { k: 'desc', h: 'Task Description' },
    { k: 'mig', h: 'Migratable to GSC as per service catalogue' }, { k: 'cx', h: 'Business Criticality' },
    { k: 'sop', h: 'SOP/IOP Exists?' }, { k: 'freq', h: 'Task Frequency' },
    { k: 'uom', h: 'Unit of measure' }, { k: 'vol', h: 'Volume' }, { k: 'tpu', h: 'Task time per unit (min)' },
    { k: 'hrs', h: 'Productive hrs / FTE / month' }, { k: 'fte', h: 'FTE Calculation' },
    { k: 'mgsc', h: 'Migratable to GSC' }, { k: 'exc', h: 'Exceptions' },
  ])
  const actualHeaders = headers.map((_, index) => textValue(scope.getCell(1, index + 1)))
  if (actualHeaders.length !== headers.length || headers.some((name, index) => actualHeaders[index] !== name)) {
    throw new Error('Invalid headers in Scope row 1. Use the downloaded Opportunity Assessment workbook without changing its columns.')
  }

  const catalogueSheet = workbook.getWorksheet('_Catalogue')
  if (!catalogueSheet) throw new Error('The hidden catalogue data is missing. Use the downloaded workbook and do not remove its hidden sheets.')
  const catalogueByKey = new Map()
  catalogueSheet.eachRow((row, rowNumber) => {
    if (rowNumber === 1) return
    const key = catalogueKey(row.getCell(1).value, row.getCell(2).value, row.getCell(3).value, row.getCell(4).value, row.getCell(5).value)
    if (!catalogueByKey.has(key)) catalogueByKey.set(key, {
      direction: String(row.getCell(6).value ?? ''),
      reference: String(row.getCell(7).value ?? ''),
    })
  })

  const index = new Map(headers.map((name, position) => [name, position + 1]))
  const formulaAllowed = new Set(['FTE Calculation', 'Migratable to GSC as per service catalogue', 'Direction', 'Catalogue reference'])
  const csvRows = [headers]
  const relevantHeaders = headers.filter(name => !['migration_request_id', 'FTE Calculation', 'Direction', 'Scope row ID', 'Catalogue reference', 'Migratable to GSC as per service catalogue'].includes(name))
  for (let rowNumber = 2; rowNumber <= scope.rowCount; rowNumber += 1) {
    const values = headers.map(name => textValue(scope.getCell(rowNumber, index.get(name)), { allowFormula: formulaAllowed.has(name) }))
    if (!relevantHeaders.some(name => values[index.get(name) - 1].trim())) continue

    const value = name => values[index.get(name) - 1]
    const catalogueMatch = catalogueByKey.get(catalogueKey(value('Product'), value('L1'), value('L2'), value('L3'), value('L4')))
    if (scope.getCell(rowNumber, index.get('Direction')).value?.formula && catalogueMatch) {
      values[index.get('Direction') - 1] = catalogueMatch.direction
    }
    if (scope.getCell(rowNumber, index.get('Catalogue reference')).value?.formula && catalogueMatch) {
      values[index.get('Catalogue reference') - 1] = catalogueMatch.reference
    }
    values[index.get('FTE Calculation') - 1] = ''
    csvRows.push(values)
  }
  if (csvRows.length === 1) throw new Error('The Scope worksheet contains no populated rows. Enter at least one task before uploading.')
  return csvRows.map(row => row.map(csvCell).join(',')).join('\r\n')
}
