import { useId, type TextareaHTMLAttributes } from 'react'
import { cx } from './cx.ts'

type TextAreaProps = Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, 'id'> & {
  label: string
  id?: string
}

export function TextArea({ label, id, className, rows = 4, ...rest }: TextAreaProps) {
  const generatedId = useId()
  const fieldId = id ?? generatedId
  return (
    <label className={cx('field', className)} htmlFor={fieldId}>
      <span className="field__label">{label}</span>
      <textarea id={fieldId} className="field__control" rows={rows} {...rest} />
    </label>
  )
}
