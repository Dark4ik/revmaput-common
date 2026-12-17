import { RiArrowLeftSLine, RiArrowRightSLine } from '@remixicon/react'
import { useState } from 'react'
import type { DiaryEntries } from './Diary'
import { localDate } from './dates'

const monthLabel = new Intl.DateTimeFormat('ru-RU', { month: 'long', year: 'numeric' })
const dayLabel = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' })

export function Calendar({ date, entries, since, onSelect }: {
  date: string; entries: DiaryEntries; since: string; onSelect: (date: string) => void
}) {
  const today = localDate()
  const [month, setMonth] = useState(() => new Date(date.slice(0,7) + '-01T12:00'))
  const year = month.getFullYear()
  const index = month.getMonth()
  const offset = (month.getDay() + 6) % 7
  const days = new Date(year, index + 1, 0).getDate()
  function shift(delta: number) { setMonth(new Date(year, index + delta, 1, 12)) }
  return <section className="portal-panel calendar" aria-label="Календарь дневника">
    <div className="month-switch">
      <button type="button" aria-label="Предыдущий месяц" onClick={() => shift(-1)}><RiArrowLeftSLine /></button>
      <h2 aria-live="polite">{monthLabel.format(month)}</h2>
      <button type="button" aria-label="Следующий месяц" disabled={localDate(month).slice(0,7) >= today.slice(0,7)} onClick={() => shift(1)}><RiArrowRightSLine /></button>
    </div>
    <div className="month-grid">
      {['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map(d => <span key={d}>{d}</span>)}
      {Array.from({ length: days }, (_, i) => {
        const day = new Date(year, index, i + 1, 12)
        const key = localDate(day)
        const state = entries[key] ? 'filled' : key < today && key >= since ? 'missed' : 'empty'
        return <button type="button" style={i === 0 ? { gridColumnStart: offset+1 } : undefined}
          key={key} data-day={key} data-state={state} aria-pressed={key === date}
          aria-current={key === today ? 'date' : undefined} disabled={key > today}
          aria-label={dayLabel.format(day) + (state === 'filled' ? ', есть запись' : state === 'missed' ? ', пропуск' : '')}
          onClick={() => onSelect(key)}>{i+1}</button>
      })}
    </div>
    <div className="month-legend">
      <span data-state="filled">Заполнено</span><span data-state="missed">Пропущено</span>
      <button type="button" onClick={() => { setMonth(new Date(today.slice(0,7) + '-01T12:00')); onSelect(today) }}>Сегодня</button>
    </div>
  </section>
}
