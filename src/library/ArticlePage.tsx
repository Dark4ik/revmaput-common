import { RiArrowLeftLine, RiArrowRightLine } from '@remixicon/react'
import { PortalLink } from '../PortalUi'
import type { Article } from './articles'

export function ArticlePage({ title, article }: { title: string; article: Article }) {
  return (
    <div className="portal-page reading-page">
      <PortalLink to="/library" leadingIcon={RiArrowLeftLine} className="article-back">Библиотека знаний</PortalLink>
      <header className="page-heading"><h1>{title}</h1></header>
      <article className="portal-panel reading-panel doctor-guide knowledge">
        <div>
          {!article.reviewer && <p className="review-label">Черновик для медицинской рецензии</p>}
          <p>{article.overview}</p>
        </div>
        <section><h2>Почему возникает заболевание</h2><p>{article.cause}</p></section>
        <section>
          <h2>Возможные симптомы</h2>
          <ul>{article.symptoms.map(item => <li key={item}>{item}</li>)}</ul>
        </section>
        <section><h2>Когда обратиться к врачу</h2><p>{article.consult}</p></section>
        <section><h2>Как проходит обследование</h2><p>{article.exam}</p></section>
        <section><h2>К какому специалисту обратиться</h2><p>{article.doctor}</p></section>
        <section>
          <h2>Как подготовиться к приёму</h2><p>{article.prepare}</p>
          <PortalLink to="/doctor-guide" trailingIcon={RiArrowRightLine}>К какому врачу и с чем идти</PortalLink>
        </section>
        <section><h2>Что важно помнить</h2><p>Похожие симптомы встречаются при разных заболеваниях. Статья не заменяет консультацию врача.</p></section>
        <section>
          <h2>Источники</h2>
          <ul>{article.sources.map(([label, url]) => <li key={url}><a className="article-link" href={url}>{label}</a></li>)}</ul>
          <p>Дата обращения — 17.12.2026</p>
        </section>
        <p>Медицинский рецензент — {article.reviewer || 'не назначен'}</p>
      </article>
    </div>
  )
}
