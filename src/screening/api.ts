type Choice = { value: string; label: string }

export type Question = {
  code: string
  text: string
  required: boolean
  choices: readonly Choice[]
}

export type ScreeningResult = {
  level: 'low' | 'medium' | 'high' | 'red_flag'
  total_score: number
  block_scores: Record<string, number>
  red_flag_codes: string[]
  weights_version: string
}

type Questionnaire = {
  blocks: { questions: (Omit<Question, 'choices'> & { options?: Choice[] })[] }[]
}

const booleanChoices = [
  { value: 'yes', label: 'Да' },
  { value: 'no', label: 'Нет' },
] as const

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/screening${path}`, { cache: 'no-store', ...options })
  if (!response.ok) throw new Error(`Screening API returned ${response.status}`)
  return response.json()
}

export async function loadQuestions(signal: AbortSignal): Promise<Question[]> {
  const data = await request<Questionnaire>('/questions', { signal })
  return data.blocks.flatMap(block => block.questions.map(question => ({
    code: question.code,
    text: question.text,
    required: question.required,
    choices: question.options ?? booleanChoices,
  })))
}

export async function createSession() {
  const data = await request<{ session_token: string }>('/sessions', { method: 'POST' })
  return data.session_token
}

export function saveAnswer(token: string, questionCode: string, value: string) {
  return request<{ is_red_flag_triggered: boolean }>(`/sessions/${encodeURIComponent(token)}/answers`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question_code: questionCode, value }),
  })
}

export function completeSession(token: string) {
  return request<ScreeningResult>(`/sessions/${encodeURIComponent(token)}/complete`, { method: 'POST' })
}

export async function explainResult(result: ScreeningResult, signal: AbortSignal): Promise<string> {
  const { level, total_score, block_scores, red_flag_codes, weights_version } = result
  const response = await fetch('/api/v1/ml/explain', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ level, total_score, block_scores, red_flag_codes, weights_version }),
    signal,
    cache: 'no-store',
  })
  if (!response.ok) throw new Error(`Explanation API returned ${response.status}`)

  const { summary_human } = await response.json()
  if (typeof summary_human !== 'string' || !summary_human.trim()) {
    throw new Error('Explanation API returned no summary')
  }
  return summary_human
}
