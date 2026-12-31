import { useState } from 'react'
import { SlidersHorizontal } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { type Catalog, type Claim, type Demand, type Merchant, money, offerPage, toPaise, write } from './api'
import { ActionForm, Empty, Page, Pill, Result, Select, useApi, Value } from './components'

export function MerchantOffers({ config }: { config: Catalog }) {
  const merchants = useApi<Merchant[]>('/merchants')
  const [search] = useSearchParams()
  return <Page label="MERCHANT" title="Your offers" description="Create an organization and submit offers for review.">
    <Result query={merchants}>{items => <>
      <ActionForm label="Create organization" success="Organization created." action={form => write('/merchants', { name: form.get('name') })}>
        <label>Organization name<input name="name" required /></label>
      </ActionForm>
      {items.length > 0 && <><h2 className="subheading">Create offer</h2>
        <ActionForm label="Submit offer" success="Offer submitted." action={form => write('/offers', {
          merchant_id: form.get('merchant_id'), title: form.get('title'), description: form.get('description'),
          category: form.get('category'), market: form.get('market'), price: toPaise(form.get('price')),
          reward: toPaise(form.get('reward')), budget: toPaise(form.get('budget')), inventory: Number(form.get('inventory')),
          ...(form.get('ends_at') ? { ends_at: new Date(String(form.get('ends_at'))).toISOString() } : {}),
        })}>
          <div className="form-grid">
            <label>Organization<select name="merchant_id" required>{items.map(merchant => <option value={merchant.id} key={merchant.id}>{merchant.name}</option>)}</select></label>
            <label>Offer title<input name="title" required /></label>
            <Select name="category" label="Category" options={config.categories} selected={search.get('category') || ''} />
            <Select name="market" label="Market" options={config.markets} selected={search.get('market') || ''} />
            <label>Price ({config.currency})<input name="price" type="number" step="0.01" min="0.01" required /></label>
            <label>Reward per sale ({config.currency})<input name="reward" type="number" step="0.01" min="0.01" required /></label>
            <label>Reward budget ({config.currency})<input name="budget" type="number" step="0.01" min="0.01" required /></label>
            <label>Inventory<input name="inventory" type="number" step="1" min="1" required /></label>
            <label>End date and time<input name="ends_at" type="datetime-local" /></label>
          </div>
          <label>Offer details<textarea name="description" rows={3} required /></label>
        </ActionForm></>}
    </>}</Result>
    <h2 className="subheading">Submitted offers</h2>
    <OfferList config={config} />
  </Page>
}

function OfferList({ config, review }: { config: Catalog; review?: boolean }) {
  const [cursors, setCursors] = useState<string[]>([])
  const path = cursors.length ? '/offers/manage?after=' + encodeURIComponent(cursors[cursors.length - 1]) : '/offers/manage'
  const query = useQuery({ queryKey: [path], queryFn: () => offerPage(path) })
  return <Result query={query}>{({ items, next }) => <>{items.length ? <div className="stack">{items.map(offer => <article className="panel request" key={offer.id}>
    <div className="line"><div><h3>{offer.title}</h3><p>{offer.merchant_name} · {offer.category} · {offer.market}</p></div><Pill>{offer.status}</Pill></div>
    <div className="values"><Value title="Price" value={money(offer.price, config.currency)} /><Value title="Reward" value={money(offer.reward, config.currency)} /><Value title="Budget" value={money(offer.budget, config.currency)} /><Value title="Inventory" value={offer.inventory} /></div>
    {review && ['pending', 'pending_review', 'submitted'].includes(offer.status) && <ActionForm label="Save decision" action={form => write(`/offers/${offer.id}/review`, { approve: form.get('decision') === 'approve' })}>
      <Select label="Review decision" name="decision" options={['approve', 'reject']} />
    </ActionForm>}
  </article>)}</div> : <Empty title="No offers to show">Offers will appear after merchants submit them.</Empty>}
    {(cursors.length > 0 || next) && <div className="actions pagination">
      <button className="button secondary" disabled={!cursors.length} onClick={() => setCursors(cursors.slice(0, -1))}>Previous</button>
      <button className="button secondary" disabled={!next} onClick={() => next && setCursors([...cursors, next])}>Next</button>
    </div>}</>}</Result>
}

export function DemandBank() {
  const demand = useApi<Demand[]>('/demand')
  return <Page label="MERCHANT" title="Demand Bank" description="See aggregated open requests by category and market.">
    <Result query={demand}>{items => items.length ? <div className="cards">{items.map(group => <article key={JSON.stringify([group.category, group.market])} className="panel request">
      <p className="eyebrow">{group.market}</p><h3>{group.category}</h3><Value title="Open requests" value={group.count.toLocaleString('en-IN')} />
      <Link className="button secondary" to={`/merchant/offers?${new URLSearchParams({ market: group.market, category: group.category })}`}>Create matching offer</Link>
    </article>)}</div> : <Empty title="No demand groups available">Groups appear when enough eligible requests are open.</Empty>}</Result>
  </Page>
}

export function MerchantClaims({ config }: { config: Catalog }) {
  const claims = useApi<Claim[]>('/merchant/claims')
  return <Page label="MERCHANT" title="Verify a claim" description="Use a member’s claim code to verify a completed order.">
    <ActionForm label="Confirm purchase" success="Purchase submitted for member confirmation." action={form => write('/merchant/claims/confirm', {
      code: form.get('code'), order_reference: form.get('order_reference'), amount_paise: toPaise(form.get('amount')),
    })}>
      <div className="form-grid"><label>Claim code<input name="code" required autoComplete="off" /></label>
        <label>Order reference<input name="order_reference" required /></label>
        <label>Completed purchase amount ({config.currency})<input name="amount" type="number" step="0.01" min="0.01" required /></label></div>
    </ActionForm>
    <details className="panel request"><summary>Reject a claim</summary><ActionForm label="Reject claim" success="Claim rejected." action={form => write('/merchant/claims/reject', { code: form.get('code'), reason: form.get('reason') })}>
      <label>Claim code<input name="code" required autoComplete="off" /></label><label>Reason<textarea name="reason" required /></label>
    </ActionForm></details>
    <h2 className="subheading">Recent claims</h2>
    <Result query={claims}>{items => items.length ? <div className="stack">{items.map(item => <div className="panel line request" key={item.id}><div><h3>{item.offer_title || item.id}</h3><p>{money(item.reward_paise, item.currency)} reward pool</p></div><Pill>{item.status}</Pill></div>)}</div> :
      <Empty title="No claims to verify" />}</Result>
  </Page>
}

export function ReviewOffers({ config }: { config: Catalog }) {
  return <Page label="STAFF" title="Offer review" description="Review merchant submissions before making them available to members."><OfferList config={config} review /></Page>
}

export function Disputes() {
  const disputes = useApi<Claim[]>('/staff/disputes')
  return <Page label="STAFF" title="Disputes" description="Review claims flagged by members and resolve their reward reservation.">
    <Result query={disputes}>{items => items.length ? <div className="stack">{items.map(item => <article key={item.id} className="panel request">
      <div className="line"><h3>{item.offer_title || item.id}</h3><Pill>{item.status}</Pill></div>
      <p>{item.dispute_reason}</p>
      <ActionForm label="Resolve dispute" action={form => write(`/staff/disputes/${item.id}/resolve`, { release: form.get('decision') === 'release' })}>
        <Select label="Decision" name="decision" options={['release', 'reject']} />
      </ActionForm>
    </article>)}</div> : <Empty title="No open disputes" />}</Result>
  </Page>
}

export function Settings({ config }: { config: Catalog }) {
  const [selectedSetting, setSelectedSetting] = useState('categories')
  const editableSettings = Object.entries(config).filter(([key, value]) =>
    key !== 'integrations' && (
      typeof value === 'number' || typeof value === 'boolean' || typeof value === 'string' ||
      (Array.isArray(value) && value.every(item => typeof item === 'string'))
    ),
  )
  const currentValue = config[selectedSetting]
  return <Page label="STAFF" title="Exchange settings" description="Update marketplace rules and check which providers are configured.">
    <div className="panel form">
      <div className="line"><h2>Marketplace rules</h2><SlidersHorizontal size={20} /></div>
      <label>Setting<select value={selectedSetting} onChange={event => setSelectedSetting(event.target.value)}>
        {editableSettings.map(([key]) => <option key={key} value={key}>{key.replaceAll('_', ' ')}</option>)}
      </select></label>
      <ActionForm key={selectedSetting + JSON.stringify(currentValue)} className="form bare" label="Save setting" success="Setting saved." action={form => {
        const raw = String(form.get('value') ?? '')
        const value = Array.isArray(currentValue) ? raw.split(/\r?\n/).map(line => line.trim()).filter(Boolean)
          : typeof currentValue === 'number' ? Number(raw)
          : typeof currentValue === 'boolean' ? raw === 'true' : raw
        return write('/config', { [selectedSetting]: value }, 'PUT')
      }}>
        {Array.isArray(currentValue) ? <label>Values, one per line<textarea name="value" defaultValue={currentValue.join('\n')} rows={5} /></label>
          : typeof currentValue === 'boolean' ? <label>Enabled<select name="value" defaultValue={String(currentValue)}><option>true</option><option>false</option></select></label>
          : <label>Value<input type={typeof currentValue === 'number' ? 'number' : 'text'} name="value" defaultValue={String(currentValue ?? '')} required /></label>}
      </ActionForm>
    </div>
    <section className="section"><h2>Provider status</h2>
      <div className="cards"><div className="panel request"><Value title="Email OTP" value={config.integrations.email ? 'Configured' : 'Awaiting configuration'} /></div>
        <div className="panel request"><Value title="LLM parsing" value={config.integrations.llm ? 'Configured' : 'Awaiting configuration'} /></div>
        <div className="panel request"><Value title="Payments" value={config.integrations.payments ? 'Configured' : 'Awaiting configuration'} /></div></div>
    </section>
  </Page>
}
