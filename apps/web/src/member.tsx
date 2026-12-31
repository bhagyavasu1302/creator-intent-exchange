import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { QRCodeCanvas } from 'qrcode.react'
import { ArrowDownRight, ArrowRight, Compass, MapPin, Search, Sparkles, Ticket, Users } from 'lucide-react'
import { type Account, type Catalog, type Claim, type Intent, type Offer, type Pass, type Reward, money, offerPage, toPaise, write } from './api'
import { ActionForm, Empty, Page, Pill, Result, Select, useApi, Value } from './components'

export function Discover({ config, account, signIn }: { config: Catalog; account: Account | null; signIn: () => void }) {
  const [filters, setFilters] = useState('')
  const [cursors, setCursors] = useState<string[]>([])
  const params = new URLSearchParams(filters)
  if (cursors.length) params.set('after', cursors[cursors.length - 1])
  const path = '/offers?' + params.toString()
  const offers = useQuery({ queryKey: [path], queryFn: () => offerPage(path), enabled: Boolean(account) })
  return <>
    <section className="hero">
      <div className="hero-content">
        <div className="hero-kicker"><span /> COMMUNITY MARKETPLACE</div>
        <h1>Good things find<br />their people<span>.</span></h1>
        <p>Tell us what you’re looking for. Find offers from businesses and earn rewards through your creator’s community.</p>
        {account ? <Link className="button hero-button" to="/requests"><Sparkles size={16} /> Make a request <ArrowRight size={16} /></Link> :
          <button className="button hero-button" onClick={signIn}><Sparkles size={16} /> Make a request <ArrowRight size={16} /></button>}
      </div>
      <div className="hero-art" aria-hidden="true"><div className="orbit orbit-large" /><div className="orbit orbit-small" /><span className="art-ticket"><Ticket size={74} strokeWidth={1.15} /></span><span className="art-star"><Sparkles size={25} /></span><span className="art-arrow"><ArrowDownRight size={23} /></span></div>
    </section>
    <section className="section">
      <div className="section-heading"><div><p className="eyebrow">MARKETPLACE</p><h2>Explore offers</h2></div><span className="section-icon"><Compass size={22} /></span></div>
      {account ? <><form className="filters" onSubmit={event => {
        event.preventDefault()
        const params = new URLSearchParams()
        for (const [key, value] of new FormData(event.currentTarget)) if (String(value).trim()) params.set(key, String(value).trim())
        setFilters(params.toString())
        setCursors([])
      }}>
        <label className="search-box"><span>Search</span><div><Search size={17} /><input name="q" placeholder="Search by product or business" /></div></label>
        <Select label="Category" name="category" options={config.categories} required={false} />
        <Select label="Market" name="market" options={config.markets} required={false} />
        <button className="button primary">Search</button>
      </form>
      <Result query={offers}>{({ items, next }) => <>{items.length ? <OfferGrid items={items} config={config} canClaim={Boolean(account)} signIn={signIn} /> :
        <Empty title="No offers found">{filters ? 'Try changing your search or filters.' : 'Offers will appear here as participating businesses publish them.'}</Empty>}
        {(cursors.length > 0 || next) && <div className="actions pagination">
          <button className="button secondary" disabled={!cursors.length} onClick={() => setCursors(cursors.slice(0, -1))}>Previous</button>
          <button className="button secondary" disabled={!next} onClick={() => next && setCursors([...cursors, next])}>Next</button>
        </div>}</>}</Result></> : <div className="empty"><span className="empty-icon"><Ticket size={20} /></span><h3>Sign in to browse offers</h3><p>See offers available to your account and community.</p><button className="button primary" onClick={signIn}>Sign in <ArrowRight size={15} /></button></div>}
    </section>
  </>
}

function OfferGrid({ items, config, canClaim, signIn }: { items: Offer[]; config: Catalog; canClaim: boolean; signIn: () => void }) {
  return <div className="cards">{items.map(offer => <OfferCard key={offer.id} offer={offer} config={config} canClaim={canClaim} signIn={signIn} />)}</div>
}

function OfferCard({ offer, config, canClaim, signIn }: { offer: Offer; config: Catalog; canClaim: boolean; signIn: () => void }) {
  const [claim, setClaim] = useState<Claim>()
  const idempotency = useRef<string | undefined>(undefined)
  return <article className="panel offer">
    <div className="offer-meta"><span className="section-icon"><Ticket size={19} /></span><Pill>{offer.category}</Pill></div>
    <h3>{offer.title}</h3><p>{offer.merchant_name} <span className="location"><MapPin size={12} /> {offer.market}</span></p>
    <p>{offer.description}</p>
    <div className="offer-price"><strong>{money(offer.price, config.currency)}</strong><span>Reward pool {money(offer.reward, config.currency)}</span></div>
    {claim ? <div className="claim-code">
      <small>Save this single-use code for the merchant.</small>
      {claim.code && <><strong>{claim.code}</strong><QRCodeCanvas value={claim.code} size={96} marginSize={2} aria-label="Claim code QR" /></>}
      <small>Expires {new Date(claim.expires_at).toLocaleString()}</small>
    </div> :
      canClaim ? <ActionForm className="inline-form" label="Claim offer" refresh={false} action={async () => {
        idempotency.current ??= crypto.randomUUID()
        setClaim(await write<Claim>(`/offers/${offer.id}/claims`, undefined, 'POST', { 'Idempotency-Key': idempotency.current }))
      }} /> : <button className="button secondary" onClick={signIn}>Sign in to claim <ArrowRight size={15} /></button>}
  </article>
}

export function Requests({ config }: { config: Catalog }) {
  const requests = useApi<Intent[]>('/intents')
  return <Page label="MEMBER" title="Your requests" description="Share what you need to see matching offers.">
    <ActionForm label="Find matches" success="Request saved." action={form => write('/intents', {
      category: form.get('category'), market: form.get('market'), max_price: toPaise(form.get('max_price')),
      description: form.get('description'), keep_active: form.has('keep_active'),
    })}>
      <div className="form-grid"><Select label="Category" name="category" options={config.categories} /><Select label="Market" name="market" options={config.markets} /><label>Maximum budget ({config.currency})<input name="max_price" type="number" required step="0.01" min="0.01" /></label></div>
      <label>What do you need?<textarea name="description" placeholder="Describe what you’re looking for, including any requirements." required rows={3} /></label>
      <label className="checkbox"><input type="checkbox" name="keep_active" defaultChecked /> Keep this request open if nothing matches</label>
    </ActionForm>
    <h2 className="subheading">Saved requests</h2>
    <Result query={requests}>{items => items.length ? <div className="stack">{items.map(intent => <article className="panel request" key={intent.id}>
      <div className="line"><div><h3>{intent.description}</h3><p>{intent.category} · {intent.market} · {money(intent.max_price, config.currency)}</p></div><Pill>{intent.keep_active ? 'Open' : 'One-time'}</Pill></div>
      {intent.matches?.length ? <OfferGrid items={intent.matches} config={config} canClaim signIn={() => undefined} /> :
        <p className="muted">No matching offers yet.</p>}
      <ActionForm className="inline-form" label="Remove request" action={() => write(`/intents/${intent.id}`, undefined, 'DELETE')} />
    </article>)}</div> : <Empty title="No saved requests">Requests you submit will appear here.</Empty>}</Result>
  </Page>
}

export function Community({ account, signIn }: { account: Account | null; signIn: () => void }) {
  const { slug } = useParams()
  const current = useApi<Pass | null>('/community', Boolean(account) && !slug)
  const linked = useApi<Pass>(`/pass/${encodeURIComponent(slug || '')}`, Boolean(slug))
  return <Page label="CREATOR PASS" title={slug ? 'Join a community' : 'Your community'} description="Choose a creator to support through eligible transactions.">
    {slug ? <Result query={linked}>{pass => <div className="panel form"><span className="section-icon"><Users size={21} /></span><h2>{pass.name}</h2>
      {account ? <ActionForm className="inline-form" label="Join community" success="Community joined." action={() => write('/community', { slug: pass.slug })} /> :
        <button className="button primary" onClick={signIn}>Sign in to join</button>}</div>}</Result> :
      <><Result query={current}>{pass => pass ? <div className="panel form"><span className="section-icon"><Users size={21} /></span><h2>{pass.name}</h2><Link to={`/pass/${pass.slug}`}>View creator pass <ArrowRight size={14} /></Link>
        <ActionForm className="inline-form" label="Leave community" action={() => write('/community', { slug: null })} />
      </div> :
        <Empty title="No active creator pass">Use a creator’s shared link or enter their pass below.</Empty>}</Result>
      <ActionForm label="Join or switch community" success="Community updated." action={form => write('/community', { slug: form.get('slug') })}>
        <label>Creator pass slug<input name="slug" required /></label>
      </ActionForm></>}
  </Page>
}

export function Claims() {
  const claims = useApi<Claim[]>('/claims')
  return <Page label="MEMBER" title="Your claims" description="Track verification and confirm purchases with participating merchants.">
    <Result query={claims}>{items => items.length ? <div className="stack">{items.map(claim => <article className="panel request" key={claim.id}>
      <div className="line"><div><h3>{claim.offer_title || 'Claim ' + claim.id}</h3><p>{money(claim.reward_paise, claim.currency)} reward pool</p></div><Pill>{claim.status}</Pill></div>
      {claim.status === 'reserved' && <p className="muted">Expires {new Date(claim.expires_at).toLocaleString()}</p>}
      {claim.hold_until && <p className="muted">Hold ends {new Date(claim.hold_until).toLocaleString()}</p>}
      {claim.status === 'merchant_confirmed' && <ActionForm label="Submit confirmation" action={form => write(`/claims/${claim.id}/confirm`, {
        accepted: form.get('decision') === 'accept', reason: form.get('reason') || null,
      })}>
        <Select label="Decision" name="decision" options={['accept', 'dispute']} />
        <label>Reason for dispute<textarea name="reason" rows={2} /></label>
      </ActionForm>}
      {claim.status === 'hold' && <details><summary>Dispute this purchase</summary>
        <ActionForm label="Open dispute" action={form => write(`/claims/${claim.id}/confirm`, { accepted: false, reason: form.get('reason') })}>
          <label>Reason<textarea name="reason" rows={2} required /></label>
        </ActionForm>
      </details>}
    </article>)}</div> : <Empty title="No claims yet">Claim an eligible offer to start tracking it here.</Empty>}</Result>
  </Page>
}

export function Rewards({ creator = false }: { creator?: boolean }) {
  const rewards = useApi<Reward[]>('/rewards')
  return <Page label={creator ? 'CREATOR' : 'MEMBER'} title={creator ? 'Community earnings' : 'Your rewards'} description="Track rewards from verified transactions.">
    <Result query={rewards}>{items => items.length ? <div className="cards">{items.map(reward => <article className="panel request" key={reward.currency}><h3>{reward.currency}</h3>
      <div className="values"><Value title="On hold" value={money(reward.held_paise, reward.currency)} /><Value title="Available" value={money(reward.available_paise, reward.currency)} /></div>
    </article>)}</div> : <Empty title="No rewards yet">Verified transactions and their rewards will appear here.</Empty>}</Result>
  </Page>
}

export function CreatorPass() {
  const pass = useApi<Pass | null>('/pass/me')
  const [copyMessage, setCopyMessage] = useState('')
  const publicUrl = (slug: string) => new URL(`/pass/${slug}`, location.origin).href
  return <Page label="CREATOR" title="My Creator Pass" description="Give your audience a permanent link to join your community.">
    <Result query={pass}>{item => item ? <div className="panel form"><h2>{item.name}</h2><div className="values">
      <Value title="Pass slug" value={item.slug} />
      {item.member_count !== undefined || item.members !== undefined ? <Value title="Community members" value={item.member_count ?? item.members} /> : null}
    </div><QRCodeCanvas value={publicUrl(item.slug)} size={128} marginSize={2} aria-label="Creator Pass QR" />
    <div className="actions"><Link className="button secondary" to={`/pass/${item.slug}`}>Open pass <ArrowRight size={15} /></Link>
      <button className="button primary" onClick={async () => {
        try {
          await navigator.clipboard.writeText(publicUrl(item.slug))
          setCopyMessage('Copied link.')
        } catch {
          setCopyMessage('Open the pass to copy its address.')
        }
      }}>Copy link</button></div>{copyMessage && <p role="status">{copyMessage}</p>}</div> :
      <ActionForm label="Create pass" success="Creator Pass created." action={form => write('/pass/me', { slug: form.get('slug'), name: form.get('name') })}>
        <label>Community name<input name="name" required /></label><label>Public link slug<input name="slug" required pattern="[a-z0-9]+(-[a-z0-9]+)*" /></label>
      </ActionForm>}</Result>
  </Page>
}

export function Agency({ config }: { config: Catalog }) {
  const blocks = useApi<{kind: 'category' | 'merchant'; value: string}[]>('/agency')
  return <Page label="CREATOR" title="Agency restrictions" description="Block categories or merchants that conflict with your representation agreement.">
    <ActionForm label="Block category" success="Category blocked." action={form => write('/agency', { kind: 'category', value: form.get('value') })}>
      <Select label="Category" name="value" options={config.categories} />
    </ActionForm>
    <ActionForm label="Block merchant" success="Merchant blocked." action={form => write('/agency', { kind: 'merchant', value: form.get('value') })}>
      <label>Merchant ID<input name="value" required /></label>
    </ActionForm>
    <h2 className="subheading">Active restrictions</h2>
    <Result query={blocks}>{items => items.length ? <div className="stack">{items.map(item => <div className="panel request line" key={item.kind + item.value}>
      <div><Pill>{item.kind}</Pill><h3>{item.value}</h3></div>
      <ActionForm label="Remove" className="inline-form" action={() => write(`/agency/${item.kind}/${encodeURIComponent(item.value)}`, undefined, 'DELETE')} />
    </div>)}</div> : <Empty title="No agency restrictions" />}</Result>
  </Page>
}
