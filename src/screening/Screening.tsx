import { useEffect, useState, type FormEvent } from 'react'
import { RiArrowLeftLine, RiArrowRightLine, RiFileList3Line } from '@remixicon/react'
import { Form } from 'react-aria-components'
import { Navigate, Route, Routes, useNavigate, useParams } from 'react-router'
import { Button } from '@/components/base/buttons/button'
import { Checkbox } from '@/components/base/checkbox/checkbox'
import { ProgressBar } from '@/components/base/progress/progress'
import { RadioCard } from '@/components/base/radio/radio-card'
import { RadioGroup } from '@/components/base/radio/radio'
import { PortalButton, PortalLink, PortalNotice } from '../PortalUi'
import { completeSession, createSession, loadQuestions, saveAnswer, type Question } from './api'
import { emptyScreeningDraft, type ScreeningDraft } from './draft'
import { Result } from './Result'

const confirmation = 'Я понимаю, что это не медицинская услуга и не диагноз'

type ScreeningProps = {
  title: string
  disclaimer: string
  draft: ScreeningDraft
  onDraftChange: (draft: ScreeningDraft) => void
}

function questionPath(index: number) {
  return index === 0 ? '/screening/question' : `/screening/question/${index + 1}`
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
    <div className="portal-page reading-page">
      <header className="page-heading"><h1>{title}</h1></header>
      <div className="portal-panel screening-panel">
        {loadError ? (
          <>
            <p role="alert">Не удалось загрузить анкету.</p>
            <div className="screening-actions">
              <Button variant="secondary" onClick={() => {
                setLoadError(false)
                setAttempt(value => value + 1)
              }}>Попробовать ещё раз</Button>
            </div>
          </>
        ) : questions.length === 0 ? (
          <div role="status">
            <p>Загружаем вопросы…</p>
            <ProgressBar className="mt-3" isIndeterminate aria-label="Загрузка вопросов" />
          </div>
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
      <div className="step-header">
        <span className="panel-icon"><RiFileList3Line aria-hidden="true" /></span>
        <div>
          <h2>Перед началом</h2>
          <p>Используйте вымышленные ответы. Анкета сохранит их в гостевой сессии.</p>
        </div>
      </div>
      <PortalNotice title="Об анкете">{disclaimer}</PortalNotice>
      <p className="screening-privacy">Для пояснения результата сервис может отправить итоговые баллы в GigaChat. <PortalLink to="/privacy">Как используются данные</PortalLink></p>
      <Checkbox
        className="screening-consent mt-4"
        isSelected={draft.accepted}
        isDisabled={pending}
        onChange={accepted => onDraftChange(accepted ? { ...draft, accepted } : emptyScreeningDraft)}
        isRequired
      >
        {confirmation}
      </Checkbox>
      {error && <p className="screening-error" role="alert">Не удалось начать анкету. Попробуйте ещё раз.</p>}
      <div className="screening-actions">
        <Button disabled={!draft.accepted || pending} onClick={start} trailingIcon={RiArrowRightLine}>
          {pending ? 'Открываем анкету…' : draft.result ? 'Открыть результат' : 'Начать анкету'}
        </Button>
      </div>
    </>
  )
}

function QuestionStep({ draft, onDraftChange, questions }: Omit<ScreeningProps, 'title' | 'disclaimer'> & { questions: Question[] }) {
  const { step } = useParams()
  const index = step === undefined ? 0 : questions.findIndex((_, position) => step === String(position + 1))
  const token = draft.sessionToken
  if (!draft.accepted || !token || !questions[index]) return <Navigate to="/screening" replace />
  if (draft.result) return <Navigate to="/screening/finish" replace />

  const unanswered = questions.findIndex(question => question.required && draft.answers[question.code] === undefined)
  if (unanswered >= 0 && unanswered < index) return <Navigate to={questionPath(unanswered)} replace />

  return <QuestionForm key={questions[index].code} {...{ draft, onDraftChange, questions, index, token }} />
}

function QuestionForm({ draft, onDraftChange, questions, index, token }: Omit<ScreeningProps, 'title' | 'disclaimer'> & {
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
      <ProgressBar className="question-progress" label="Прогресс анкеты" value={position}
        maxValue={questions.length} valueLabel={`Вопрос ${position} из ${questions.length}`} />
      <h2 id="screening-step-heading" tabIndex={-1}>{question.text}</h2>
      <Form onSubmit={next}>
        <RadioGroup aria-labelledby="screening-step-heading" className="question-options" name={question.code}
          isRequired={question.required} isDisabled={pending} value={answer}
          onChange={value => onDraftChange({ ...draft, answers: { ...draft.answers, [question.code]: value } })}>
          {question.choices.map(({ value, label }) => (
            <RadioCard className="question-option" key={value} value={value} title={label} />
          ))}
        </RadioGroup>
        {error && <p className="screening-error" role="alert">Не удалось сохранить ответ или получить результат. Попробуйте ещё раз.</p>}
        <div className="screening-actions">
          {!pending && <PortalButton variant="secondary" to={back} leadingIcon={RiArrowLeftLine}>{index === 0 ? 'К вступлению' : 'Назад'}</PortalButton>}
          <Button type="submit" disabled={pending || (question.required && answer === null)} trailingIcon={RiArrowRightLine}>
            {pending ? 'Сохраняем ответ…' : isLast ? 'Получить результат' : 'Далее'}
          </Button>
        </div>
      </Form>
    </>
  )
}
