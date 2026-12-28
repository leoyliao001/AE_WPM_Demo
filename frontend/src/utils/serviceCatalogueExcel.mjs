export const MAX_UPLOAD_ROWS = 2000
export const MAX_UPLOAD_BYTES = 2 * 1024 * 1024

export const CATALOGUE_COLUMNS = [
  { key: 'catalogue', label: 'Catalogue', width: 150, maxLength: 64 },
  { key: 'product', label: 'Product', width: 140, maxLength: 128 },
  { key: 'l1', label: 'L1: Domain', width: 180, maxLength: 128 },
  { key: 'l2', label: 'L2: Process Capability', width: 180, maxLength: 128 },
  { key: 'l3', label: 'L3: Processes', width: 160, maxLength: 128 },
  { key: 'l4', label: 'L4: Activities', width: 320, maxLength: 255 },
  { key: 'current_ownership', label: 'Current Ownership', width: 140, maxLength: 64 },
  { key: 'customer', label: 'Customer', width: 140, maxLength: 128 }
]

export function buildCatalogueTemplate(ExcelJS) {
  const workbook = new ExcelJS.Workbook()
  const sheet = workbook.addWorksheet('Service Catalogue', { views: [{ state: 'frozen', ySplit: 1 }] })
  sheet.columns = CATALOGUE_COLUMNS.map(({ label, width }) => ({
    header: label, width: Math.ceil(width / 7), style: { numFmt: '@' }
  }))
  sheet.getRow(1).font = { bold: true }
  return workbook
}

export function readCatalogueSheet(sheet) {
  const headers = sheet?.getRow(1)
  if (!headers || headers.actualCellCount !== CATALOGUE_COLUMNS.length ||
      CATALOGUE_COLUMNS.some(({ label }, index) => headers.getCell(index + 1).value !== label)) {
    throw new Error('Invalid headers in row 1. Use the downloaded Service Catalogue template without changing its columns.')
  }

  const rows = []
  const rowNumbers = []
  sheet.eachRow((row, rowNumber) => {
    if (rowNumber === 1) return
    const values = {}
    row.eachCell((cell, columnNumber) => {
      const column = CATALOGUE_COLUMNS[columnNumber - 1]
      const raw = cell.value
      if (raw == null || (typeof raw === 'string' && !raw.trim())) return
      if (!column) throw new Error(`Row ${rowNumber}: data found outside the template columns.`)
      if (typeof raw !== 'string' || raw.includes('\0')) {
        throw new Error(`Row ${rowNumber}: ${column.label} must be plain text (no formulas or dates).`)
      }
      const text = raw.trim()
      if (text.length > column.maxLength) {
        throw new Error(`Row ${rowNumber}: ${column.label} exceeds ${column.maxLength} characters.`)
      }
      values[column.key] = text
    })
    if (Object.keys(values).length === 0) return
    rows.push(values)
    rowNumbers.push(rowNumber)
    if (rows.length > MAX_UPLOAD_ROWS) throw new Error(`Upload at most ${MAX_UPLOAD_ROWS} rows per file.`)
  })
  if (rows.length === 0) throw new Error('The worksheet contains no data rows.')
  return { rows, rowNumbers }
}
