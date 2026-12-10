import { useEffect, useRef, useState, type FormEvent } from 'react'
import { RiCalendarLine, RiFileList3Line, RiPencilLine, RiSave3Line } from '@remixicon/react'
import { Accordion, AccordionItem } from '@/components/base/accordion/accordion'
import { Button } from '@/components/base/buttons/button'
import { Checkbox } from '@/components/base/checkbox/checkbox'
import { HintText } from '@/components/base/input/hint-text'
import { InputBase, TextField } from '@/components/base/input/input'
import { Label } from '@/components/base/input/label'
import { NumberField } from '@/components/base/number-field/number-field'
import { Textarea } from '@/components/base/textarea/textarea'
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
  title: string
  entries: DiaryEntries
  onSave: (entry: DiaryEntry, previousDate: string | null) => void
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

export function Diary({ title, entries, onSave }: DiaryProps) {
  const [date, setDate] = useState(localDate)
  const [editing, setEditing] = useState<DiaryEntry | null>(null)
  const [status, setStatus] = useState('')
  const formHeading = useRef<HTMLHeadingElement>(null)
  const conflictingEntry = editing?.date !== date ? entries[date] : undefined

  useEffect(() => {
    if (editing) formHeading.current?.focus()
  }, [editing])

  function editEntry(entry: DiaryEntry) {
    setStatus('')
    setEditing(entry)
    setDate(entry.date)
    if (editing === entry) formHeading.current?.focus()
  }

  function saveEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!date || conflictingEntry) return

    const fields = new FormData(event.currentTarget)
    const readNumber = (name: NumericField) => {
      const value = fields.get(name)
      return typeof value === 'string' && value !== '' ? Number(value) : null
    }
    onSave({
      date,
      pain: readNumber('pain'),
      fatigue: readNumber('fatigue'),
      stiffness: readNumber('stiffness'),
      swollen: readNumber('swollen'),
      painful: readNumber('painful'),
      flare: fields.has('flare'),
      notes: String(fields.get('notes') ?? '').trim(),
    }, editing?.date ?? null)

    event.currentTarget.reset()
    setDate(localDate())
    setStatus(editing ? 'Изменения сохранены.' : 'Запись добавлена в историю.')
    setEditing(null)
  }

  return (
    <div className="portal-page diary-page">
      <header className="page-heading"><h1>{title}</h1></header>
      <div className="diary-layout">
        <section className="portal-panel diary-panel" aria-labelledby="diary-form-heading">
          <h2 id="diary-form-heading" tabIndex={-1} ref={formHeading}>{editing ? 'Изменить запись' : 'Новая запись'}</h2>
          <form className="diary-form" autoComplete="off" onSubmit={saveEntry}>
            <div className="diary-fields" key={editing?.date ?? 'new'}>
              <div className="diary-wide diary-date">
                <TextField type="date" isRequired value={date} onChange={value => { setDate(value); setStatus('') }}>
                  <Label>Дата записи</Label>
                  <InputBase min="0001-01-01" max="9999-12-31" />
                  <HintText>Одна запись на день.</HintText>
                </TextField>
                {conflictingEntry && (
                  <div className="diary-conflict">
                    <p>За этот день уже есть запись.</p>
                    <Button variant="secondary" onClick={() => editEntry(conflictingEntry)}>Открыть запись</Button>
                  </div>
                )}
              </div>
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
              <Textarea className="diary-wide" name="notes" label="Заметки" rows={3} defaultValue={editing?.notes ?? ''} />
            </div>
            <div className="diary-actions">
              <Button leadingIcon={RiSave3Line} type="submit" disabled={Boolean(conflictingEntry)}>
                {editing ? 'Сохранить изменения' : 'Сохранить запись'}
              </Button>
              {editing && (
                <Button variant="secondary" onClick={() => {
                  setEditing(null)
                  setDate(localDate())
                  formHeading.current?.focus()
                }}>
                  Отмена
                </Button>
              )}
            </div>
            <div className="diary-status" role="status">{status && <p>{status}</p>}</div>
          </form>
        </section>
        <div className="diary-side">
          <DiaryHistory entries={entries} onEdit={editEntry} />
          <PortalNotice title="Учебный дневник">Используйте вымышленные данные. Записи хранятся до обновления вкладки.</PortalNotice>
        </div>
      </div>
    </div>
  )
}
