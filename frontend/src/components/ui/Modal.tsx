import { useEffect, useRef, type ReactNode } from 'react'
import { Button } from './Button.tsx'

type ModalProps = {
  open: boolean
  title: string
  children: ReactNode
  onConfirm: () => void
  onCancel: () => void
}

export function Modal({ open, title, children, onConfirm, onCancel }: ModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog
      ref={dialogRef}
      className="modal"
      onCancel={(event) => {
        event.preventDefault()
        onCancel()
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onCancel()
      }}
    >
      <h2>{title}</h2>
      <div className="modal__body">{children}</div>
      <div className="row">
        <Button onClick={onConfirm}>Да</Button>
        <Button variant="ghost" onClick={onCancel}>
          Нет
        </Button>
      </div>
    </dialog>
  )
}
