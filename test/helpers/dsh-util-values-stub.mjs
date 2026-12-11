// 测试替身：无损 JSON 快照。非 JSON 值（undefined、函数、NaN、Infinity）一律拒绝。
function assertLossless(value, path) {
  if (value === null) return
  const type = typeof value
  if (type === 'string' || type === 'boolean') return
  if (type === 'number') {
    if (!Number.isFinite(value)) throw new TypeError(`${path} is not lossless JSON`)
    return
  }
  if (Array.isArray(value)) {
    value.forEach((item, index) => assertLossless(item, `${path}[${index}]`))
    return
  }
  if (type === 'object') {
    for (const [key, item] of Object.entries(value)) assertLossless(item, `${path}.${key}`)
    return
  }
  throw new TypeError(`${path} is not lossless JSON`)
}

export function snapshotJsonValue(value) {
  assertLossless(value, 'value')
  return JSON.parse(JSON.stringify(value))
}
