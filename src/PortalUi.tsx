import { useHref, useLinkClickHandler, type To } from 'react-router'
import { ButtonLink, type ButtonLinkProps } from '@/components/base/buttons/button'
import { LinkButton, type LinkButtonAnchorProps } from '@/components/base/buttons/link-button'
import { Notification } from '@/components/base/notification/notification'

export function PortalButton({ to, onClick, ...props }: Omit<ButtonLinkProps, 'href'> & { to: To }) {
  const href = useHref(to)
  const follow = useLinkClickHandler<HTMLAnchorElement>(to)
  return <ButtonLink {...props} href={href} onClick={event => {
    onClick?.(event)
    if (!event.defaultPrevented) follow(event)
  }} />
}

export function PortalLink({ to, ...props }: Omit<LinkButtonAnchorProps, 'href' | 'onClick'> & { to: To }) {
  const href = useHref(to)
  const follow = useLinkClickHandler<HTMLAnchorElement>(to)
  return <LinkButton {...props} href={href} onClick={follow} />
}

export function PortalNotice({ title, children }: { title: string; children: string }) {
  return <Notification status="information" title={title} description={children} dismissible={false} className="portal-notice" />
}
