import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { RiArrowRightLine, RiBookOpenLine, RiFileList3Line, RiHeartPulseLine, RiHome4Line, RiQuestionLine, RiStickyNoteLine } from '@remixicon/react'
import { Link, Route, Routes, useLocation } from 'react-router'
import { DashboardSidebar, type DashboardNavItem } from '@/components/application/dashboard/dashboard-sidebar'
import { Breadcrumb, BreadcrumbItem } from '@/components/base/breadcrumb/breadcrumb'
import { ArticlePage } from './library/ArticlePage'
import { articles, topicFor, topics, preview } from './library/articles'
import libraryImage from './assets/library.webp'
import { PortalButton, PortalLink } from './PortalUi'
import type { DiaryEntries, DiaryEntry } from './diary/Diary'
import { Account, Admin, SessionButton, accountApi, type User, type SavedResult } from './Account'
import { emptyScreeningDraft } from './screening/draft'

const Overview = lazy(() => import('./Overview').then(module => ({ default: module.Overview })))
const Screening = lazy(() => import('./screening/Screening').then(module => ({ default: module.Screening })))
const Diary = lazy(() => import('./diary/Diary').then(module => ({ default: module.Diary })))

const pages = {
  '/': 'Обзор',
  '/screening': 'Скрининговая анкета',
  '/screening/finish': 'Завершение анкеты',
  '/account': 'Личный кабинет',
  '/admin': 'Администрирование',
  '/library': 'Библиотека знаний',
  '/doctor-guide': 'К какому врачу и с чем идти',
  '/privacy': 'Политика конфиденциальности',
  '/terms': 'Пользовательское соглашение',
} as const

const navigation = [
  { key: '/', label: 'Обзор', icon: RiHome4Line, href: '/' },
  { key: '/screening', label: 'Анкета', icon: RiFileList3Line, href: '/screening' },
  { key: '/account', label: 'Дневник', icon: RiStickyNoteLine, href: '/account' },
  { key: '/library', label: 'Библиотека', icon: RiBookOpenLine, href: '/library' },
] as const satisfies readonly DashboardNavItem[]

const disclaimer = 'Сервис носит информационный характер. Анкета не заменяет консультацию врача.'

function Brand() {
  return (
    <Link to="/" className="portal-brand">
      <span className="portal-brand-mark"><RiHeartPulseLine aria-hidden="true" /></span>
      РевмаПуть
    </Link>
  )
}

function Header() {
  const { pathname } = useLocation()
  const path = pathname.toLowerCase().replace(/\/+$/, '') || '/'
  const current = path.startsWith('/screening/') ? '/screening' : path
  const topic = topicFor(current)
  const label = topic?.title ?? pages[current as keyof typeof pages] ?? 'Страница не найдена'

  return (
    <header className="workspace-header">
      <div className="mobile-brand"><Brand /></div>
      <Breadcrumb aria-label="Хлебные крошки" className="workspace-breadcrumb">
        <BreadcrumbItem href="/" icon={RiHome4Line}>Портал</BreadcrumbItem>
        {(topic || current === '/doctor-guide') && <BreadcrumbItem href="/library">Библиотека</BreadcrumbItem>}
        <BreadcrumbItem current>{label}</BreadcrumbItem>
      </Breadcrumb>
      <div className="header-buttons">
        <PortalButton to="/#how" variant="secondary" className="help-button" leadingIcon={RiQuestionLine}>Справка</PortalButton>
        <SessionButton />
      </div>
    </header>
  )
}

function Navigation() {
  const { pathname } = useLocation()
  const current = pathname.toLowerCase().replace(/\/+$/, '') || '/'
  const section = current.startsWith('/screening/') ? '/screening' : current === '/doctor-guide' || topicFor(current) ? '/library' : current
  const currentKind = current === section ? 'page' : 'location'
  return (
    <>
      <div className="workspace-sidebar">
        <DashboardSidebar brand={<Brand />} items={navigation} selected={section} current={currentKind} />
      </div>
      <nav className="mobile-navigation" aria-label="Разделы сервиса">
        {navigation.map(({ href, label, icon }) => (
          <PortalButton
            key={href}
            to={href}
            variant="ghost"
            className="mobile-nav-link"
            leadingIcon={icon}
            aria-current={section === href ? currentKind : undefined}
          >{label}</PortalButton>
        ))}
      </nav>
    </>
  )
}

function SectionFrame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="portal-page reading-page">
      <header className="page-heading"><h1>{title}</h1></header>
      <div className="portal-panel reading-panel">{children}</div>
    </div>
  )
}

function Library() {
  return (
    <div className="portal-page">
      <header className="page-heading"><h1>{pages['/library']}</h1></header>
      <div className="library-grid">
        <section className="portal-panel library-feature" aria-labelledby="library-guide-title">
          <img src={libraryImage} alt="" width="420" height="315" />
          <div>
            <h2 id="library-guide-title">{pages['/doctor-guide']}</h2>
            <p>Как выбрать специалиста и подготовиться к приёму.</p>
            <PortalButton to="/doctor-guide" trailingIcon={RiArrowRightLine}>Открыть памятку</PortalButton>
          </div>
        </section>
        <section className="portal-panel library-topics" aria-labelledby="topics-title">
          <h2 id="topics-title">Заболевания</h2>
          {preview && <p>Материалы для медицинской рецензии</p>}
          <ul role="list">
            {topics.map(({ slug, title }) => (
              <li key={slug}>
                {articles[slug] ? (
                  <Link to={'/library/' + slug}>{title}<RiArrowRightLine aria-hidden="true" /></Link>
                ) : <span>{title}</span>}
              </li>
            ))}
          </ul>
          {topics.some(topic => !articles[topic.slug]) && <p>Статьи откроются после медицинской рецензии.</p>}
        </section>
      </div>
    </div>
  )
}

function DoctorGuide() {
  return (
    <SectionFrame title={pages['/doctor-guide']}>
      <article className="doctor-guide">
        <section>
          <h2>Когда нужна срочная помощь</h2>
          <p>Если сустав внезапно опух, стал горячим и болит, обратитесь за срочной медицинской помощью. Особенно важно сделать это, если поднялась температура, появился озноб или стало плохо.</p>
        </section>
        <section>
          <h2>Когда начать с терапевта</h2>
          <p>Если боль в суставах сохраняется, возвращается или мешает обычным делам, запишитесь к терапевту. На приёме врач осмотрит суставы и решит, нужна ли консультация другого специалиста.</p>
        </section>
        <section>
          <h2>Когда нужен ревматолог</h2>
          <p>Если врач подозревает, что суставы долго остаются воспалёнными, он может направить вас к ревматологу. Сообщите, если припухлость долго держится, затронуты несколько суставов или скованность заметнее по утрам.</p>
        </section>
        <section>
          <h2>Что подготовить к приёму</h2>
          <ul>
            <li>Запишите, когда появились симптомы, какие суставы беспокоят и сколько длится скованность после сна.</li>
            <li>Вспомните, что усиливает или облегчает симптомы и каким обычным делам они мешают.</li>
            <li>Возьмите список лекарств и результаты уже сделанных обследований, если они у вас есть.</li>
          </ul>
          <PortalLink to="/account">Открыть дневник симптомов</PortalLink>
        </section>
        <section>
          <h2>Что спросить у врача</h2>
          <ul>
            <li>Какие проявления важно отслеживать до следующего приёма?</li>
            <li>Нужны ли обследования или консультация другого специалиста?</li>
            <li>Когда прийти повторно и в каких случаях обращаться срочно?</li>
          </ul>
        </section>
        <p>{disclaimer}</p>
        <ul className="doctor-guide-sources" aria-label="Источники">
          <li><a className="article-link" href="https://www.nhs.uk/symptoms/joint-pain/">NHS о боли в суставах</a></li>
          <li><a className="article-link" href="https://www.nice.org.uk/guidance/ng100/chapter/Recommendations#referral-diagnosis-and-investigations">NICE о направлении к специалисту</a></li>
        </ul>
      </article>
    </SectionFrame>
  )
}

function RouteEffects() {
  const { pathname, hash, key } = useLocation()
  useEffect(() => {
    const pagePath = pathname.toLowerCase().replace(/\/+$/, '') || '/'
    const question = /^\/screening\/question(?:\/(\d+))?$/.exec(pagePath)
    const title = question
      ? `Этап ${question[1] ?? 1}`
      : topicFor(pagePath)?.title ?? pages[pagePath as keyof typeof pages] ?? 'Страница не найдена'
    document.title = `${title} | РевмаПуть`

    if (hash === '#how') {
      const heading = document.getElementById('how')
      heading?.focus({ preventScroll: true })
      heading?.scrollIntoView({ block: 'start' })
    } else if (key !== 'default') {
      const focusTarget = document.getElementById('screening-step-heading') ?? document.getElementById('main')
      focusTarget?.focus({ preventScroll: true })
      window.scrollTo(0, 0)
    }
  }, [pathname, hash, key])
  return null
}

export function App() {
  const [screeningDraft, setScreeningDraft] = useState(emptyScreeningDraft)
  const [diaryEntries, setDiaryEntries] = useState<DiaryEntries>({})

  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [unavailable, setUnavailable] = useState(false)
  const { pathname } = useLocation()

  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    async function init() {
      try {
        const { user } = await accountApi<{ user: User | null }>('me', { signal })
        if (signal.aborted) return
        setUser(user)
        if (user) {
          const diary = await accountApi<DiaryEntry[]>('diary', { signal })
          if (!signal.aborted) setDiaryEntries(Object.fromEntries(diary.map(e => [e.date, e])))
        }
      } catch {
        if (!signal.aborted) setUnavailable(true)
      } finally {
        if (!signal.aborted) setLoading(false)
      }
    }
    void init()
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (loading || unavailable) return
    async function refresh() {
      if (document.hidden) return
      try {
        const result = await accountApi<{ user: User | null }>('me')
        if (user?.id !== result.user?.id || user?.admin !== result.user?.admin) window.location.reload()
      } catch { /* Retry on the next focus. */ }
    }
    const timer = window.setInterval(refresh, 60000)
    window.addEventListener('focus', refresh)
    window.addEventListener('pageshow', refresh)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      window.removeEventListener('pageshow', refresh)
    }
  }, [loading, unavailable, user])

  async function saveDiaryEntry(entry: DiaryEntry) {
    if (user) {
      await accountApi('diary', { method: 'PUT', body: JSON.stringify(entry),
        headers: { 'Content-Type': 'application/json', 'X-Portal-User': user.id } })
    }
    setDiaryEntries(current => ({ ...current, [entry.date]: entry }))
  }

  function openResult(saved: SavedResult) {
    setScreeningDraft({ ...emptyScreeningDraft, accepted: true, sessionToken: saved.token, result: saved })
  }

  const accountPage = pathname.startsWith('/account') || pathname.startsWith('/admin')
  return (
    <Account.Provider value={{ user, loading, token: screeningDraft.result ? screeningDraft.sessionToken ?? undefined : undefined }}>
    <div className="workspace">
      <a className="skip-link" href="#main">Перейти к содержанию</a>
      <Navigation />
      <div className="workspace-content">
        <Header />
        <main id="main" tabIndex={-1}>
          <Suspense fallback={<p className="portal-page" role="status">Загружаем раздел…</p>}>
            {accountPage && (loading || unavailable) ? (
              <div className="portal-page" role="status">{loading ? 'Загружаем кабинет…' :
                <p>Не удалось открыть кабинет. <a href="/account">Попробовать ещё раз</a></p>}</div>
            ) : <Routes>
              <Route path="/" element={<Overview draft={screeningDraft} entries={diaryEntries} disclaimer={disclaimer} />} />
              <Route path="/screening/*" element={
                <Screening title={pages['/screening']} disclaimer={disclaimer} draft={screeningDraft} onDraftChange={setScreeningDraft} />
              } />
              <Route path="/account" element={
                <Diary entries={diaryEntries} onSave={saveDiaryEntry} onOpen={openResult} />
              } />
              <Route path="/admin" element={<Admin />} />
              <Route path="/library" element={<Library />} />
              {topics.map(({ slug, title }) => {
                const article = articles[slug]
                return article && <Route key={slug} path={'/library/' + slug} element={<ArticlePage title={title} article={article} />} />
              })}
              <Route path="/doctor-guide" element={<DoctorGuide />} />
              <Route path="/privacy" element={
                <SectionFrame title={pages['/privacy']}>
                  <p>В учебных формах используйте вымышленные данные. Без входа результаты хранятся в гостевой сессии, а дневник очищается при обновлении страницы. При входе с Яндекс ID сервис получает идентификатор и логин. После входа результат текущей анкеты и новые записи дневника сохраняются в кабинете. Администратор видит логины, даты входа и общую статистику.</p>
                  <p>Для пояснения результата сервис может передать GigaChat уровень настороженности, итоговую сумму, баллы по блокам и версию анкеты.</p>
                </SectionFrame>
              } />
              <Route path="/terms" element={
                <SectionFrame title={pages['/terms']}>
                  <p>Пользовательское соглашение будет опубликовано перед запуском сервиса.</p>
                </SectionFrame>
              } />
              <Route path="*" element={
                <SectionFrame title="Страница не найдена">
                  <PortalLink to="/">Вернуться к обзору</PortalLink>
                </SectionFrame>
              } />
            </Routes>}
            <RouteEffects />
          </Suspense>
        </main>
      </div>
    </div>
    </Account.Provider>
  )
}
