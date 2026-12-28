import assert from 'node:assert/strict'
import test from 'node:test'
import ExcelJS from 'exceljs'
import { buildCatalogueTemplate, readCatalogueSheet } from '../src/utils/serviceCatalogueExcel.mjs'

test('generated template round-trips with matching headers and skips empty rows', async () => {
  const template = buildCatalogueTemplate(ExcelJS)
  template.worksheets[0].getCell('A2').value = ' Ocean '
  template.worksheets[0].getCell('H4').value = '00123'
  const loaded = new ExcelJS.Workbook()
  await loaded.xlsx.load(await template.xlsx.writeBuffer())
  assert.deepEqual(loaded.worksheets[0].getRow(1).values.slice(1), [
    'Catalogue', 'Product', 'L1: Domain', 'L2: Process Capability',
    'L3: Processes', 'L4: Activities', 'Current Ownership', 'Customer'
  ])
  assert.deepEqual(readCatalogueSheet(loaded.worksheets[0]), {
    rows: [{ catalogue: 'Ocean' }, { customer: '00123' }],
    rowNumbers: [2, 4]
  })
})

test('rejects a changed header, a data-free template, and invalid cells with row numbers', () => {
  const cases = [
    ['A1', 'Wrong', /headers in row 1/],
    [null, null, /no data rows/],
    ['F3', { formula: '1+1', result: 2 }, /Row 3: L4: Activities must be plain text/],
    ['I4', 'Unexpected', /Row 4: data found outside/],
    ['A5', 'A'.repeat(65), /Row 5: Catalogue exceeds 64/]
  ]
  for (const [address, value, expected] of cases) {
    const sheet = buildCatalogueTemplate(ExcelJS).worksheets[0]
    if (address) sheet.getCell(address).value = value
    assert.throws(() => readCatalogueSheet(sheet), expected)
  }
})
