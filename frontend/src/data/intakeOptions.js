import { reactive } from 'vue'
import axios from 'axios'
import defaultIntakeOptions from '../../../backend/api/data/intake_options.json'
import defaultLanguages from '../../../backend/api/data/languageOptions.json'

const options = reactive({
  ...defaultIntakeOptions,
  languageOptions: [...defaultLanguages],
  programs: []
})

export const migrationTypes = options.migrationTypes
export const programs = reactive([...options.programs])
options.programs = programs
export const regionAreaMapping = options.regionAreaMapping
export const areaCountryMapping = options.areaCountryMapping
export const areaLocationMapping = options.areaLocationMapping
export const functionProductMapping = options.functionProductMapping
export const customLocationStrategyOptions = options.customLocationStrategyOptions
export const languageOptions = reactive([...options.languageOptions])
export const regions = reactive(Object.keys(options.regionAreaMapping))
export const functions = reactive(Object.keys(options.functionProductMapping))

let loaded = false
let inflight = null

const replaceObject = (target, source) => {
  for (const key of Object.keys(target)) delete target[key]
  Object.assign(target, source)
}

const replaceArray = (target, source) => {
  target.splice(0, target.length, ...source)
}

export async function loadIntakeOptions({ force = false } = {}) {
  if (!force && loaded) return options
  if (!force && inflight) return inflight

  inflight = axios.get('/api/migration-intake/options/')
    .then(({ data }) => {
      replaceArray(options.migrationTypes, data.migrationTypes || [])
      replaceArray(programs, data.programs || [])
      replaceObject(regionAreaMapping, data.regionAreaMapping || {})
      replaceObject(areaCountryMapping, data.areaCountryMapping || {})
      replaceObject(areaLocationMapping, data.areaLocationMapping || {})
      replaceObject(functionProductMapping, data.functionProductMapping || {})
      replaceArray(customLocationStrategyOptions, data.customLocationStrategyOptions || [])
      replaceArray(languageOptions, data.languageOptions || [])
      replaceArray(regions, Object.keys(data.regionAreaMapping || {}))
      replaceArray(functions, Object.keys(data.functionProductMapping || {}))
      loaded = true
      return options
    })
    .catch((error) => {
      throw new Error(error?.response?.data?.error || error.message || 'Unable to load Intake options.')
    })
    .finally(() => {
      inflight = null
    })
  return inflight
}

export function getIntakeOptionsSnapshot() {
  return options
}
