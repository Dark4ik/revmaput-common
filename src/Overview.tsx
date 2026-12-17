import { useContext, useEffect, useState } from 'react'
import { RiArrowRightLine, RiBookOpenLine, RiCalendarCheckLine, RiCalendarLine, RiFileList3Line, RiInformationLine, RiTimeLine, RiAddLine } from '@remixicon/react'
import { Account } from './Account'
import { useLocation } from 'react-router'
import { StatCards, type Stat } from '@/components/application/dashboard/stat-cards'
import { Accordion, AccordionItem } from '@/components/base/accordion/accordion'
import { Chip } from '@/components/base/badges/chip'
import { PortalButton, PortalLink } from './PortalUi'
import cover from './assets/screening-cover.webp'
import { localDate } from './diary/dates'
import type { DiaryEntries } from './diary/Diary'
import type { ScreeningDraft } from './screening/draft'

const headerDate = new Intl.DateTimeFormat('ru-RU', { weekday: 'long', month: 'long', day: 'numeric' })
const shortDate = new Intl.DateTimeFormat('ru-RU', { month: 'short', day: 'numeric', timeZone: 'UTC' })

function DiarySummary({ entries, today }: { entries: DiaryEntries; today: Date }) {
  const keys = Object.keys(entries).sort()
  const latest = keys.at(-1)
  const monday = new Date(today)
  monday.setDate(today.getDate() - (today.getDay() + 6) % 7)
  const sunday = new Date(monday)
  sunday.setDate(monday.getDate() + 6)
  const firstDay = localDate(monday)
  const lastDay = localDate(sunday)
  const count = keys.filter(date => date >= firstDay && date <= lastDay).length

  const stats: Stat[] = [
    { icon: RiCalendarCheckLine, label: 'Дней с записями', value: `${count} из 7`, delta: 'На этой неделе', deltaColor: 'neutral' },
    { icon: RiTimeLine, label: 'Последняя запись', value: latest ? shortDate.format(new Date(`${latest}T00:00:00Z`)) : 'Пока нет' },
  ]

  return (
    <section className="portal-panel summary-panel" aria-labelledby="summary-heading">
      <div className="panel-heading">
        <h2 id="summary-heading">Дневник симптомов</h2>
        <PortalLink to="/account" trailingIcon={RiArrowRightLine}>Открыть</PortalLink>
      </div>
      <StatCards stats={stats} columns={2} className="diary-stats" />
    </section>
  )
}

function Help({ disclaimer }: { disclaimer: string }) {
  const { hash, key } = useLocation()
  const [expanded, setExpanded] = useState<Set<string | number>>(new Set(['screening']))
  useEffect(() => {
    if (hash === '#how') setExpanded(current => new Set([...current, 'screening']))
  }, [hash, key])

  return (
    <section className="portal-panel help-panel" aria-labelledby="how">
      <h2 id="how" tabIndex={-1}>Справка</h2>
      <Accordion variant="divided" expandedKeys={expanded} onExpandedChange={setExpanded}>
        <AccordionItem id="screening" title="Как проходит анкета" icon={RiFileList3Line}>
          <ol className="help-steps">
            <li>Ответьте на вопросы о симптомах.</li>
            <li>Посмотрите результат и пояснение.</li>
            <li>Обсудите результат с врачом.</li>
          </ol>
        </AccordionItem>
        <AccordionItem id="about" title="О сервисе" icon={RiInformationLine}>
          <p>{disclaimer}</p>
          <div className="policy-links">
            <PortalLink to="/privacy">Политика конфиденциальности</PortalLink>
            <PortalLink to="/terms">Пользовательское соглашение</PortalLink>
          </div>
        </AccordionItem>
      </Accordion>
    </section>
  )
}

export function Overview({ draft, entries, disclaimer }: { draft: ScreeningDraft; entries: DiaryEntries; disclaimer: string }) {
  const { user } = useContext(Account)
  const today = new Date(localDate() + 'T12:00')
  const hasResult = Boolean(draft.result)
  const hasStarted = Boolean(draft.sessionToken)

  return (
    <div className="portal-page overview-page">
      <header className="page-heading overview-heading">
        <div>
          <time className="overview-date" dateTime={localDate(today)}>
            <RiCalendarLine aria-hidden="true" />{headerDate.format(today)}
          </time>
          <h1>Обзор</h1>
        </div>
        <PortalButton to="/account" variant="secondary" leadingIcon={RiAddLine}>{user ? 'Мой дневник' : 'Добавить запись'}</PortalButton>
      </header>
      <div className="dashboard-grid">
        <section className="portal-panel screening-summary" aria-labelledby="screening-summary-heading">
          <div className="panel-heading">
            <span className="panel-icon"><RiFileList3Line aria-hidden="true" /></span>
            <Chip color={hasResult ? 'lime' : 'neutral'}>{hasResult ? 'Пройдена' : hasStarted ? 'В процессе' : 'Учебная анкета'}</Chip>
          </div>
          <div>
            <h2 id="screening-summary-heading">Анкета о симптомах</h2>
            <p>{hasResult ? 'Вернитесь к баллам, пояснению и рекомендациям.' : 'Ответьте на вопросы о самочувствии, чтобы подготовиться к разговору с врачом.'}</p>
          </div>
          <PortalButton to={hasResult ? '/screening/finish' : '/screening'} trailingIcon={RiArrowRightLine}>
            {hasResult ? 'Открыть результат' : 'Открыть анкету'}
          </PortalButton>
        </section>
        <DiarySummary entries={entries} today={today} />
        <section className="portal-panel appointment-panel" aria-labelledby="appointment-heading">
          <img src={cover} alt="" width="840" height="560" fetchPriority="high" />
          <div>
            <h2 id="appointment-heading">Подготовка к приёму</h2>
            <p>К какому врачу обратиться и что взять с собой.</p>
            <div className="appointment-actions">
              <PortalButton to="/doctor-guide" variant="secondary" trailingIcon={RiArrowRightLine}>Открыть памятку</PortalButton>
              <PortalLink to="/library" variant="secondary" leadingIcon={RiBookOpenLine}>Библиотека знаний</PortalLink>
            </div>
          </div>
        </section>
        <Help disclaimer={disclaimer} />
      </div>
    </div>
  )
}
