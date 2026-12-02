import type { ButtonHTMLAttributes } from 'react'
import { cx } from './cx.ts'

type ButtonVariant = 'primary' | 'secondary' | 'ghost'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant
}

export function Button({ variant = 'primary', className, type = 'button', ...rest }: ButtonProps) {
  return <button type={type} className={cx('button', `button--${variant}`, className)} {...rest} />
}
