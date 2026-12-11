// 测试替身：schemastery 的最小子集（string / number / boolean / object + default + required）。
function leaf(kind) {
  const node = { kind, defaultValue: undefined, required: false }
  const api = {
    node,
    default(value) {
      node.defaultValue = value
      return api
    },
    required() {
      node.required = true
      return api
    },
    description() {
      return api
    },
  }
  return api
}

const Schema = {
  string: () => leaf('string'),
  number: () => leaf('number'),
  boolean: () => leaf('boolean'),
  union: (values) => leaf('union'),
  object(shape) {
    return {
      kind: 'object',
      shape,
      parse(value = {}) {
        const out = {}
        for (const [key, schema] of Object.entries(shape)) {
          const given = value[key]
          if (given === undefined) {
            if (schema.node.required) throw new Error(`${key} is required`)
            out[key] = schema.node.defaultValue
          } else {
            if (schema.node.kind !== 'union' && typeof given !== schema.node.kind) {
              throw new Error(`${key} must be ${schema.node.kind}`)
            }
            out[key] = given
          }
        }
        return out
      },
    }
  },
}

export default Schema
