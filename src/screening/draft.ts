import type { ScreeningResult } from './api'

export type ScreeningDraft = {
  accepted: boolean
  answers: Partial<Record<string, string>>
  sessionToken: string | null
  result: ScreeningResult | null
}

export const emptyScreeningDraft: ScreeningDraft = {
  accepted: false,
  answers: {},
  sessionToken: null,
  result: null,
}
