import { useEffect, useState } from 'react'
import { Check, Info } from 'lucide-react'
import { Button, Checkbox, Form, ProgressBar, Radio, RadioGroup } from 'react-aria-components'
import { Link, Navigate, Route, Routes, useNavigate, useParams } from 'react-router'
import './screening.css'

const API_URL = 'http://127.0.0.1:8000' // Адрес вашего бэкенда

const confirmation = 'Я понимаю, что это не медицинская услуга и не диагноз'
const booleanChoices = [
  { value: 'yes', label: 'Да' },
  { value: 'no', label: 'Нет' },
] as const

type Choice = { value: string; label: string }
type Question = {
  code: string
  text: string
  required: boolean
  choices: readonly Choice[]
  interrupts: boolean
}

export type ScreeningDraft = {
  accepted: boolean
  answers: Partial<Record<string, string>>
}

export const emptyScreeningDraft: ScreeningDraft = { accepted: false, answers: {} }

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
  return (
    <p className="screening-notice">
      <Info size={20} aria-hidden="true" />
      {children}
    </p>
  )
}

export function Screening({ title, ...screenProps }: ScreeningProps) {
  const [questions, setQuestions] = useState<Question[]>([])
  const [sessionToken, setSessionToken] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // 1. Загружаем вопросы с бэкенда при старте
  useEffect(() => {
    fetch(`${API_URL}/screening/questions`)
      .then(res => {
        if (!res.ok) throw new Error('Ошибка загрузки вопросов')
        return res.json()
      })
      .then(data => {
        // Преобразуем JSON с бэкенда в формат, который ждет фронтенд
        const mappedQuestions = data.blocks.flatMap((block: any) =>
          block.questions.map((q: any) => ({
            code: q.code,
            text: q.text,
            required: q.required,
            // Если есть options, берем их, иначе стандартные Да/Нет
            choices: q.options ? q.options.map((o: any) => ({ value: o.value, label: o.label })) : booleanChoices,
            // Проверяем, является ли вопрос красным флагом
            interrupts: q.red_flag === true || block.red_flag === true
          }))
        )
        setQuestions(mappedQuestions)
        setLoading(false)
      })
      .catch(err => {
        console.error(err)
        setError('Не удалось подключиться к серверу. Убедитесь, что бэкенд запущен.')
        setLoading(false)
      })
  }, [])

  // 2. Создаем сессию
  const startSession = async () => {
    try {
      const res = await fetch(`${API_URL}/screening/sessions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source: 'web_guest' })
      })
      if (!res.ok) throw new Error('Ошибка создания сессии')
      const data = await res.json()
      setSessionToken(data.session_token)
      return true
    } catch (err) {
      console.error(err)
      setError('Не удалось создать сессию на сервере.')
      return false
    }
  }

  if (loading) return <div className="content-width page"><p>Загрузка вопросов...</p></div>
  if (error) return <div className="content-width page"><p style={{ color: 'red' }}>{error}</p></div>

  return (
    <div className="content-width page">
      <h1>{title}</h1>
      <div className="surface screening-panel">
        <Routes>
          <Route index element={<Introduction {...screenProps} onStartSession={startSession} />} />
          <Route
            path="question/:step?"
            element={<QuestionStep {...screenProps} questions={questions} sessionToken={sessionToken} />}
          />
          <Route
            path="finish"
            element={<Finish draft={screenProps.draft} questions={questions} sessionToken={sessionToken} />}
          />
          <Route path="*" element={<Navigate to="/screening" replace />} />
        </Routes>
      </div>
    </div>
  )
}

function Introduction({ disclaimer, draft, onDraftChange, onStartSession }: Omit<ScreeningProps, 'title'> & { onStartSession: () => Promise<boolean> }) {
  const navigate = useNavigate()

  const handleStart = async () => {
    const success = await onStartSession()
    if (success) navigate(questionPath(0))
  }

  return (
    <>
      <h2>Перед началом</h2>
      <p className="screening-description">Анкета поможет описать симптомы, чтобы обсудить их с врачом. В учебной версии доступна часть анкеты.</p>
      <Notice>{disclaimer}</Notice>
      <Checkbox
        className="screening-consent"
        isSelected={draft.accepted}
        onChange={accepted => onDraftChange(accepted ? { ...draft, accepted } : emptyScreeningDraft)}
        isRequired
      >
        <span className="checkbox-mark" aria-hidden="true"><Check size={16} strokeWidth={2.5} /></span>
        {confirmation}
      </Checkbox>
      <div className="screening-actions">
        <Button className="action-link primary" isDisabled={!draft.accepted} onPress={handleStart}>
          Начать анкету
        </Button>
      </div>
    </>
  )
}

function QuestionStep({
  disclaimer, draft, onDraftChange, questions, sessionToken
}: Omit<ScreeningProps, 'title'> & { questions: Question[], sessionToken: string | null }) {
  const navigate = useNavigate()
  const { step } = useParams()
  const index = step === undefined ? 0 : questions.findIndex((_, position) => step === String(position + 1))
  const question = questions[index]
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (!draft.accepted || !question || !sessionToken) return <Navigate to="/screening" replace />

  const answer = draft.answers[question.code] ?? null
  const position = index + 1
  const isLast = position === questions.length
  const back = index === 0 ? '/screening' : questionPath(index - 1)

  // Отправка ответа на сервер
  const handleNext = async (event: React.FormEvent) => {
    event.preventDefault()
    if (question.required && !answer) return
    setIsSubmitting(true)

    try {
      const res = await fetch(`${API_URL}/screening/sessions/${sessionToken}/answers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question_code: question.code, value: answer })
      })

      const data = await res.json()

      // Если бэкенд говорит, что сработал красный флаг, или это был последний вопрос
      if (data.is_red_flag_triggered || isLast) {
        // Если это конец, можно вызвать /complete для сохранения итогов
        if (isLast || data.is_red_flag_triggered) {
           await fetch(`${API_URL}/screening/sessions/${sessionToken}/complete`, { method: 'POST' })
        }
        navigate('/screening/finish')
      } else {
        navigate(questionPath(position))
      }
    } catch (err) {
      console.error('Ошибка отправки:', err)
      alert('Не удалось сохранить ответ на сервере.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <>
      <ProgressBar
        className="question-progress"
        aria-label="Прогресс анкеты"
        value={position}
        maxValue={questions.length}
        valueLabel={`Вопрос ${position} из ${questions.length}`}
      >
        {({ percentage, valueText }) => (
          <>
            <span aria-hidden="true">{valueText}</span>
            <span className="progress-track" aria-hidden="true">
              <span style={{ width: `${percentage}%` }} />
            </span>
          </>
        )}
      </ProgressBar>
      <h2 id="screening-step-heading" tabIndex={-1}>{question.text}</h2>

      <Form key={question.code} onSubmit={handleNext}>
        <RadioGroup
          aria-labelledby="screening-step-heading"
          className="question-options"
          name={question.code}
          isRequired={question.required}
          value={answer}
          onChange={value => {
            onDraftChange({ ...draft, answers: { ...draft.answers, [question.code]: value } })
          }}
        >
          {question.choices.map(({ value, label }) => (
            <Radio className="question-option" key={value} value={value}>
              <span className="radio-mark" aria-hidden="true" />
              {label}
            </Radio>
          ))}
        </RadioGroup>

        <Notice>{disclaimer}</Notice>

        <div className="screening-actions">
          <Link className="action-link" to={back}>{index === 0 ? 'К вступлению' : 'Назад'}</Link>
          <Button
            className="action-link primary"
            type="submit"
            isDisabled={question.required && !answer || isSubmitting}
          >
            {isSubmitting ? 'Сохранение...' : (isLast ? 'Завершить' : 'Далее')}
          </Button>
        </div>
      </Form>
    </>
  )
}

function Finish({ draft, questions, sessionToken }: Pick<ScreeningProps, 'draft'> & { questions: Question[], sessionToken: string | null }) {
  if (!draft.accepted) return <Navigate to="/screening" replace />

  // Проверяем, был ли прерван из-за красного флага
  const interruptedAt = questions.findIndex(question => question.interrupts && draft.answers[question.code] === 'yes')
  const interrupted = interruptedAt !== -1
  const back = questionPath(interrupted ? interruptedAt : Math.max(0, questions.length - 1))

  return (
    <>
      <h2 id="screening-step-heading" tabIndex={-1}>
        {interrupted ? 'Требуется срочная консультация' : 'Вы ответили на все вопросы'}
      </h2>
      <p className="screening-description">
        {interrupted
          ? 'Один из ваших ответов указывает на необходимость срочного обращения к врачу (в течение 24-48 часов). Пожалуйста, не откладывайте визит.'
          : 'При необходимости можно вернуться и изменить ответы. Данные сохранены на сервере.'}
      </p>
      <Notice>
        {interrupted
          ? 'Это учебная версия. Она не определяет точный диагноз, но рекомендует обратиться за медицинской помощью.'
          : 'Это учебная версия. Она не оценивает состояние здоровья.'}
      </Notice>
      <div className="screening-actions">
        <Link className="action-link" to={back}>Вернуться к вопросу</Link>
        <Link className="action-link primary" to="/">На главную</Link>
      </div>
    </>
  )
}