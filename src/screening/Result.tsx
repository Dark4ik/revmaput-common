import { Info } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { explainResult, type ScreeningResult } from './api'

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

export function Result({ result, disclaimer, onRestart }: {
  result: ScreeningResult
  disclaimer: string
  onRestart: () => void
}) {
  const urgent = result.level === 'red_flag' || result.red_flag_codes.length > 0
  const level = urgent ? 'red_flag' : result.level
  const presentation = levels[level]

  return (
    <div className="screening-result">
      <header className={`result-banner result-banner--${level}`}>
        <h2 id="screening-step-heading" tabIndex={-1}>{presentation.title}</h2>
        {!urgent && <p>Всего {points(result.total_score)}</p>}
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
        {!urgent && <Link className="text-link result-guide" to="/doctor-guide">К какому врачу и с чем идти</Link>}
      </section>
      <Explanation result={result} />
      <p className="screening-notice">
        <Info size={20} aria-hidden="true" />
        {disclaimer}
      </p>
      <div className="screening-actions">
        <Link className="action-link" to="/screening" onClick={onRestart}>Начать новую анкету</Link>
        <Link className="action-link primary" to="/">На главную</Link>
      </div>
    </div>
  )
}
