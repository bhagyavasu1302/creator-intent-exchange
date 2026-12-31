import './style.css'
import { estimate, formatPaise, split, wholePaise } from './math.js'

const state = { pass: null, member: null, requests: [], offers: [], claims: [], demandThreshold: null }
const navigation = document.querySelector('#navigation')
const workspace = document.querySelector('#workspace')
const feedback = document.querySelector('#feedback')
const tabs = [
  ['Creator Pass', passPage],
  ['Member requests', memberPage],
  ['Merchant offers', merchantPage],
  ['Claim and verify', claimPage],
  ['Demand Bank', demandPage],
  ['Earnings calculator', calculatorPage],
]
let selected = 0

function node(tag, content, className) {
  const element = document.createElement(tag)
  if (content !== undefined) element.textContent = content
  if (className) element.className = className
  return element
}

function announce(message) {
  feedback.textContent = message
}

function form(title, fields, actionLabel, save) {
  const element = node('form', undefined, 'card form')
  element.append(node('h3', title))
  for (const [name, type = 'text', limits = {}] of fields) {
    const label = node('label', name)
    const input = node('input')
    input.name = name
    input.type = type
    input.required = true
    for (const [key, value] of Object.entries(limits)) input.setAttribute(key, value)
    label.append(input)
    element.append(label)
  }
  element.append(node('button', actionLabel, 'primary'))
  element.addEventListener('submit', event => {
    event.preventDefault()
    try {
      save(new FormData(element))
    } catch (error) {
      announce(error.message)
    }
  })
  return element
}

function action(label, apply) {
  const button = node('button', label, 'primary')
  button.type = 'button'
  button.addEventListener('click', apply)
  return button
}

function card(title, text, control) {
  const block = node('article', undefined, 'card')
  block.append(node('h3', title), node('p', text))
  if (control) block.append(control)
  return block
}

function body(title, description) {
  const heading = node('div', undefined, 'page-heading')
  heading.append(node('h2', title), node('p', description))
  const contents = node('div', undefined, 'grid')
  workspace.append(heading, contents)
  return contents
}

function passPage() {
  const content = body('Create a Creator Pass', 'Publish a pass and join it as a member to attribute rewards in this scenario.')
  content.append(state.pass ? card(state.pass, 'Creator Pass created for this scenario.') : form(
    'Creator', [['Creator or community name']], 'Create pass', values => {
      state.pass = values.get('Creator or community name').trim()
      if (!state.pass) throw new Error('Enter the creator or community name.')
      render('Creator Pass created.')
    },
  ))
  if (state.pass) content.append(state.member ? card(state.member, 'Community partner: ' + state.pass) : form(
    'Member', [['Member name']], 'Join community', values => {
      state.member = values.get('Member name').trim()
      if (!state.member) throw new Error('Enter the member name.')
      render('Community joined. Continue to Member requests.')
    },
  ))
  if (state.pass) {
    const paid = state.claims.filter(claim => claim.stage === 3)
    const earnings = paid.reduce((total, claim) => total + claim.offer.shares[1], 0n)
    content.append(card('Community earnings', `${formatPaise(earnings)} · ${paid.length} verified transactions`))
  }
}

const rupees = { min: '0.01', step: '0.01' }
const percentage = { min: '0', max: '100', step: '0.01' }
const positive = { min: '1', step: '1' }

function memberPage() {
  const content = body('Tell the exchange what you need', 'Add as many requests as your scenario needs. Category, market and budget are used to match offers.')
  content.append(form('New request', [['What do you need?'], ['Category'], ['Market'], ['Maximum price (₹)', 'number', rupees]], 'Save request', values => {
    state.requests.push({
      name: values.get('What do you need?').trim(), category: values.get('Category').trim(), market: values.get('Market').trim(),
      amount: wholePaise(values.get('Maximum price (₹)')),
    })
    render('Request saved.')
  }))
  for (const request of state.requests) {
    const offers = state.offers.filter(offer => matches(request, offer))
    content.append(card(request.name, `${request.market} · ${request.category} · Up to ${formatPaise(request.amount)} · ${offers.length} matching offers`))
  }
}

function matches(request, offer) {
  return request.category.toLowerCase() === offer.category.toLowerCase() &&
    request.market.toLowerCase() === offer.market.toLowerCase() &&
    offer.inventory > 0n && offer.price <= request.amount
}

function merchantPage() {
  const content = body('Publish a merchant offer', 'Set the price, inventory and reward shares, then see whether the offer meets any saved requests.')
  content.append(form('New offer', [
    ['Merchant'], ['Offer title'], ['Category'], ['Market'],
    ['Price (₹)', 'number', rupees], ['Reward pool (₹)', 'number', rupees],
    ['Available inventory', 'number', positive],
    ['Member share (%)', 'number', percentage], ['Creator share (%)', 'number', percentage],
  ], 'Publish offer', values => {
    const price = wholePaise(values.get('Price (₹)'))
    const reward = wholePaise(values.get('Reward pool (₹)'))
    if (reward > price) throw new Error('The reward pool must fit within the offer price.')
    const shares = split(reward, wholePaise(values.get('Member share (%)')), wholePaise(values.get('Creator share (%)')))
    state.offers.push({
      merchant: values.get('Merchant').trim(), name: values.get('Offer title').trim(), category: values.get('Category').trim(),
      market: values.get('Market').trim(), price, reward, inventory: BigInt(values.get('Available inventory')), shares,
    })
    render('Offer published in the scenario.')
  }))
  for (const offer of state.offers) content.append(card(offer.name, offerText(offer)))
}

function offerText(offer) {
  return `${offer.merchant} · ${offer.market} · ${formatPaise(offer.price)} · ${offer.inventory} available`
}

function claimPage() {
  const content = body('Claim and verify', 'Reserve an offer, confirm it as the merchant and member, then advance the simulated hold.')
  const available = state.offers.filter(offer => state.requests.some(request => matches(request, offer)))
  if (!state.member || available.length === 0) content.append(card('Waiting for a match', 'Join a community and add a request with a matching merchant offer.'))
  if (state.member) for (const offer of available) {
    content.append(card(offer.name, offerText(offer), action('Claim offer', () => {
      offer.inventory -= 1n
      const code = crypto.randomUUID()
      state.claims.push({ code, stage: 0, offer })
      render('Offer claimed.')
    })))
  }
  const labels = ['Claim reserved', 'Merchant confirmed', 'Member confirmed · On hold', 'Rewards released']
  const next = ['Confirm as merchant', 'Confirm as member', 'Release simulated hold']
  for (const claim of state.claims) {
    const [member, creator, platform] = claim.offer.shares
    const block = card(claim.offer.name + ' · ' + labels[claim.stage],
      claim.stage === 0 ? 'Single-use claim code: ' + claim.code :
        `Member ${formatPaise(member)} · Creator ${formatPaise(creator)} · Platform ${formatPaise(platform)}`)
    if (next[claim.stage]) block.append(action(next[claim.stage], () => {
      claim.stage += 1
      render(labels[claim.stage])
    }))
    content.append(block)
  }
}

function demandPage() {
  const content = body('Inspect grouped unmet demand', 'Set a visibility threshold. This scenario shows only unmet request totals, grouped by category and market.')
  content.append(form('Visibility rule', [['Minimum requests', 'number', { min: '2', step: '1' }]], 'Set minimum', values => {
    state.demandThreshold = Number(values.get('Minimum requests'))
    render('Demand threshold applied.')
  }))
  if (state.demandThreshold === null) return
  const groups = new Map()
  for (const request of state.requests.filter(item => !state.offers.some(offer => matches(item, offer)))) {
    const key = JSON.stringify([request.category.toLowerCase(), request.market.toLowerCase()])
    const group = groups.get(key) || { category: request.category, market: request.market, count: 0 }
    group.count += 1
    groups.set(key, group)
  }
  const visible = [...groups.values()].filter(group => group.count >= state.demandThreshold)
  if (visible.length === 0) content.append(card('No visible groups', 'No unmatched category and market group meets the scenario threshold.'))
  for (const group of visible) content.append(card(group.category, `${group.market} · ${group.count} unmet requests`))
}

function calculatorPage() {
  const content = body('Estimate creator earnings', 'Enter your own assumptions to see an illustrative monthly result.')
  const result = node('div', undefined, 'card')
  result.append(node('h3', 'Monthly estimate'), node('p', 'Enter inputs to calculate an estimate.'))
  content.append(form('Your assumptions', [
    ['Follower count', 'number', positive], ['Members joining (%)', 'number', percentage],
    ['Monthly purchase rate (%)', 'number', percentage], ['Creator earnings per purchase (₹)', 'number', rupees],
  ], 'Calculate', values => {
    const model = estimate(
      BigInt(values.get('Follower count')), wholePaise(values.get('Members joining (%)')),
      wholePaise(values.get('Monthly purchase rate (%)')), wholePaise(values.get('Creator earnings per purchase (₹)')),
    )
    result.replaceChildren(node('h3', formatPaise(model.earnings)), node('p', `${model.members.toLocaleString('en-IN')} members · ${model.purchases.toLocaleString('en-IN')} monthly purchases`))
    announce('Estimate updated.')
  }), result)
}

function render(message = '') {
  navigation.replaceChildren()
  for (const [index, [label]] of tabs.entries()) {
    const button = node('button', label)
    button.type = 'button'
    if (selected === index) button.setAttribute('aria-current', 'step')
    button.addEventListener('click', () => { selected = index; render(); navigation.children[index].focus() })
    navigation.append(button)
  }
  workspace.replaceChildren()
  tabs[selected][1]()
  announce(message)
}

render()
