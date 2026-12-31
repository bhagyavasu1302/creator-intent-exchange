import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import {
  ArrowDownRight, ArrowRight, BadgeCheck, BookOpen, Building2, ChevronRight, Compass, KeyRound, LogIn, LogOut, Menu,
  MessagesSquare, Settings2, Shield, Sparkles, Ticket, UserRound, Users, Wallet, X, type LucideIcon,
} from 'lucide-react'
import { type Account, type Catalog, type Role, ApiError, write } from './api'
import { Agency, Claims, Community, CreatorPass, Discover, Requests, Rewards } from './member'
import { ActionForm, Empty, Page, Result, useApi } from './components'

const Library = lazy(() => import('./library'))
const DemandBank = lazy(() => import('./business').then(module => ({ default: module.DemandBank })))
const Disputes = lazy(() => import('./business').then(module => ({ default: module.Disputes })))
const MerchantClaims = lazy(() => import('./business').then(module => ({ default: module.MerchantClaims })))
const MerchantOffers = lazy(() => import('./business').then(module => ({ default: module.MerchantOffers })))
const ReviewOffers = lazy(() => import('./business').then(module => ({ default: module.ReviewOffers })))
const Settings = lazy(() => import('./business').then(module => ({ default: module.Settings })))

type NavItem = { to: string; label: string; icon: LucideIcon }
const explore: NavItem = { to: '/', label: 'Explore', icon: Compass }
const memberLinks = [
  { to: '/requests', label: 'My requests', icon: MessagesSquare },
  { to: '/claims', label: 'My claims', icon: Ticket },
  { to: '/rewards', label: 'My rewards', icon: Wallet },
  { to: '/community', label: 'My community', icon: Users },
]
const workspaceLinks: { role: Role; title: string; links: NavItem[] }[] = [
  { role: 'creator', title: 'Creator', links: [
    { to: '/creator/pass', label: 'My Creator Pass', icon: Users },
    { to: '/creator/earnings', label: 'Community earnings', icon: Wallet },
    { to: '/creator/agency', label: 'Agency restrictions', icon: Shield },
  ] },
  { role: 'merchant', title: 'Merchant', links: [
    { to: '/merchant/offers', label: 'Offer management', icon: Building2 },
    { to: '/merchant/demand', label: 'Demand Bank', icon: Sparkles },
    { to: '/merchant/claims', label: 'Verify claims', icon: BadgeCheck },
  ] },
  { role: 'staff', title: 'Staff', links: [
    { to: '/staff/review', label: 'Offer review', icon: BadgeCheck },
    { to: '/staff/disputes', label: 'Disputes', icon: Shield },
    { to: '/staff/settings', label: 'Exchange settings', icon: Settings2 },
  ] },
]
const library = { to: '/library', label: 'Project library', icon: BookOpen }
const allLinks = [explore, library, ...memberLinks, ...workspaceLinks.flatMap(group => group.links)]

function Navigation({ item, close }: { item: NavItem; close: () => void }) {
  return <NavLink className="nav-link" to={item.to} end={item.to === '/'} onClick={close}>
    <item.icon size={18} /><span>{item.label}</span>
  </NavLink>
}

export function App() {
  const client = useQueryClient()
  const auth = useApi<Account | null>('/auth/me')
  const config = useApi<Catalog>('/config')
  const account = auth.data || null
  const isGuest = auth.data === null || (auth.error instanceof ApiError && auth.error.status === 401)
  const [signIn, setSignIn] = useState(false)
  const [menu, setMenu] = useState(false)
  const [error, setError] = useState('')
  const route = useLocation()
  const routeName = allLinks.find(link => link.to === route.pathname)?.label || (route.pathname.startsWith('/pass/') ? 'Creator Pass' : 'Account')
  const close = () => setMenu(false)
  const openSignIn = () => { close(); setSignIn(true) }
  async function signOut() {
    setError('')
    try {
      await write('/auth/logout')
      await client.cancelQueries()
      client.setQueryData(['/auth/me'], null)
      client.removeQueries({ predicate: query => !['/auth/me', '/config'].includes(String(query.queryKey[0])) })
      close()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Sign-out failed.')
    }
  }
  function gated(element: React.ReactNode, role?: Role) {
    if (auth.isPending) return <div className="feedback" role="status">Checking your account…</div>
    if (!account && !isGuest) return <div className="feedback error" role="alert">{auth.error?.message || 'Could not check your account.'} <button className="text-button" onClick={() => auth.refetch()}>Retry</button></div>
    if (!account) return <Page label="ACCOUNT" title="Sign in to continue" description="Connect your account to use this part of the exchange."><button className="button primary" onClick={openSignIn}>Sign in <ArrowRight size={16} /></button></Page>
    if (role && !account.roles.includes(role)) return <Empty title="Access unavailable">Your account cannot access this workspace.</Empty>
    return element
  }
  return <div className="app">
    {menu && <button className="nav-overlay" aria-label="Close navigation" onClick={close} />}
    <aside className={'sidebar' + (menu ? ' open' : '')}>
      <Link to="/" className="wordmark" onClick={close}><span className="brand-icon"><ArrowDownRight size={24} strokeWidth={2.5} /></span><span>Intent <strong>Exchange</strong></span></Link>
      <nav aria-label="Main navigation">
        <p className="nav-caption">MARKETPLACE</p>
        <Navigation item={explore} close={close} />
        <Navigation item={library} close={close} />
        {account && memberLinks.map(item => <Navigation key={item.to} item={item} close={close} />)}
        {account && workspaceLinks.map(group => {
          const links = account.roles.includes(group.role) ? group.links : group.role === 'staff' ? [] : group.links.slice(0, 1)
          return links.length ? <div key={group.role}>
            <p className="nav-caption">{group.title}</p>{links.map(item => <Navigation key={item.to} item={item} close={close} />)}
          </div> : null
        })}
      </nav>
      <div className="side-footer">
        {account ? <><Navigation item={{ to: '/security', label: 'Account security', icon: Shield }} close={close} /><button className="nav-link" onClick={signOut}><LogOut size={18} /><span>Sign out</span></button></> :
          <button className="nav-link" onClick={openSignIn}><LogIn size={18} /><span>Sign in</span></button>}
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar">
        <div className="breadcrumb"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMenu(true)}><Menu size={21} /></button><span>Workspace</span><ChevronRight size={15} /><strong>{routeName}</strong></div>
        {account ? <Link className="account-button" to="/security"><span className="avatar"><UserRound size={17} /></span><span className="account-label">{account.email}</span></Link> :
          <button className="button secondary top-signin" onClick={openSignIn}>Sign in <ArrowRight size={15} /></button>}
      </header>
      <main id="content" className="content">
        {error && <div className="feedback error" role="alert">{error}</div>}
        {/^\/library\/?$/.test(route.pathname) ? <Suspense fallback={<div className="feedback" role="status">Loading library…</div>}><Library /></Suspense> : <Result query={config}>{settings => <Suspense fallback={<div className="feedback" role="status">Loading workspace…</div>}><Routes>
          <Route path="/" element={<Discover config={settings} account={account} signIn={openSignIn} />} />
          <Route path="/pass/:slug" element={<Community account={account} signIn={openSignIn} />} />
          <Route path="/requests" element={gated(<Requests config={settings} />)} />
          <Route path="/claims" element={gated(<Claims />)} />
          <Route path="/rewards" element={gated(<Rewards />)} />
          <Route path="/community" element={gated(<Community account={account} signIn={openSignIn} />)} />
          <Route path="/creator/pass" element={gated(<CreatorPass />)} />
          <Route path="/creator/earnings" element={gated(<Rewards creator />, 'creator')} />
          <Route path="/creator/agency" element={gated(<Agency config={settings} />, 'creator')} />
          <Route path="/merchant/offers" element={gated(<MerchantOffers config={settings} />)} />
          <Route path="/merchant/demand" element={gated(<DemandBank />, 'merchant')} />
          <Route path="/merchant/claims" element={gated(<MerchantClaims config={settings} />, 'merchant')} />
          <Route path="/staff/review" element={gated(<ReviewOffers config={settings} />, 'staff')} />
          <Route path="/staff/disputes" element={gated(<Disputes />, 'staff')} />
          <Route path="/staff/settings" element={gated(<Settings config={settings} />, 'staff')} />
          <Route path="/security" element={gated(<Security />)} />
          <Route path="*" element={<Page label="WORKSPACE" title="Page not found" description="Use the navigation to find your workspace."><Link className="button primary" to="/">Go to Explore</Link></Page>} />
        </Routes></Suspense>}</Result>}
      </main>
    </div>
    {signIn && <SignIn close={() => setSignIn(false)} />}
  </div>
}

function SignIn({ close }: { close: () => void }) {
  const [email, setEmail] = useState('')
  const status = useApi<{ email_otp: boolean }>('/auth/status')
  const client = useQueryClient()
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const target = dialog.current
    target?.showModal()
    return () => target?.close()
  }, [])
  return <dialog ref={dialog} className="dialog" onCancel={event => { event.preventDefault(); close() }} aria-labelledby="sign-in-title">
    <div className="dialog-body">
      <button className="icon-button dialog-close" aria-label="Close sign-in" onClick={close}><X size={20} /></button>
      <span className="section-icon"><KeyRound size={22} /></span>
      <h2 id="sign-in-title">Sign in</h2>
      <p className="muted">{email ? `Enter the code sent to ${email}.` : 'We’ll email you a one-time sign-in code.'}</p>
      <Result query={status}>{provider => !provider.email_otp ? <div className="feedback" role="status">Email sign-in is awaiting provider configuration.</div> :
        email ? <>
          <ActionForm key="verify" className="form bare" label="Verify and sign in" refresh={false} action={async form => {
            const session = await write<Account>('/auth/otp/verify', { email, code: form.get('code') })
            client.setQueryData(['/auth/me'], session)
            await client.invalidateQueries({ predicate: query => query.queryKey[0] !== '/auth/me' })
            close()
          }}><label>One-time code<input name="code" inputMode="numeric" autoComplete="one-time-code" required /></label></ActionForm>
          <button className="text-button" onClick={() => setEmail('')}>Change email</button>
        </> : <ActionForm key="request" className="form bare" label="Send code" refresh={false} action={async form => {
          const address = String(form.get('email')).trim()
          await write('/auth/otp/request', { email: address })
          setEmail(address)
        }}><label>Email address<input name="email" type="email" autoComplete="email" required /></label></ActionForm>}</Result>
    </div>
  </dialog>
}

function Security() {
  const status = useApi<{ enabled: boolean }>('/auth/totp')
  const [setup, setSetup] = useState<{ secret: string; uri: string }>()
  return <Page label="ACCOUNT" title="Account security" description="Set up an authenticator app for actions that require additional verification.">
    <Result query={status}>{totp => totp.enabled ? <div className="panel request"><p>Authenticator enabled.</p></div> :
      setup ? <ActionForm label="Verify authenticator" success="Authenticator enabled." action={async form => {
        await write('/auth/totp/confirm', { code: form.get('code') })
        setSetup(undefined)
      }}><label>Manual setup key<input readOnly value={setup.secret} /></label>
        <label>Authenticator code<input name="code" inputMode="numeric" autoComplete="one-time-code" required /></label></ActionForm> :
      <ActionForm label="Set up authenticator" action={async () => setSetup(await write('/auth/totp/enroll'))} />}</Result>
  </Page>
}
