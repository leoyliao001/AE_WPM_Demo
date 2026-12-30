import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'

const source = readFileSync(new URL('../src/utils/opportunityAssessmentCsv.js', import.meta.url), 'utf8')
const template = readFileSync(new URL('../../refer doc/WPM_Pulse_OA_Task_Scoping.html', import.meta.url), 'utf8')
const view = readFileSync(new URL('../src/views/OpportunityAssessment.vue', import.meta.url), 'utf8')
const csv = vm.runInNewContext(`${source}\nOACsv`)
const columnsSource = template.match(/const COLS=\[[\s\S]*?\];/)[0]
const columns = vm.runInNewContext(`${columnsSource}\nCOLS`)
const editFields = JSON.parse(template.match(/const EDIT=(\[[^\r\n]+\]);/)[1])
const catalogue = [
  ['P', 'L1', 'L2', 'L3', 'L4', 'In', 'GSC', '', 'Task'],
  ['P', 'L1', 'L2', 'L3', 'L4', 'In', 'Area', '', 'Another task'],
  ['P', 'L1', 'L2', 'L3', 'Unique', 'Out', 'GSC', '', 'Unique task'],
]

function row(ref, id, country = 'All') {
  const c = catalogue[ref]
  return {
    id, ref, p: c[0], l1: c[1], l2: c[2], l3: c[3], l4: c[4], dir: c[5], mig: c[6],
    ctry: country, task: c[8], desc: 'Description', cx: 'Low', sop: 'Y',
    freq: 'Monthly', uom: 'items', vol: '10', tpu: '5', mgsc: 'Yes', exc: '',
  }
}

function options(overrides = {}) {
  return {
    mode: 'task', migrationId: 'PROJECT', catalogue, groups: [], tasks: [],
    countries: ['China', 'Japan'], columns, editFields,
    rowFromCat: ref => row(ref, ''), seq: 10, ...overrides,
  }
}

function file(rows) {
  return csv.exportFile({ rows, columns, migrationId: 'PROJECT', fte: () => 1.234 })
}

function mutateCell(text, from, to) {
  assert.ok(text.includes(`"${from}"`))
  return text.replace(`"${from}"`, `"${to}"`)
}

test('duplicate catalogue hierarchies round-trip to their exact scope rows in both modes', () => {
  assert.equal(columns.some(column => column.k === 'loc' || column.h === 'Location'), false)
  assert.equal(file([row(0, 'schema')]).includes('"Location"'), false)
  const first = row(0, 'first'), second = row(1, 'second')
  const result = csv.prepareUpload(file([first, second]), options({ tasks: [first, second] }))
  assert.equal(result.updates.length, 2)
  assert.equal(result.updates[0].target, first)
  assert.equal(result.updates[1].target, second)
  assert.equal(result.additions.length, 0)

  const china = { id: 'china', countries: ['China'], rows: [row(0, 'c1', 'China'), row(1, 'c2', 'China')] }
  const japan = { id: 'japan', countries: ['Japan'], rows: [row(0, 'j1', 'Japan')] }
  const groups = [china, japan]
  const catResult = csv.prepareUpload(file(groups.flatMap(group => group.rows)), options({ mode: 'cat', groups }))
  assert.equal(catResult.updates.length, 3)
  assert.equal(catResult.updates[0].target, china.rows[0])
  assert.equal(catResult.updates[1].target, china.rows[1])
  assert.equal(catResult.updates[2].target, japan.rows[0])
})

test('editable productive hours default to zero and round-trip as per-row values in both modes', () => {
  const task = row(2, 'one')
  const catalogueRow = { ...row(0, 'c1', 'China'), hrs: '112.5' }
  const group = { id: 'china', countries: ['China'], rows: [catalogueRow] }
  assert.equal(csv.prepareUpload(file([task]), options({ tasks: [task] })).updates[0].values.hrs, '0')
  const input = file([catalogueRow])
  const catOptions = options({ mode: 'cat', groups: [group] })
  assert.equal(csv.prepareUpload(input, catOptions).updates[0].values.hrs, '112.5')
  assert.throws(() => csv.prepareUpload(mutateCell(input, '112.5', '-1'), catOptions), /Productive hrs .* finite non-negative/)
})

test('editing productive hours on a new grid row recalculates FTE and marks the draft dirty', () => {
  const calc = { textContent: '' }
  const context = vm.createContext({
    CAT: catalogue, esc: String, COLS: columns,
    tasks: [], rows() { return context.tasks }, view() { return context.tasks }, tiles() {},
    setDirty(value) { context.dirty = value },
  })
  const script = [
    template.match(/^const PER_MONTH=.*$/m)[0],
    template.match(/^function rowFromCat.*$/m)[0],
    template.match(/^function fte.*$/m)[0],
    template.slice(template.indexOf('function cell(r,c)'), template.indexOf('function render(){')),
    template.slice(template.indexOf('function onEdit(e)'), template.indexOf('function tiles(v)')),
  ].join('\n')
  vm.runInContext(script, context)
  const draft = { ...context.rowFromCat(0), id: 'draft', vol: '400', tpu: '2', freq: 'Daily' }
  context.tasks.push(draft)
  const hours = columns.find(column => column.k === 'hrs')
  assert.match(context.cell(draft, hours), /<input[^>]+type="number"[^>]+value="0"/)
  assert.equal(context.fte(draft), null)
  const target = { dataset: { id: 'draft', k: 'hrs' }, value: '112.5', closest: () => ({ querySelector: () => calc }) }
  context.onEdit({ target })
  assert.equal(draft.hrs, '112.5')
  assert.equal(calc.textContent, '2.49')
  assert.equal(context.dirty, true)
})

test('old CSV files work when the hierarchy is unique, but ambiguous matches are rejected', () => {
  function withoutIdentity(text) {
    return text.split('\r\n').map(line => line.replace(/,"[^"]*","[^"]*"$/, '')).join('\r\n')
  }
  const unique = row(2, 'unique')
  const result = csv.prepareUpload(withoutIdentity(file([unique])), options({ tasks: [unique] }))
  assert.equal(result.updates[0].target, unique)
  assert.throws(() => csv.prepareUpload(withoutIdentity(file([row(0, 'first')])), options()), /multiple catalogue entries/)
})

test('invalid fields and duplicate rows reject the entire upload without changing drafts', () => {
  const first = row(0, 'first'), second = row(2, 'second')
  const input = mutateCell(file([first, second]), 'Low', 'Invalid')
  assert.throws(() => csv.prepareUpload(input, options({ tasks: [first, second] })), /Line 2: Invalid Business Criticality/)
  assert.equal(first.cx, 'Low')
  assert.equal(second.cx, 'Low')
  assert.throws(() => csv.prepareUpload(file([first, first]), options({ tasks: [first] })), /same scope row/)
  assert.throws(() => csv.prepareUpload(mutateCell(file([first]), 'All', 'China; Unknown'), options({ tasks: [first] })), /Country contains an invalid/)
  assert.throws(() => csv.prepareUpload(mutateCell(file([first]), '10', '-1'), options({ tasks: [first] })), /finite non-negative/)
})

test('stale identifiers, wrong project, malformed files and wrong group are rejected', () => {
  const first = row(0, 'first')
  const input = file([first])
  assert.throws(() => csv.prepareUpload(mutateCell(input, 'first', 'missing'), options({ tasks: [first] })), /Scope row ID was not found/)
  assert.throws(() => csv.prepareUpload(mutateCell(input, 'PROJECT', 'OTHER'), options({ tasks: [first] })), /request ID/)
  assert.throws(() => csv.prepareUpload(`${input}\r\n"unterminated`, options({ tasks: [first] })), /unclosed quoted/)
  assert.throws(() => csv.prepareUpload(input.replace('"Direction"', '"Not Direction"'), options()), /Missing columns: Direction/)
  const group = { id: 'china', countries: ['China'], rows: [row(0, 'c1', 'China')] }
  assert.throws(() => csv.prepareUpload(mutateCell(file(group.rows), 'China', 'Japan'), options({ mode: 'cat', groups: [group] })), /existing country group/)
})

test('legacy rows round-trip by ID and new unique task rows can be added', () => {
  const legacy = { ...row(2, 'legacy5'), ref: null }
  const result = csv.prepareUpload(file([legacy]), options({ tasks: [legacy] }))
  assert.equal(result.updates[0].target, legacy)
  const input = file([row(2, '')])
  const added = csv.prepareUpload(input, options())
  assert.equal(added.additions.length, 1)
  assert.equal(added.additions[0].ref, 2)
  assert.equal(added.nextSeq, 11)
})

test('quoted multiline text and multi-country groups survive CSV round-trip', () => {
  const task = { ...row(2, 'one', 'China; Japan'), desc: 'A "quoted", description\r\non two lines', vol: '1234.5' }
  const result = csv.prepareUpload(file([task]), options({ tasks: [task] }))
  assert.equal(result.updates[0].values.desc, task.desc)
  assert.equal(result.updates[0].values.ctry, 'All')
  assert.equal(result.updates[0].values.vol, '1234.5')
  const group = { id: 'group', countries: ['China', 'Japan'], rows: [task] }
  const catResult = csv.prepareUpload(file(group.rows), options({ mode: 'cat', groups: [group] }))
  assert.equal(catResult.updates[0].target, task)
})

test('CSV actions require an editable session and both downloads include every row', () => {
  const elements = {}, downloads = [], groups = [
    { rows: [row(0, 'c1', 'China')] },
    { rows: [row(1, 'j1', 'Japan')] },
  ]
  const tasks = [row(0, 'one'), row(2, 'two')]
  const controls = ['tplBtn', 'expBtn', 'upBtn', 'visibleRows'].map(id => ({
    id, inert: false, setAttribute() {}, removeAttribute() {},
    matches(selector) { return selector.split(',').includes(`#${id}`) },
    toggleAttribute(name, value) { this[name] = value },
  }))
  const context = vm.createContext({
    OACsv: csv, mode: 'task', OA_LOCKED: true, sessionEditable: false, CAT: catalogue, S: { task: tasks, seq: 1 },
    window: { OA_CONFIG: { permissions: { edit: true } } },
    MIGRATION_ID: 'PROJECT', COLS: columns, EDIT: editFields,
    COUNTRIES: ['China', 'Japan'], dirty: false,
    $: id => elements[id] ||= { hidden: true },
    catalogueGroups: () => groups, rows: () => tasks, view: () => [tasks[0]],
    sel: new Set(['one']), fte: () => null, download: (name, text) => downloads.push({ name, text }),
    toast() {}, document: { querySelectorAll: selector => selector.startsWith('button,') ? controls : [] },
  })
  const start = view.indexOf('function catalogueExportRows()')
  const end = view.indexOf('if(mode)render();', start)
  vm.runInContext(view.slice(start, end), context)
  const actionClasses = new Set(['hidden'])
  elements.csvActions = { classList: { toggle(name, force) { if (force) actionClasses.add(name); else actionClasses.delete(name) } } }
  const lockStart = view.indexOf('const viewingControls=')
  const lockEnd = view.indexOf('addEventListener("message"', lockStart)
  vm.runInContext(view.slice(lockStart, lockEnd), context)
  const assertCsvVisibility = visible => {
    vm.runInContext('enforceAssessmentLock()', context)
    assert.equal(actionClasses.has('hidden'), !visible)
    assert.deepEqual(controls.map(control => control.inert), [!visible, !visible, !visible, false])
  }
  context.sessionEditable = true
  assertCsvVisibility(false) // An unlock-only session cannot use CSV actions.
  context.OA_LOCKED = false
  context.sessionEditable = false
  assertCsvVisibility(false)
  context.sessionEditable = true
  assertCsvVisibility(true)
  for (const mode of ['task', 'cat']) {
    context.mode = mode
    for (const button of ['tplBtn', 'expBtn']) {
      elements[button].onclick()
      assert.equal(downloads.pop().text.split('\r\n').length, 3)
    }
  }
  context.sessionEditable = false
  assertCsvVisibility(false)
  context.sessionEditable = true
  context.window.OA_CONFIG.permissions.edit = false
  assertCsvVisibility(false)
  assert.equal(context.S.task, tasks)
})

test('the generated iframe document contains a valid integrated script and feedback panel', () => {
  const start = view.indexOf('function buildDocument(data)')
  const end = view.indexOf('\nfunction escapeHtml(value)', start)
  const buildDocument = vm.runInNewContext(`(${view.slice(start, end)})`, {
    scopeTemplate: template, oaCsvSource: source, escapeHtml: value => String(value),
  })
  const document = buildDocument({ migration_request_id: 'PROJECT', catalogue_additions: [] })
  const script = document.match(/<script>([\s\S]*?)<\/script>/)
  assert.ok(script)
  assert.ok(document.includes('id="csvFeedback"'))
  assert.match(document, /<div class="bar-actions hidden" id="csvActions">/)
  assert.doesNotMatch(document, /<footer class="foot">/)
  assert.ok(script[1].includes('const OACsv ='))
  assert.doesNotThrow(() => new vm.Script(script[1]))
})
