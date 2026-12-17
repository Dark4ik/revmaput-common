import type { ScreeningResult } from './api'

export type ScreeningDraft = {
  step: number
  accepted: boolean
  answers: Partial<Record<string, string>>
  sessionToken: string | null
  result: ScreeningResult | null
}

export const emptyScreeningDraft: ScreeningDraft = {
  step: 0,
  accepted: false,
  answers: {},
  sessionToken: null,
  result: null,
}
