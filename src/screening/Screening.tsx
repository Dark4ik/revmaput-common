import { useEffect, useState, type FormEvent } from 'react'
import { Check, Info } from 'lucide-react'
import { Button, Checkbox, Form, ProgressBar, Radio, RadioGroup } from 'react-aria-components'
import { Link, Navigate, Route, Routes, useNavigate, useParams } from 'react-router'
import { completeSession, createSession, loadQuestions, saveAnswer, type Question, type ScreeningResult } from './api'
import { Result } from './Result'
import './screening.css'

const confirmation = 'Я понимаю, что это не медицинская услуга и не диагноз'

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

type ScreeningProps = {
  title: string
  disclaimer: string
  draft: ScreeningDraft
  onDraftChange: (draft: ScreeningDraft) => void
}

function questionPath(index: number) {
  return index === 0 ? '/screening/question' : `/screening/question/${index + 1}`
}

function Notice({ children }: { children: string }) {
  return <p className="screening-notice"><Info size={20} aria-hidden="true" />{children}</p>
}

export function Screening({ title, ...screenProps }: ScreeningProps) {
  const [questions, setQuestions] = useState<Question[]>([])
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const { draft, disclaimer, onDraftChange } = screenProps

  useEffect(() => {
    const request = new AbortController()
    loadQuestions(request.signal).then(data => {
      if (data.length === 0) throw new Error('Empty questionnaire')
      if (!request.signal.aborted) setQuestions(data)
    }).catch(() => {
      if (!request.signal.aborted) setLoadError(true)
    })
    return () => request.abort()
  }, [attempt])

  return (
    <div className="content-width page">
      <h1>{title}</h1>
      <div className="surface screening-panel">
        {loadError ? (
          <>
            <p role="alert">Не удалось загрузить анкету.</p>
            <div className="screening-actions">
              <Button className="action-link" onPress={() => {
                setLoadError(false)
                setAttempt(value => value + 1)
              }}>Попробовать ещё раз</Button>
            </div>
          </>
        ) : questions.length === 0 ? (
          <p role="status">Загружаем вопросы…</p>
        ) : (
          <Routes>
            <Route index element={<Introduction {...screenProps} />} />
            <Route path="question/:step?" element={<QuestionStep {...screenProps} questions={questions} />} />
            <Route path="finish" element={draft.result ? (
              <Result result={draft.result} disclaimer={disclaimer} onRestart={() => onDraftChange(emptyScreeningDraft)} />
            ) : <Navigate to="/screening" replace />} />
            <Route path="*" element={<Navigate to="/screening" replace />} />
          </Routes>
        )}
      </div>
    </div>
  )
}

function Introduction({ disclaimer, draft, onDraftChange }: Omit<ScreeningProps, 'title'>) {
  const navigate = useNavigate()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(false)

  async function start() {
    if (!draft.accepted || pending) return
    if (draft.result) {
      navigate('/screening/finish')
      return
    }

    setPending(true)
    setError(false)
    try {
      const sessionToken = draft.sessionToken ?? await createSession()
      onDraftChange({ ...draft, sessionToken })
      navigate(questionPath(0))
    } catch {
      setError(true)
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <h2>Перед началом</h2>
      <p className="screening-description">Это учебная анкета. Используйте вымышленные ответы. Ответы сохраняются на сервере в гостевой сессии.</p>
      <p className="screening-description">Для пояснения результата сервис может отправить итоговые баллы в GigaChat. <Link className="text-link" to="/privacy">Как используются данные</Link></p>
      <Notice>{disclaimer}</Notice>
      <Checkbox
        className="screening-consent"
        isSelected={draft.accepted}
        isDisabled={pending}
        onChange={accepted => onDraftChange(accepted ? { ...draft, accepted } : emptyScreeningDraft)}
        isRequired
      >
        <span className="checkbox-mark" aria-hidden="true"><Check size={16} strokeWidth={2.5} /></span>
        {confirmation}
      </Checkbox>
      {error && <p className="screening-error" role="alert">Не удалось начать анкету. Попробуйте ещё раз.</p>}
      <div className="screening-actions">
        <Button className="action-link primary" isDisabled={!draft.accepted || pending} onPress={start}>
          {pending ? 'Открываем анкету…' : draft.result ? 'Открыть результат' : 'Начать анкету'}
        </Button>
      </div>
    </>
  )
}

function QuestionStep({ disclaimer, draft, onDraftChange, questions }: Omit<ScreeningProps, 'title'> & { questions: Question[] }) {
  const { step } = useParams()
  const index = step === undefined ? 0 : questions.findIndex((_, position) => step === String(position + 1))
  const token = draft.sessionToken
  if (!draft.accepted || !token || !questions[index]) return <Navigate to="/screening" replace />
  if (draft.result) return <Navigate to="/screening/finish" replace />

  const unanswered = questions.findIndex(question => question.required && draft.answers[question.code] === undefined)
  if (unanswered >= 0 && unanswered < index) return <Navigate to={questionPath(unanswered)} replace />

  return <QuestionForm key={questions[index].code} {...{ disclaimer, draft, onDraftChange, questions, index, token }} />
}

function QuestionForm({ disclaimer, draft, onDraftChange, questions, index, token }: Omit<ScreeningProps, 'title'> & {
  questions: Question[]
  index: number
  token: string
}) {
  const navigate = useNavigate()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(false)
  const question = questions[index]
  const answer = draft.answers[question.code] ?? null
  const position = index + 1
  const isLast = position === questions.length
  const back = index === 0 ? '/screening' : questionPath(index - 1)

  async function next(event: FormEvent) {
    event.preventDefault()
    if (pending || (question.required && answer === null)) return

    setPending(true)
    setError(false)
    try {
      const saved = answer === null ? null : await saveAnswer(token, question.code, answer)
      if (saved?.is_red_flag_triggered || isLast) {
        const result = await completeSession(token)
        onDraftChange({ ...draft, result })
        navigate('/screening/finish')
      } else {
        navigate(questionPath(position))
      }
    } catch {
      setError(true)
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <ProgressBar className="question-progress" aria-label="Прогресс анкеты" value={position}
        maxValue={questions.length} valueLabel={`Вопрос ${position} из ${questions.length}`}>
        {({ percentage, valueText }) => (
          <>
            <span aria-hidden="true">{valueText}</span>
            <span className="progress-track" aria-hidden="true"><span style={{ width: `${percentage}%` }} /></span>
          </>
        )}
      </ProgressBar>
      <h2 id="screening-step-heading" tabIndex={-1}>{question.text}</h2>
      <Form onSubmit={next}>
        <RadioGroup aria-labelledby="screening-step-heading" className="question-options" name={question.code}
          isRequired={question.required} isDisabled={pending} value={answer}
          onChange={value => onDraftChange({ ...draft, answers: { ...draft.answers, [question.code]: value } })}>
          {question.choices.map(({ value, label }) => (
            <Radio className="question-option" key={value} value={value}>
              <span className="radio-mark" aria-hidden="true" />
              {label}
            </Radio>
          ))}
        </RadioGroup>
        <Notice>{disclaimer}</Notice>
        {error && <p className="screening-error" role="alert">Не удалось сохранить ответ или получить результат. Попробуйте ещё раз.</p>}
        <div className="screening-actions">
          {!pending && <Link className="action-link" to={back}>{index === 0 ? 'К вступлению' : 'Назад'}</Link>}
          <Button className="action-link primary" type="submit" isDisabled={pending || (question.required && answer === null)}>
            {pending ? 'Сохраняем ответ…' : isLast ? 'Получить результат' : 'Далее'}
          </Button>
        </div>
      </Form>
    </>
  )
}
