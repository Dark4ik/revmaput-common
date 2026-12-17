import { createContext, useContext, useEffect, useState } from 'react'
import { RiArrowRightLine, RiLogoutBoxRLine, RiUserLine } from '@remixicon/react'
import { useNavigate, useSearchParams } from 'react-router'
import { Button } from '@/components/base/buttons/button'
import { PortalButton, PortalLink } from './PortalUi'
import type { ScreeningResult } from './screening/api'

export type User = { id: string; login: string; admin: boolean; since: string }
export type SavedResult = ScreeningResult & { token: string; date: string }
export const Account = createContext<{ user: User | null; token?: string; loading: boolean }>({ user: null, loading: true })

export async function accountApi<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch('/api/account/' + path, { ...init, cache: 'no-store', redirect: 'error' })
  if (response.status === 401) window.location.replace('/account?auth=expired')
  if (!response.ok) throw new Error('Account request failed')
  return response.json()
}

export function Login({ save = false }: { save?: boolean }) {
  const { token, loading } = useContext(Account)
  const [pending, setPending] = useState(false)
  const [failed, setFailed] = useState(false)
  async function begin() {
    setPending(true)
    setFailed(false)
    try {
      const { url } = await accountApi<{ url: string }>('login', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ screening: token ?? null }),
      })
      if (new URL(url).origin !== 'https://oauth.yandex.ru') throw new Error()
      window.location.assign(url)
    } catch {
      setPending(false)
      setFailed(true)
    }
  }
  return <div className="login-action">
    <button type="button" className="yandex-login" disabled={pending || loading} onClick={begin}>
      <span aria-hidden="true">Я</span>{pending ? 'Вход…' : save ? 'Войти и сохранить результат' : 'Войти с Яндекс ID'}
    </button>
    {failed && <p role="alert">Не удалось войти. Обновите страницу или повторите попытку.</p>}
  </div>
}

export function SessionButton() {
  const { user, loading } = useContext(Account)
  if (loading) return null
  return user ? <PortalButton variant="secondary" to="/account" leadingIcon={RiUserLine}>Кабинет</PortalButton> : <Login />
}

const dateFormat = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Europe/Moscow' })
const labels = { low: 'Низкая настороженность', medium: 'Средняя настороженность', high: 'Высокая настороженность', red_flag: 'Срочная оценка' }

export function AccountHeader() {
  const { user } = useContext(Account)
  const [query] = useSearchParams()
  const [error, setError] = useState(false)
  const message = query.get('auth')
  async function logout() {
    try {
      await accountApi('logout', { method: 'POST' })
      window.location.replace('/')
    } catch { setError(true) }
  }
  return <>
    <header className="page-heading account-heading">
      <div><h1>{user ? 'Кабинет пациента' : 'Дневник симптомов'}</h1>{user && <p>{user.login}</p>}</div>
      {user && <div className="account-actions">
        {user.admin && <PortalButton to="/admin">Администрирование</PortalButton>}
        <Button variant="secondary" onClick={logout} leadingIcon={RiLogoutBoxRLine}>Выйти</Button>
      </div>}
    </header>
    {error && <p role="alert">Не удалось выйти. Попробуйте ещё раз.</p>}
    {message && <p className="account-message" role="alert">{message === 'cancelled' ? 'Вход отменён.' :
      message === 'expired' ? 'Сессия истекла. Войдите снова.' :
      message === 'unavailable' ? 'Результат не удалось привязать к этому аккаунту.' : 'Не удалось войти через Яндекс. Попробуйте ещё раз.'}</p>}
    {user && query.get('saved') === '1' && <p className="account-message" role="status">Результат анкеты сохранён в кабинете.</p>}
    {!user && <p className="account-message">Гостевые записи хранятся до обновления страницы. Войдите перед заполнением, чтобы вести дневник каждый день.</p>}
  </>
}

export function ResultHistory({ onOpen }: { onOpen: (r: SavedResult) => void }) {
  const [results, setResults] = useState<SavedResult[]>()
  const [error, setError] = useState(false)
  const navigate = useNavigate()
  useEffect(() => {
    accountApi<SavedResult[]>('results').then(setResults).catch(() => setError(true))
  }, [])
  return <section className="portal-panel account-results">
    <h2>Мои анкеты</h2>
    {error ? <p role="alert">Не удалось загрузить результаты.</p> : !results ? <p>Загружаем…</p> :
      results.length === 0 ? <PortalLink to="/screening">Пройти анкету</PortalLink> :
        results.map(r => <button key={r.token} type="button" onClick={() => { onOpen(r); navigate('/screening/finish') }}>
          <span><time dateTime={r.date}>{dateFormat.format(new Date(r.date))}</time>{labels[r.level]}</span>
          <RiArrowRightLine aria-hidden="true" />
        </button>)}
  </section>
}

type Stats = { total: number; active: number; screens: number; entries: number;
  users: { login: string; admin: boolean; created: string; last: string | null }[] }

export function Admin() {
  const { user } = useContext(Account)
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Stats>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (!user?.admin) return
    const ctrl = new AbortController()
    setData(undefined)
    setFailed(false)
    accountApi<Stats>('admin?page=' + page, { signal: ctrl.signal }).then(setData).catch(() => {
      if (!ctrl.signal.aborted) setFailed(true)
    })
    return () => ctrl.abort()
  }, [page, user?.id])
  return <div className="portal-page">
    <header className="page-heading account-heading"><h1>Администрирование</h1><PortalLink to="/account">В кабинет</PortalLink></header>
    {!user?.admin ? <p>Доступ только для администратора.</p> : failed ? <p role="alert">Не удалось загрузить данные.</p> :
      !data ? <p role="status">Загружаем…</p> : <>
        <dl className="admin-stats">
          {[['Пользователи', data.total], ['Входили за 7 дней', data.active], ['Анкеты в кабинетах', data.screens], ['Записи дневника', data.entries]].map(([key, n]) =>
            <div className="portal-panel" key={key}><dt>{key}</dt><dd>{n}</dd></div>)}
        </dl>
        <section className="portal-panel">
          <h2>Пользователи</h2>
          <div className="users-scroll" tabIndex={0} role="region" aria-label="Список пользователей"><table className="users-table">
            <thead><tr><th>Логин</th><th>Роль</th><th>Регистрация</th><th>Последний вход</th></tr></thead>
            <tbody>{data.users.map((row, i) => <tr key={i}>
              <th scope="row">{row.login}</th><td data-label="Роль">{row.admin ? 'Админ' : 'Пациент'}</td>
              <td data-label="Регистрация">{dateFormat.format(new Date(row.created))}</td><td data-label="Последний вход">{row.last ? dateFormat.format(new Date(row.last)) : '—'}</td>
            </tr>)}</tbody>
          </table></div>
          {data.total > 25 && <div className="account-actions">
            <Button disabled={page === 1} variant="secondary" onClick={() => setPage(page-1)}>Назад</Button>
            <span>{page} из {Math.ceil(data.total/25)}</span>
            <Button disabled={page*25 >= data.total} variant="secondary" onClick={() => setPage(page+1)}>Далее</Button>
          </div>}
        </section>
      </>}
  </div>
}
