import { useContext, useRef, useState, type FormEvent } from 'react'
import { RiCalendarLine, RiFileList3Line, RiPencilLine, RiSave3Line } from '@remixicon/react'
import { Accordion, AccordionItem } from '@/components/base/accordion/accordion'
import { Button } from '@/components/base/buttons/button'
import { Checkbox } from '@/components/base/checkbox/checkbox'
import { NumberField } from '@/components/base/number-field/number-field'
import { Textarea } from '@/components/base/textarea/textarea'
import { Account, AccountHeader, ResultHistory, type SavedResult } from '../Account'
import { Calendar } from './Calendar'
import { PortalNotice } from '../PortalUi'
import { localDate } from './dates'

const numericFields = [
  { name: 'stiffness', label: 'Утренняя скованность (минуты)', max: 1440 },
  { name: 'pain', label: 'Боль', max: 10, hint: '0 — нет боли, 10 — самая сильная боль' },
  { name: 'fatigue', label: 'Усталость', max: 10, hint: '0 — нет усталости, 10 — очень сильная усталость' },
  { name: 'swollen', label: 'Число припухших суставов', max: 32767 },
  { name: 'painful', label: 'Число болезненных суставов', max: 32767 },
] as const

type NumericField = (typeof numericFields)[number]['name']

export type DiaryEntry = Record<NumericField, number | null> & {
  date: string
  flare: boolean
  notes: string
}

export type DiaryEntries = Partial<Record<string, DiaryEntry>>

const dateFormat = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'long', timeZone: 'UTC' })

type DiaryProps = {
  onOpen: (result: SavedResult) => void
  entries: DiaryEntries
  onSave: (entry: DiaryEntry) => Promise<void>
}

function DiaryHistory({ entries, onEdit }: {
  entries: DiaryEntries
  onEdit: (entry: DiaryEntry) => void
}) {
  const sorted = Object.values(entries)
    .filter((entry): entry is DiaryEntry => entry !== undefined)
    .sort((first, second) => second.date.localeCompare(first.date))

  return (
    <section className="portal-panel diary-panel" aria-labelledby="diary-history-heading">
      <h2 id="diary-history-heading">История записей</h2>
      {sorted.length === 0 ? (
        <div className="diary-empty">
          <RiFileList3Line aria-hidden="true" />
          <p>Пока нет записей</p>
          <p>Добавьте первую запись, чтобы увидеть её здесь.</p>
        </div>
      ) : (
        <Accordion className="diary-history" variant="divided" allowsMultipleExpanded>
          {sorted.map(entry => {
            const formattedDate = dateFormat.format(new Date(`${entry.date}T00:00:00Z`))
            return (
              <AccordionItem key={entry.date} id={entry.date} title={<time dateTime={entry.date}>{formattedDate}</time>} icon={RiCalendarLine}>
                  <dl className="diary-entry">
                    {numericFields.map(({ name, label }) => {
                      const value = entry[name]
                      if (value === null) return null
                      return (
                        <div key={name}>
                          <dt>{label}</dt>
                          <dd>{name === 'pain' || name === 'fatigue' ? `${value} из 10` : value}</dd>
                        </div>
                      )
                    })}
                    <div><dt>Обострение</dt><dd>{entry.flare ? 'Да' : 'Нет'}</dd></div>
                  </dl>
                  {entry.notes && (
                    <div className="diary-notes">
                      <h3>Заметки</h3>
                      <p>{entry.notes}</p>
                    </div>
                  )}
                  <Button variant="secondary" leadingIcon={RiPencilLine} onClick={() => onEdit(entry)}>
                    Изменить запись
                  </Button>
              </AccordionItem>
            )
          })}
        </Accordion>
      )}
    </section>
  )
}

export function Diary({ entries, onSave, onOpen }: DiaryProps) {
  const { user } = useContext(Account)
  const [date, setDate] = useState(localDate)
  const [saving, setSaving] = useState(false)
  const [status, setStatus] = useState('')
  const formHeading = useRef<HTMLHeadingElement>(null)
  const editing = entries[date]
  const since = user ? new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Moscow' }).format(new Date(user.since)) : localDate()

  function selectDay(value: string) {
    if (saving) return
    setStatus('')
    setDate(value)
    if (window.innerWidth < 1104) formHeading.current?.scrollIntoView({ block: 'start' })
    formHeading.current?.focus({ preventScroll: true })
  }

  async function saveEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return
    const fields = new FormData(event.currentTarget)
    const readNumber = (name: NumericField) => {
      const value = fields.get(name)
      return typeof value === 'string' && value !== '' ? Number(value) : null
    }
    const entry = {
      date,
      pain: readNumber('pain'),
      fatigue: readNumber('fatigue'),
      stiffness: readNumber('stiffness'),
      swollen: readNumber('swollen'),
      painful: readNumber('painful'),
      flare: fields.has('flare'),
      notes: String(fields.get('notes') ?? '').trim(),
    }
    if (!entry.flare && !entry.notes && numericFields.every(field => entry[field.name] === null)) {
      setStatus('Заполните хотя бы одно поле.')
      return
    }
    setSaving(true)
    setStatus('')
    try {
      await onSave(entry)
      setStatus('Запись сохранена.')
    } catch {
      setStatus('Не удалось сохранить запись. Проверьте подключение и повторите попытку.')
    } finally { setSaving(false) }
  }

  return (
    <div className="portal-page diary-page">
      <AccountHeader />
      <div className="diary-layout">
        <Calendar date={date} entries={entries} since={since} onSelect={selectDay} />
        <section className="portal-panel diary-panel day-form" aria-labelledby="diary-form-heading">
          <h2 id="diary-form-heading" tabIndex={-1} ref={formHeading}>
            Дневник · {dateFormat.format(new Date(date + 'T00:00:00Z'))}
          </h2>
          <form className="diary-form" autoComplete="off" onSubmit={saveEntry}>
            <div className="diary-fields" key={date}>
              {numericFields.map(field => (
                <NumberField
                  key={field.name}
                  label={field.label}
                  name={field.name}
                  defaultValue={editing?.[field.name] ?? undefined}
                  minValue={0}
                  maxValue={field.max}
                  step={1}
                  placeholder="Не указано"
                  hint={'hint' in field ? field.hint : undefined}
                />
              ))}
              <Checkbox className="diary-wide min-h-10" name="flare" defaultSelected={editing?.flare ?? false}>Было обострение</Checkbox>
              <Textarea className="diary-wide" name="notes" label="Заметки" rows={3} maxLength={2000} defaultValue={editing?.notes ?? ''} />
            </div>
            <div className="diary-actions">
              <Button leadingIcon={RiSave3Line} type="submit" disabled={saving}>
                {saving ? 'Сохраняем…' : editing ? 'Сохранить изменения' : 'Сохранить запись'}
              </Button>
            </div>
            <div className="diary-status" role="status">{status && <p>{status}</p>}</div>
          </form>
        </section>
        <div className="diary-side">
          {user && <ResultHistory onOpen={onOpen} />}
          <DiaryHistory entries={entries} onEdit={entry => selectDay(entry.date)} />
          <PortalNotice title="Учебный дневник">Используйте вымышленные данные.</PortalNotice>
        </div>
      </div>
    </div>
  )
}
