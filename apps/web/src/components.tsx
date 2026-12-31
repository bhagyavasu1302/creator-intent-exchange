import { useState, type FormEvent, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUpRight, Inbox, LoaderCircle } from 'lucide-react'
import { api } from './api'

export function useApi<T>(path: string, enabled = true) {
  return useQuery({ queryKey: [path], queryFn: () => api<T>(path), enabled })
}

export function Page({ label, title, description, children }: {
  label: string; title: string; description: string; children?: ReactNode
}) {
  return <><div className="page-title"><p className="eyebrow">{label}</p><h1>{title}</h1><p>{description}</p></div>{children}</>
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><span className="empty-icon"><Inbox size={21} /></span><h3>{title}</h3>{children && <p>{children}</p>}</div>
}

export function Result<T>({ query, children }: {
  query: { isPending: boolean; isError: boolean; error: Error | null; data?: T; refetch: () => unknown }
  children: (data: T) => ReactNode
}) {
  if (query.isPending) return <div className="feedback" role="status"><LoaderCircle size={17} className="spin" /> Loading…</div>
  if (query.isError || query.data === undefined) return <div className="feedback error" role="alert">{query.error?.message || 'Unable to load this page.'} <button onClick={() => query.refetch()} className="text-button">Retry</button></div>
  return <>{children(query.data)}</>
}

export function ActionForm({ action, children, label, success, className, refresh = true }: {
  action: (form: FormData) => Promise<unknown>; children?: ReactNode; label: string
  success?: string; className?: string; refresh?: boolean
}) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const client = useQueryClient()
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    setBusy(true)
    setMessage('')
    setError('')
    try {
      await action(new FormData(form))
      if (refresh) await client.invalidateQueries()
      form.reset()
      setMessage(success || '')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The request could not be completed.')
    } finally {
      setBusy(false)
    }
  }
  return <form onSubmit={submit} className={className ?? 'panel form'}>
    {children}
    <button className="button primary" disabled={busy}>{busy ? 'Working…' : label} <ArrowUpRight size={16} /></button>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {message && <p className="success" role="status">{message}</p>}
  </form>
}

export function Select({ label, name, options, required = true, selected = '' }: { label: string; name: string; options: string[]; required?: boolean; selected?: string }) {
  return <label>{label}<select name={name} required={required} defaultValue={options.includes(selected) ? selected : ''}><option value="">{required ? `Select ${label.toLowerCase()}` : 'All'}</option>{options.map(option => <option key={option}>{option}</option>)}</select></label>
}

export function Value({ title, value }: { title: string; value: ReactNode }) {
  return <div className="value"><span>{title}</span><strong>{value}</strong></div>
}

export function Pill({ children }: { children: string }) {
  return <span className="pill">{children.replaceAll('_', ' ')}</span>
}
