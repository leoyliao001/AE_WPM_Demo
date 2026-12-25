import { buildAreaCountryPairs } from '../data/areaCountryMapping'



export const REQUESTOR_PLACEHOLDER = ''
export const DEFAULT_MIGRATION_STATUS = 'new'



const pad2 = (value) => String(value).padStart(2, '0')



export const formatLocalDateKey = (date = new Date()) =>

  `${date.getFullYear()}${pad2(date.getMonth() + 1)}${pad2(date.getDate())}`



export const formatRequestedDate = (date = new Date()) =>

  date.toLocaleString(undefined, {

    year: 'numeric',

    month: 'short',

    day: '2-digit',

    hour: '2-digit',

    minute: '2-digit',

    second: '2-digit'

  })



export const generateMigrationRequestId = (date = new Date()) => {

  const dateKey = formatLocalDateKey(date)

  const uniqueCode = String(Math.floor(100000 + Math.random() * 900000))

  return `WPM_PRJ_${dateKey}${uniqueCode}`

}



export const collectValidationErrors = ({

  form,

  customApprovalFileMeta,

  hasCustomApprovalFile = Boolean(customApprovalFileMeta.name)

}) => {

  const missing = []



  if (!form.projectName.trim()) missing.push('Project name')

  if (!form.migrationType) missing.push('Migration type')

  if (!form.region) missing.push('Region')

  if (!form.areas.length) missing.push('Area')

  if (!form.countries.length) missing.push('Country')



  const defaultStrategies = form.defaultLocationStrategies ?? []

  const customStrategies = form.customLocationStrategies ?? []

  const activeStrategies = form.locationStrategyCustom ? customStrategies : defaultStrategies



  if (!activeStrategies.length) missing.push('Location Strategy')

  if (form.locationStrategyCustom && !form.customLocationStrategyJustification.trim()) {

    missing.push('Custom location strategy — Justification')

  }

  if (form.locationStrategyCustom && !customApprovalFileMeta.name) {

    missing.push('Custom location strategy — Approval attachment')

  } else if (form.locationStrategyCustom && !hasCustomApprovalFile) {

    missing.push('Custom location strategy — Approval attachment (upload it again; files are not kept in saved drafts)')

  }

  if (!form.function) missing.push('Function')

  if (!form.products.length) missing.push('Product')

  if (!form.proposedScope.trim()) missing.push('Proposed scope of the project')

  if (!form.languageDependencies.length) missing.push('Language dependency')

  if (!String(form.fteNumber ?? '').trim()) missing.push('Migration Ambition')



  return missing

}



const resolveMigrationTypeLabel = (value, migrationTypes) =>

  migrationTypes.find((item) => item.value === value)?.label ?? value



export const buildSubmissionPreview = ({

  form,

  customApprovalFileMeta,

  selectedAttachments = [],

  migrationTypes,

  requestor = REQUESTOR_PLACEHOLDER,

  status = DEFAULT_MIGRATION_STATUS,

  now = new Date()

}) => {

  const requestedDate = formatRequestedDate(now)

  const migrationRequestId = generateMigrationRequestId(now)



  return {

    migrationRequestId,

    requestedDate,

    requestor,

    status,

    projectName: form.projectName.trim(),

    program: form.program?.trim() || form.projectName.trim(),

    migrationType: resolveMigrationTypeLabel(form.migrationType, migrationTypes),

    migrationTypeValue: form.migrationType,

    region: form.region,

    areas: [...form.areas],

    countries: [...(form.countries ?? [])],

    areaCountryPairs: buildAreaCountryPairs(form.areas, form.countries ?? []),

    defaultLocationStrategies: form.locationStrategyCustom

      ? []

      : [...(form.defaultLocationStrategies ?? [])],

    customLocationStrategies: form.locationStrategyCustom

      ? [...(form.customLocationStrategies ?? [])]

      : [],

    locationStrategyCustom: form.locationStrategyCustom,

    customLocationStrategyJustification: form.customLocationStrategyJustification.trim(),

    customApprovalFile: customApprovalFileMeta.name

      ? { ...customApprovalFileMeta }

      : null,

    function: form.function,

    products: [...form.products],

    proposedScope: form.proposedScope.trim(),

    languageDependencies: [...form.languageDependencies],

    fteNumber: form.fteNumber,

    attachments: (selectedAttachments || []).map((file) => ({

      name: file.name,

      size: file.size,

      type: file.type

    }))

  }

}



export const previewSections = (preview) => [

  {

    id: 'request',

    title: 'Request Information',

    items: [

      { label: 'Migration Request ID', value: preview.migrationRequestId },

      { label: 'Requested Date', value: preview.requestedDate },

      { label: 'Requestor', value: preview.requestor },

      { label: 'Status', value: preview.status }

    ]

  },

  {

    id: 'project',

    title: 'Project Details',

    items: [

      { label: 'Project name', value: preview.projectName },

      { label: 'Program', value: preview.program },

      { label: 'Migration type', value: preview.migrationType },

      { label: 'Region', value: preview.region },

      { label: 'Area', value: preview.areas.join(', ') },

      { label: 'Country', value: preview.countries.join(', ') },

      {

        label: 'Area ↔ Country',

        value: preview.areaCountryPairs.length

          ? preview.areaCountryPairs.map((pair) => `${pair.area} → ${pair.country}`).join('; ')

          : '—'

      },

      {

        label: 'Location Strategy',

        value: preview.locationStrategyCustom

          ? preview.customLocationStrategies.join(', ')

          : preview.defaultLocationStrategies.join(', ')

      },

      {

        label: 'Location Strategy mode',

        value: preview.locationStrategyCustom ? 'Custom' : 'Default'

      },

      ...(preview.locationStrategyCustom

        ? [

            {

              label: 'Custom justification',

              value: preview.customLocationStrategyJustification || '—'

            },

            {

              label: 'Approval attachment',

              value: preview.customApprovalFile?.name ?? '—'

            }

          ]

        : [])

    ]

  },

  {

    id: 'scope',

    title: 'Scope & Function',

    items: [

      { label: 'Function', value: preview.function },

      { label: 'Product', value: preview.products[0] || '—' },

      { label: 'Proposed scope', value: preview.proposedScope, multiline: true }

    ]

  },

  {

    id: 'workforce',

    title: 'Workforce and Language',

    items: [

      { label: 'Language dependency', value: preview.languageDependencies.join(', ') },

      { label: 'Migration Ambition', value: preview.fteNumber }

    ]

  },

  {

    id: 'attachments',

    title: 'Attachments & Supporting Documents',

    items: [

      {

        label: 'Uploaded Files',

        value: preview.attachments?.length

          ? preview.attachments.map((f) => f.name).join(', ')

          : 'None'

      }

    ]

  }

]

