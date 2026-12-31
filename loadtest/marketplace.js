import http from 'k6/http'
import { check } from 'k6'
import { SharedArray } from 'k6/data'
import exec from 'k6/execution'

const origin = __ENV.IX_LOAD_ORIGIN
const poolFile = __ENV.IX_LOAD_SESSIONS
const mode = __ENV.IX_LOAD_MODE || 'browse'
const sessions = new SharedArray('isolated test sessions', () => {
  if (!poolFile) throw new Error('Set IX_LOAD_SESSIONS to a local JSON file.')
  return JSON.parse(open(poolFile))
})
if (!origin || !sessions.length) throw new Error('Provide an isolated test origin and session pool.')
if (!['browse', 'claims'].includes(mode)) throw new Error('Use browse or claims mode.')

const rate = Number(__ENV.IX_LOAD_RATE || (mode === 'browse' ? 300 : 2000))
export const options = {
  scenarios: {
    [mode]: {
      executor: 'constant-arrival-rate',
      rate,
      timeUnit: mode === 'browse' ? '1s' : '1m',
      duration: __ENV.IX_LOAD_DURATION || '2m',
      preAllocatedVUs: Number(__ENV.IX_LOAD_VUS || 100),
      maxVUs: Number(__ENV.IX_LOAD_MAX_VUS || 300),
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    dropped_iterations: ['count==0'],
    ...(mode === 'browse' ? { http_req_duration: ['p(95)<300'] } : {}),
  },
}

export default function () {
  const index = exec.scenario.iterationInTest
  if (mode === 'claims' && index >= sessions.length) exec.test.abort('Provide one member session per claim attempt.')
  const session = sessions[index % sessions.length]
  const params = { headers: { Cookie: session.cookie }, tags: { workflow: mode } }
  if (mode === 'browse') {
    check(http.get(`${origin}/api/offers`, params), { 'browse succeeded': result => result.status === 200 })
    return
  }

  if (!session.offerId) exec.test.abort('Each claim session needs an offerId with available capacity.')
  params.headers['Idempotency-Key'] = `${session.runId}-${index}`
  check(http.post(`${origin}/api/offers/${session.offerId}/claims`, null, params), {
    'claim created': result => result.status === 201,
  })
}
