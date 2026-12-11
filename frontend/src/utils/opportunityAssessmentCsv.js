const OACsv = (() => {
  const identityHeaders = ['migration_request_id', 'Product', 'L1', 'L2', 'L3', 'L4', 'Direction']
  const rowIdHeader = 'Scope row ID'
  const refHeader = 'Catalogue reference'
  const key = values => JSON.stringify(values.map(value => String(value ?? '').trim().toLowerCase()))
  const countryKey = countries => key([...countries].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase())))
  const hierarchy = row => [row.p, row.l1, row.l2, row.l3, row.l4, row.dir]
  const splitCountries = value => value.split(/[;,]/).map(country => country.trim()).filter(Boolean)

  function parse(text) {
    const records = []
    let fields = [], value = '', quoted = false, closed = false, line = 1, start = 1
    text = text.replace(/^\ufeff/, '')
    for (let i = 0; i < text.length; i++) {
      const char = text[i]
      if (quoted) {
        if (char === '"') {
          if (text[i + 1] === '"') { value += '"'; i++ } else { quoted = false; closed = true }
        } else {
          value += char
          if (char === '\n' || (char === '\r' && text[i + 1] !== '\n')) line++
        }
      } else if (char === '"') {
        if (value || closed) throw new Error(`Line ${line}: unexpected quote.`)
        quoted = true
      } else if (char === ',') {
        fields.push(value); value = ''; closed = false
      } else if (char === '\r' || char === '\n') {
        if (char === '\r' && text[i + 1] === '\n') i++
        fields.push(value)
        if (fields.some(field => field !== '')) records.push({ line: start, fields })
        fields = []; value = ''; closed = false; line++; start = line
      } else {
        if (closed) throw new Error(`Line ${line}: unexpected character after closing quote.`)
        value += char
      }
    }
    if (quoted) throw new Error(`Line ${start}: unclosed quoted field.`)
    fields.push(value)
    if (fields.some(field => field !== '')) records.push({ line: start, fields })
    return records
  }

  function exportFile({ rows, columns, migrationId, productiveHours, fte }) {
    const headers = ['migration_request_id', ...columns.map(column => column.h), 'Direction', rowIdHeader, refHeader]
    const cell = value => `"${String(value ?? '').replace(/"/g, '""')}"`
    const lines = rows.map(row => [
      migrationId,
      ...columns.map(column => column.k === 'ctry' ? (row.ctry || 'All')
        : column.t === 'calc' ? (fte(row) == null ? '' : fte(row).toFixed(2))
          : column.t === 'hrs' ? productiveHours : row[column.k]),
      row.dir, row.id, row.ref ?? '',
    ])
    return [headers, ...lines].map(line => line.map(cell).join(',')).join('\r\n')
  }

  function prepareUpload(text, { mode, migrationId, catalogue, groups, tasks, countries, locations, columns, editFields, rowFromCat, seq }) {
    const records = parse(text)
    if (!records.length) throw new Error('The CSV file is empty.')
    const headers = records.shift().fields.map(header => header.trim())
    const duplicates = headers.filter((header, index) => headers.indexOf(header) !== index)
    if (duplicates.length) throw new Error(`Duplicate column: ${duplicates[0] || '(blank)'}.`)
    const required = mode === 'cat' ? [...identityHeaders, 'Country'] : identityHeaders
    const missing = required.filter(header => !headers.includes(header))
    if (missing.length) throw new Error(`Missing columns: ${missing.join(', ')}.`)
    if (!records.length) throw new Error('The CSV file contains no data rows.')
    const index = new Map(headers.map((header, position) => [header, position]))
    const catalogueIndex = new Map()
    catalogue.forEach((item, ref) => {
      const itemKey = key(item.slice(0, 6))
      if (!catalogueIndex.has(itemKey)) catalogueIndex.set(itemKey, [])
      catalogueIndex.get(itemKey).push(ref)
    })
    const groupsByCountry = new Map(groups.map(group => [countryKey(group.countries || []), group]))
    const rowIndexes = new Map()
    const indexesFor = (rows, groupId) => {
      if (!rowIndexes.has(groupId)) rowIndexes.set(groupId, {
        byId: new Map(rows.map(row => [row.id, row])),
        byRef: new Map(rows.filter(row => row.ref != null).map(row => [row.ref, row])),
      })
      return rowIndexes.get(groupId)
    }
    const updates = [], additions = [], errors = [], seen = new Set()
    let nextSeq = seq
    for (const record of records) {
      const fail = message => errors.push(`Line ${record.line}: ${message}`)
      if (record.fields.length !== headers.length) {
        fail(`Expected ${headers.length} columns, found ${record.fields.length}.`)
        continue
      }
      const value = name => index.has(name) ? record.fields[index.get(name)].trim() : ''
      if (value('migration_request_id') !== migrationId) { fail('Migration request ID does not match this project.'); continue }
      const inputKey = key(['Product', 'L1', 'L2', 'L3', 'L4', 'Direction'].map(value))
      let group = null
      if (mode === 'cat') {
        const groupKey = countryKey(splitCountries(value('Country')))
        group = groupsByCountry.get(groupKey)
        if (!group) { fail('Country does not match an existing country group.'); continue }
      }
      const candidates = mode === 'cat' ? group.rows : tasks
      const rowIndex = indexesFor(candidates, group?.id || '')
      const rowId = value(rowIdHeader)
      let target = rowId ? rowIndex.byId.get(rowId) : null
      if (rowId && !target) { fail('Scope row ID was not found in this mode or country group.'); continue }
      const refText = value(refHeader)
      let ref = null
      if (refText) {
        if (!/^\d+$/.test(refText) || !Number.isSafeInteger(Number(refText)) || !catalogue[Number(refText)]) {
          fail('Invalid catalogue reference. Download a new template.'); continue
        }
        ref = Number(refText)
        if (key(catalogue[ref].slice(0, 6)) !== inputKey || (target && target.ref !== ref)) {
          fail('Catalogue reference does not match this row. Download a new template.'); continue
        }
      } else if (target) {
        if (key(hierarchy(target)) !== inputKey || (target.ref != null && key(catalogue[target.ref]?.slice(0, 6) || []) !== inputKey)) {
          fail('Hierarchy does not match the scope row. Download a new template.'); continue
        }
        ref = target.ref
      } else {
        const refs = catalogueIndex.get(inputKey) || []
        if (refs.length !== 1) {
          fail(refs.length ? 'Hierarchy matches multiple catalogue entries. Download a new template.' : 'Hierarchy was not found in the catalogue.')
          continue
        }
        ref = refs[0]
      }
      if (!target && ref != null) target = rowIndex.byRef.get(ref)
      if (!target && mode === 'cat') { fail('Catalogue row was not found in this country group.'); continue }
      const identity = target ? `${mode}:${group?.id || ''}:${target.id}` : `new:${ref}`
      if (seen.has(identity)) { fail('The same scope row appears more than once in the file.'); continue }
      seen.add(identity)
      const values = {}
      let invalid = false
      for (const column of columns) {
        if (!editFields.includes(column.k) || !index.has(column.h) || (mode === 'cat' && column.k === 'ctry')) continue
        let next = value(column.h)
        if (column.k === 'ctry') {
          if (!next || next.toLowerCase() === 'all') next = 'All'
          else {
            const selected = splitCountries(next)
            if (!selected.length || selected.some(country => !countries.includes(country)) || new Set(selected).size !== selected.length) {
              fail('Country contains an invalid or duplicate value.'); invalid = true; continue
            }
            next = selected.length === countries.length ? 'All' : selected.join('; ')
          }
        }
        if ((column.k === 'loc' && next && !locations.includes(next)) || (column.o && next && !column.o.includes(next))) {
          fail(`Invalid ${column.h}: ${next}.`); invalid = true; continue
        }
        const limits = { task: 255, uom: 128, vol: 64, tpu: 64 }
        if (limits[column.k] && next.length > limits[column.k]) {
          fail(`${column.h} exceeds ${limits[column.k]} characters.`); invalid = true; continue
        }
        if (['vol', 'tpu'].includes(column.k) && next) {
          if (!/^\+?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d*)?(?:[eE][+-]?\d+)?$|^\+?\.\d+(?:[eE][+-]?\d+)?$/.test(next) || !Number.isFinite(Number(next.replace(/,/g, '')))) {
            fail(`${column.h} must be a finite non-negative number.`); invalid = true; continue
          }
          next = next.replace(/,/g, '')
        }
        values[column.k] = next
      }
      if (invalid) continue
      if (target) updates.push({ target, values })
      else additions.push({ id: `t${nextSeq++}`, ...rowFromCat(ref), ...values })
    }
    if (errors.length) throw new Error(errors.join('\n'))
    return { updates, additions, nextSeq }
  }

  return { exportFile, prepareUpload }
})()
