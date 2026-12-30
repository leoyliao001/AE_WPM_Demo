import { functionProductMapping, functions } from './intakeOptions'

export { functionProductMapping, functions }

export const getProductsForFunction = (fn) => functionProductMapping[fn] ?? []
