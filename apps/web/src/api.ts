export type Role = 'member' | 'creator' | 'merchant' | 'staff'
export type Account = { id: string; email: string; roles: Role[] }
export type Catalog = {
  categories: string[]
  markets: string[]
  currency: string
  integrations: { email: boolean; llm: boolean; payments: boolean }
  [key: string]: unknown
}
export type Pass = { slug: string; name: string; members?: number; member_count?: number }
export type Merchant = { id: string; name: string; status?: string; kyc_status?: string }
export type Offer = {
  id: string; title: string; description: string; category: string; market: string
  price: number; reward: number; budget: number; inventory: number
  merchant_id: string; merchant_name: string; status: string
}
export type Intent = {
  id: string; category: string; market: string; max_price: number; description: string
  keep_active: boolean; matches: Offer[]
}
export type Claim = {
  id: string; offer_id: string; offer_title?: string; status: string; reward_paise: number
  currency: string; expires_at: string; code?: string; hold_until?: string
  confirmed_amount_paise?: number; dispute_reason?: string
}
export type Reward = { currency: string; held_paise: number; available_paise: number }
export type Demand = { category: string; market: string; count: number }

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

let refreshRequest: Promise<boolean> | undefined

async function request<T>(path: string, options?: RequestInit): Promise<{ data: T; response: Response }> {
  const settings = { ...options, credentials: 'same-origin' as const }
  let response = await fetch('/api' + path, settings)
  if (response.status === 401 && !path.startsWith('/auth/otp') && path !== '/auth/logout') {
    refreshRequest ??= fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin' })
      .then(result => result.ok)
      .finally(() => { refreshRequest = undefined })
    if (await refreshRequest) response = await fetch('/api' + path, settings)
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail
    const message = Array.isArray(detail)
      ? detail.map(item => item.msg).join('. ')
      : typeof detail === 'string' ? detail : data?.message
    throw new ApiError(response.status, message || `Request failed (${response.status}).`)
  }
  return { data: data as T, response }
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  return (await request<T>(path, options)).data
}

export async function offerPage(path: string) {
  const { data, response } = await request<Offer[]>(path)
  return { items: data, next: response.headers.get('X-Next-Cursor') }
}

export function write<T>(path: string, data?: unknown, method = 'POST', headers?: Record<string, string>) {
  return api<T>(path, {
    method,
    headers: { ...(data === undefined ? {} : { 'Content-Type': 'application/json' }), ...headers },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
}

export function money(amount: number, currency: string) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: 2 }).format(amount / 100)
}

export function toPaise(value: FormDataEntryValue | null) {
  const input = String(value ?? '').trim()
  if (!/^\d+(?:\.\d{1,2})?$/.test(input)) throw new Error('Enter an amount with up to two decimal places.')
  const [whole, fraction = ''] = input.split('.')
  const amount = Number(whole) * 100 + Number(fraction.padEnd(2, '0'))
  if (!Number.isSafeInteger(amount)) throw new Error('The amount is too large.')
  return amount
}
