import { regionAreaMapping, regions } from './intakeOptions'

export { regionAreaMapping, regions }

export const getAreasForRegion = (region) => regionAreaMapping[region] ?? []
