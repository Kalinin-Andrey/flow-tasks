import { useId, type InputHTMLAttributes } from 'react'
import { cx } from './cx.ts'

type TextFieldProps = Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> & {
  label: string
  id?: string
}

export function TextField({ label, id, className, ...rest }: TextFieldProps) {
  const generatedId = useId()
  const fieldId = id ?? generatedId
  return (
    <label className={cx('field', className)} htmlFor={fieldId}>
      <span className="field__label">{label}</span>
      <input id={fieldId} className="field__control" {...rest} />
    </label>
  )
}
