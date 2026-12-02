import type { ReactNode } from 'react'
import { cx } from './cx.ts'

type CardProps = {
  title?: string
  children: ReactNode
  className?: string
}

export function Card({ title, children, className }: CardProps) {
  return (
    <section className={cx('card', className)}>
      {title ? <h2 className="card__title">{title}</h2> : null}
      {children}
    </section>
  )
}
