export const topics = [
  { slug: 'rheumatoid-arthritis', title: 'Ревматоидный артрит' },
  { slug: 'gout', title: 'Подагра' },
  { slug: 'sle', title: 'Системная красная волчанка' },
  { slug: 'spondyloarthritis', title: 'Спондилоартрит' },
] as const

export type Topic = typeof topics[number]
export type Article = {
  overview: string
  cause: string
  symptoms: string[]
  consult: string
  exam: string
  doctor: string
  prepare: string
  sources: [string, string][]
  reviewer: string | null
}

// Draft copy must never ship in the public build. Move reviewed entries here individually.
const approved: Partial<Record<Topic['slug'], Article & { reviewer: string }>> = {}
export const preview = import.meta.env.DEV || import.meta.env.MODE === 'review'
export const articles: Partial<Record<Topic['slug'], Article>> = preview
  ? { ...(await import('./drafts')).drafts, ...approved }
  : approved

export function topicFor(path: string) {
  return topics.find(topic => path === '/library/' + topic.slug && articles[topic.slug])
}
