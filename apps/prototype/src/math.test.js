import assert from 'node:assert/strict'
import test from 'node:test'
import { estimate, formatPaise, split, wholePaise } from './math.js'

test('Goa split conserves the reward pool', () => {
  assert.deepEqual(split(wholePaise('1350'), 5000n, 3000n), [67500n, 40500n, 27000n])
  assert.deepEqual(split(1n, 5000n, 3000n), [1n, 0n, 0n])
  assert.throws(() => split(10n, 6000n, 6000n))
})

test('calculator derives whole members, transactions and earnings from inputs', () => {
  const scenario = estimate(1000000n, 500n, 1000n, 6000n)
  assert.deepEqual(scenario, { members: 50000n, purchases: 5000n, earnings: 30000000n })
  assert.equal(formatPaise(scenario.earnings), '₹3,00,000.00')
})
