import type { ReactNode } from 'react'
import { cx } from './cx.ts'

type StackProps = {
  children: ReactNode
  gap?: 'sm' | 'md'
  className?: string
}

export function Stack({ children, gap = 'md', className }: StackProps) {
  return <div className={cx('stack', `stack--${gap}`, className)}>{children}</div>
}
