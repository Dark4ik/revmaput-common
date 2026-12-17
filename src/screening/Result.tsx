import { RiDownload2Line, RiArrowRightLine, RiCheckboxCircleLine, RiErrorWarningLine, RiShieldCrossLine } from '@remixicon/react'
import { useEffect, useState, useContext } from 'react'
import { Button } from '@/components/base/buttons/button'
import { Account, Login } from '../Account'
import { Chip } from '@/components/base/badges/chip'
import { PortalButton, PortalLink, PortalNotice } from '../PortalUi'
import { downloadResult, explainResult, type ScreeningResult } from './api'

const levels = {
  low: {
    title: 'Низкая настороженность',
    recommendation: 'Если симптомы сохраняются или усиливаются, обсудите их с терапевтом.',
  },
  medium: {
    title: 'Средняя настороженность',
    recommendation: 'Запишитесь к терапевту или ревматологу. На приёме расскажите, когда появились симптомы и как они менялись.',
  },
  high: {
    title: 'Высокая настороженность',
    recommendation: 'Запишитесь к ревматологу как можно скорее. Если записаться сложно, обратитесь к терапевту.',
  },
  red_flag: {
    title: 'Нужна срочная медицинская оценка',
    recommendation: 'Обратитесь за срочной медицинской помощью.',
  },
} as const

const blocks = [
  { code: 'A', title: 'Суставной синдром (блок А)' },
  { code: 'B', title: 'Системные проявления (блок Б)' },
  { code: 'G', title: 'Факторы риска (блок Г)' },
] as const

const plurals = new Intl.PluralRules('ru')
const pointLabels = { one: 'балл', few: 'балла', many: 'баллов', other: 'балла', two: 'балла', zero: 'баллов' }

function points(value: number) {
  return `${value} ${pointLabels[plurals.select(value)]}`
}

function Explanation({ result }: { result: ScreeningResult }) {
  const [message, setMessage] = useState<{ result: ScreeningResult; text: string }>()

  useEffect(() => {
    const controller = new AbortController()
    explainResult(result, controller.signal).then(
      text => {
        if (!controller.signal.aborted) setMessage({ result, text })
      },
      () => {
        if (!controller.signal.aborted) {
          setMessage({ result, text: 'Не удалось загрузить пояснение. Следующие шаги указаны выше.' })
        }
      },
    )
    return () => controller.abort()
  }, [result])

  return (
    <section className="result-section" aria-labelledby="result-explanation">
      <h3 id="result-explanation">Пояснение результата</h3>
      <p role="status">{message?.result === result ? message.text : 'Загружаем пояснение…'}</p>
    </section>
  )
}

function ExportButton({ token }: { token: string }) {
  const [state, setState] = useState<'idle' | 'pending' | 'done' | 'error'>('idle')
  async function download() {
    if (state === 'pending') return
    setState('pending')
    try {
      await downloadResult(token)
      setState('done')
    } catch {
      setState('error')
    }
  }
  return (
    <div className="export-result">
      <Button onClick={download} leadingIcon={RiDownload2Line} disabled={state === 'pending'}>
        {state === 'pending' ? 'Готовим PDF…' : 'Скачать результат (PDF)'}
      </Button>
      <p role="status">{state === 'error'
        ? 'Не удалось скачать PDF. Попробуйте ещё раз.'
        : state === 'done' ? 'Скачивание началось.' : 'В файле будут результаты анкеты. Сохраните его в безопасном месте.'}</p>
    </div>
  )
}

export function Result({ token, result, disclaimer, onRestart }: {
  token: string
  result: ScreeningResult
  disclaimer: string
  onRestart: () => void
}) {
  const { user, loading } = useContext(Account)
  const urgent = result.level === 'red_flag' || result.red_flag_codes.length > 0
  const level = urgent ? 'red_flag' : result.level
  const presentation = levels[level]
  const LevelIcon = level === 'low' ? RiCheckboxCircleLine : urgent ? RiShieldCrossLine : RiErrorWarningLine

  return (
    <div className="screening-result">
      <header className={`result-banner result-banner--${level}`}>
        <LevelIcon aria-hidden="true" />
        <div>
          <h2 id="screening-step-heading" tabIndex={-1}>{presentation.title}</h2>
          {!urgent && <Chip color={level === 'low' ? 'lime' : level === 'medium' ? 'yellow' : 'rose'}>Всего {points(result.total_score)}</Chip>}
        </div>
      </header>
      <section className="result-section" aria-labelledby="result-factors">
        <h3 id="result-factors">Что повлияло</h3>
        {urgent ? (
          <p>Один из ответов указал на симптом, который нужно срочно оценить очно.</p>
        ) : (
          <dl className="result-scores">
            {blocks.filter(block => Object.hasOwn(result.block_scores, block.code)).map(block => (
              <div key={block.code}>
                <dt>{block.title}</dt>
                <dd>{points(result.block_scores[block.code])}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
      <section className="result-section" aria-labelledby="result-next">
        <h3 id="result-next">Что делать дальше</h3>
        <p>{presentation.recommendation}</p>
        {!urgent && <PortalLink className="result-guide" to="/doctor-guide" trailingIcon={RiArrowRightLine}>К какому врачу и с чем идти</PortalLink>}
      </section>
      {!loading && <div className="result-account">
        {user ? <PortalLink to="/account" trailingIcon={RiArrowRightLine}>Мои анкеты</PortalLink> : <Login save />}
      </div>}
      <ExportButton token={token} />
      <Explanation result={result} />
      <PortalNotice title="Об анкете">{disclaimer}</PortalNotice>
      <div className="screening-actions">
        <PortalButton variant="secondary" to="/screening" onClick={onRestart}>Начать новую анкету</PortalButton>
        <PortalButton variant="secondary" to="/">На главную</PortalButton>
      </div>
    </div>
  )
}
