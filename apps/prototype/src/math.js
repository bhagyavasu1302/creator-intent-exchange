export function wholePaise(value) {
  const [major, minor = ''] = String(value).trim().split('.')
  return BigInt(major) * 100n + BigInt(minor.padEnd(2, '0'))
}

export function split(pool, member, creator) {
  const shares = [member, creator, 10000n - member - creator]
  if (pool < 0n || shares.some(share => share < 0n)) throw new Error('Shares must total 100% or less.')
  const amounts = shares.map(share => pool * share / 10000n)
  const priority = shares.map((share, index) => ({ index, remainder: pool * share % 10000n }))
    .sort((first, second) => Number(second.remainder - first.remainder))
  const remainder = pool - amounts.reduce((total, amount) => total + amount, 0n)
  for (let index = 0; index < Number(remainder); index += 1) amounts[priority[index].index] += 1n
  return amounts
}

export function estimate(followers, joinBasisPoints, purchaseBasisPoints, rewardPaise) {
  const members = followers * joinBasisPoints / 10000n
  const purchases = members * purchaseBasisPoints / 10000n
  return { members, purchases, earnings: purchases * rewardPaise }
}

export function formatPaise(value) {
  const units = (value / 100n).toLocaleString('en-IN')
  return '₹' + units + '.' + String(value % 100n).padStart(2, '0')
}
