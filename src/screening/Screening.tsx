import { useContext, useEffect, useState, type FormEvent } from 'react'
import { RiArrowLeftLine, RiArrowRightLine, RiFileList3Line } from '@remixicon/react'
import { Form, RadioGroup } from 'react-aria-components'
import { Navigate, Route, Routes, useNavigate, useParams } from 'react-router'
import { Button } from '@/components/base/buttons/button'
import { Checkbox } from '@/components/base/checkbox/checkbox'
import { Radio } from '@/components/base/radio/radio'
import { ProgressBar } from '@/components/base/progress/progress'
import { PortalButton, PortalLink, PortalNotice } from '../PortalUi'
import { completeSession, createSession, loadQuestions, saveAnswer, type Question, type QuestionBlock } from './api'
import { emptyScreeningDraft, type ScreeningDraft } from './draft'
import { Account } from '../Account'
import { Result } from './Result'
import { compactLabel, statements } from './statements'

const confirmation = 'Я понимаю, что анкета не заменяет консультацию врача'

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
  const [blocks, setBlocks] = useState<QuestionBlock[]>([])
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const { draft, disclaimer, onDraftChange } = screenProps

  useEffect(() => {
    const request = new AbortController()
    loadQuestions(request.signal).then(data => {
      if (data.length === 0) throw new Error('Empty questionnaire')
      if (!request.signal.aborted) setBlocks(data)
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
        ) : blocks.length === 0 ? (
          <div role="status">
            <p>Загружаем вопросы…</p>
            <ProgressBar className="mt-3" isIndeterminate aria-label="Загрузка вопросов" />
          </div>
        ) : (
          <Routes>
            <Route index element={<Introduction {...screenProps} />} />
            <Route path="question/:step?" element={<QuestionStep {...screenProps} blocks={blocks} />} />
            <Route path="finish" element={draft.result && draft.sessionToken ? (
              <Result token={draft.sessionToken} result={draft.result} disclaimer={disclaimer} onRestart={() => onDraftChange(emptyScreeningDraft)} />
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

  const { user } = useContext(Account)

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
      navigate(questionPath(draft.step))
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
          <p>4 этапа, 22 вопроса. Используйте вымышленные ответы. {user ? 'Результат сохранится в вашем кабинете.' : 'После анкеты можно войти и сохранить результат.'}</p>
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
          {pending ? 'Открываем анкету…' : draft.result ? 'Открыть результат' : draft.sessionToken ? 'Продолжить анкету' : 'Начать анкету'}
        </Button>
      </div>
    </>
  )
}

type StepProps = Omit<ScreeningProps, 'title' | 'disclaimer'> & { blocks: QuestionBlock[] }

function QuestionStep(props: StepProps) {
  const { step = '1' } = useParams()
  const { draft, blocks } = props
  const index = Number(step) - 1
  if (!draft.accepted || !draft.sessionToken) return <Navigate to="/screening" replace />
  if (draft.result) return <Navigate to="/screening/finish" replace />
  if (!blocks[index] || index > draft.step) return <Navigate to={questionPath(draft.step)} replace />
  return <BlockForm key={index} {...props} index={index} token={draft.sessionToken} />
}

function isBinary({ choices }: Question) {
  return choices.length === 2 && choices.some(c => c.value === 'yes') && choices.some(c => c.value === 'no')
}

function BlockForm({ draft, onDraftChange, blocks, index, token }: StepProps & { index: number; token: string }) {
  const navigate = useNavigate()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(false)
  const [highlighted, setHighlighted] = useState<string>()
  const { title, code, questions } = blocks[index]
  const last = index === blocks.length - 1
  const checks = questions.filter(isBinary)
  const choices = questions.filter(q => !isBinary(q))
  const missing = choices.find(q => q.required && !draft.answers[q.code])
  const urgent = code === 'V' && questions.find(q => draft.answers[q.code] === 'yes')

  async function submit(current: ScreeningDraft, immediate?: string) {
    if (pending) return
    setPending(true)
    setError(false)
    try {
      // A red flag closes the server session immediately. Never queue other answers after it.
      for (const q of questions) {
        if (immediate && immediate !== q.code) continue
        // The API requires explicit negatives, including when a check is cleared on a previous step.
        const value = current.answers[q.code] ?? (isBinary(q) ? 'no' : undefined)
        if (!value) continue
        const saved = await saveAnswer(token, q.code, value)
        if (saved.is_red_flag_triggered) {
          const result = await completeSession(token)
          onDraftChange({ ...current, result })
          navigate('/screening/finish')
          return
        }
      }
      if (last) {
        const result = await completeSession(token)
        onDraftChange({ ...current, result })
        navigate('/screening/finish')
      } else {
        onDraftChange({ ...current, step: index + 1 })
        navigate(questionPath(index + 1))
      }
    } catch {
      setError(true)
    } finally {
      setPending(false)
    }
  }

  function next(event: FormEvent) {
    event.preventDefault()
    if (urgent) return void submit(draft, urgent.code)
    if (missing) {
      setHighlighted(missing.code)
      // Wait until the inline hint is present before focusing and centering the whole group.
      requestAnimationFrame(() => {
        const field = document.getElementById('row-' + missing.code)
        field?.querySelector<HTMLInputElement>('input[type="radio"]')?.focus({ preventScroll: true })
        field?.scrollIntoView({ block: 'center', inline: 'nearest' })
      })
      return
    }
    void submit(draft)
  }

  function choose(question: string, value: string) {
    if (question === highlighted) setHighlighted(undefined)
    const current = { ...draft, step: index, answers: { ...draft.answers, [question]: value } }
    onDraftChange(current)
    if (code === 'V' && value === 'yes') void submit(current, question)
  }

  return (
    <>
      <ProgressBar className="question-progress" label={`Этап ${index + 1} из ${blocks.length}`}
        value={index + 1} maxValue={blocks.length} showValueLabel={false} />
      <h2 id="screening-step-heading" tabIndex={-1}>{title}</h2>
      <Form onSubmit={next} validationBehavior="aria" className="block-form">
        {checks.length > 0 && (
          <fieldset className="symptom-list">
            <legend>{code === 'G' ? 'Отметьте, что к вам относится' : 'Отметьте, что наблюдаете у себя'}</legend>
            <p className="check-hint" id="check-hint">
              {code === 'V' ? 'Если отметить любой пункт, сразу откроется результат.' : 'Без галочки — ответ «Нет».'}
            </p>
            {checks.map(q => (
              <Checkbox key={q.code} name={q.code} id={'row-' + q.code} className="symptom-check"
                aria-describedby={code === 'V' ? 'check-hint' : undefined}
                isSelected={draft.answers[q.code] === 'yes'} isDisabled={pending || Boolean(urgent)}
                onChange={checked => choose(q.code, checked ? 'yes' : 'no')}>
                {statements.get(q.text) ?? q.text}
              </Checkbox>
            ))}
          </fieldset>
        )}
        {choices.map(q => (
          <div className="question-row" id={'row-' + q.code} key={q.code} data-missing={highlighted === q.code || undefined}>
            <p id={'question-' + q.code}>{compactLabel(q.text)}</p>
            {highlighted === q.code && (
              <span className="question-hint" id="missing-answer" role="alert">Выберите один вариант</span>
            )}
            <RadioGroup aria-labelledby={'question-' + q.code} name={q.code}
              isInvalid={highlighted === q.code} aria-describedby={highlighted === q.code ? 'missing-answer' : undefined}
              className={'question-options' + (q.choices.some(item => compactLabel(item.label).length > 24) ? ' long-options' : '')}
              isRequired={q.required} isDisabled={pending || Boolean(urgent)} value={draft.answers[q.code] ?? null}
              onChange={value => choose(q.code, value)}>
              {q.choices.map(({ value, label }) => (
                <Radio className="question-option" key={value} value={value}>{compactLabel(label)}</Radio>
              ))}
            </RadioGroup>
          </div>
        ))}
        {error && <p className="screening-error" role="alert">{urgent ? 'Обратитесь за срочной медицинской помощью. ' : ''}Не удалось сохранить ответы. Попробуйте ещё раз.</p>}
        <div className="screening-actions">
          {!pending && !urgent && <PortalButton variant="secondary" to={index === 0 ? '/screening' : questionPath(index - 1)}
            leadingIcon={RiArrowLeftLine}>{index === 0 ? 'К вступлению' : 'Назад'}</PortalButton>}
          <Button type="submit" disabled={pending} trailingIcon={RiArrowRightLine}>
            {pending ? 'Сохраняем…' : urgent ? 'Повторить' : missing ? 'К пропущенному вопросу' : last ? 'Получить результат' : code === 'V' ? 'Ничего из этого' : 'Далее'}
          </Button>
        </div>
      </Form>
    </>
  )
}
