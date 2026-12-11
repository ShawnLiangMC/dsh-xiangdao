// 测试替身：按本机 DSH 0.2.2-rc.5 的 dsh-tools 契约实现 defineTool 与参数校验。
// 目的是在没有 DSH 的环境里也能拦住 schema 写错（多余字段、缺 additionalProperties、required 误用等）。
// 需要高保真校验时，用 DSH_TOOLS_LIB 指向真实的 dsh-tools lib/index.js。

const ANNOTATION_KEYS = ['description', 'title', 'default', 'examples']

export class ToolArgsError extends Error {
  constructor(violations) {
    super(`invalid arguments: ${violations.join('; ')}`)
    this.name = 'ToolArgsError'
    this.code = 'INVALID_ARGS'
    this.violations = violations
  }
}

function authorError(message) {
  throw new Error(`value schema DSL: ${message}`)
}

function assertKeys(source, path, allowed) {
  for (const key of Object.keys(source)) {
    if (!allowed.includes(key)) authorError(`${path}.${key} is not supported by the value schema DSL`)
  }
}

function compileNode(input, path, allowRequired) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) authorError(`${path} must be a value schema object`)
  const authorKeys = [...ANNOTATION_KEYS, ...(allowRequired ? ['required'] : [])]

  if (Object.hasOwn(input, 'oneOf')) {
    assertKeys(input, path, [...authorKeys, 'oneOf', 'type'])
    if (Object.hasOwn(input, 'type')) authorError(`${path} cannot declare both type and oneOf`)
    if (!Array.isArray(input.oneOf) || input.oneOf.length < 2) {
      authorError(`${path}.oneOf must be an array of at least two value schemas`)
    }
    return { oneOf: input.oneOf.map((branch, index) => compileNode(branch, `${path}.oneOf[${index}]`, false)) }
  }

  switch (input.type) {
    case 'json':
      assertKeys(input, path, [...authorKeys, 'type'])
      return {}
    case 'object': {
      assertKeys(input, path, [...authorKeys, 'type', 'properties', 'additionalProperties'])
      if (typeof input.additionalProperties !== 'boolean') {
        authorError(`${path}.additionalProperties must be explicitly true or false`)
      }
      const node = { type: 'object', additionalProperties: input.additionalProperties }
      if (input.properties) {
        node.properties = {}
        const required = []
        for (const [key, value] of Object.entries(input.properties)) {
          if (Object.hasOwn(value, 'required') && value.required !== true) {
            authorError(`${path}.properties.${key}.required must be true when present`)
          }
          if (value?.required === true) required.push(key)
          node.properties[key] = compileNode(value, `${path}.properties.${key}`, true)
        }
        if (required.length > 0) node.required = required
      }
      return node
    }
    case 'array':
      assertKeys(input, path, [...authorKeys, 'type', 'items'])
      return input.items ? { type: 'array', items: compileNode(input.items, `${path}.items`, false) } : { type: 'array' }
    case 'string':
    case 'number':
    case 'integer':
    case 'boolean':
    case 'null': {
      assertKeys(input, path, [...authorKeys, 'type', 'enum', 'const'])
      const node = { type: input.type }
      if (Object.hasOwn(input, 'enum')) {
        if (!Array.isArray(input.enum) || input.enum.length === 0) {
          authorError(`${path}.enum must be a non-empty array of scalar values`)
        }
        node.enum = [...input.enum]
      }
      if (Object.hasOwn(input, 'const')) node.const = input.const
      return node
    }
    default:
      authorError(`${path}.type must be string/number/integer/boolean/null/array/object/json, or use oneOf`)
  }
}

function typeMatches(type, value) {
  switch (type) {
    case 'string':
      return typeof value === 'string'
    case 'number':
      return typeof value === 'number' && Number.isFinite(value)
    case 'integer':
      return Number.isInteger(value)
    case 'boolean':
      return typeof value === 'boolean'
    case 'null':
      return value === null
    case 'array':
      return Array.isArray(value)
    case 'object':
      return value !== null && typeof value === 'object' && !Array.isArray(value)
    default:
      return true
  }
}

function validate(schema, value, path) {
  if (!schema || typeof schema !== 'object') return []
  if (Array.isArray(schema.oneOf)) {
    const matches = schema.oneOf.filter((branch) => validate(branch, value, path).length === 0).length
    return matches === 1 ? [] : [`"${path}" must match exactly one oneOf branch (matched ${matches})`]
  }
  const violations = []
  if (schema.type && !typeMatches(schema.type, value)) {
    violations.push(`"${path}" must be ${schema.type}`)
    return violations
  }
  if (Object.hasOwn(schema, 'const') && value !== schema.const) violations.push(`"${path}" must equal ${JSON.stringify(schema.const)}`)
  if (Array.isArray(schema.enum) && !schema.enum.includes(value)) {
    violations.push(`"${path}" must be one of ${schema.enum.map((entry) => JSON.stringify(entry)).join(', ')}`)
  }
  if (schema.type === 'object' && value !== null && typeof value === 'object') {
    for (const key of schema.required ?? []) {
      if (!Object.hasOwn(value, key)) violations.push(`"${path}.${key}" is required`)
    }
    const properties = schema.properties ?? {}
    for (const [key, child] of Object.entries(value)) {
      if (Object.hasOwn(properties, key)) {
        violations.push(...validate(properties[key], child, `${path}.${key}`))
      } else if (schema.additionalProperties === false) {
        violations.push(`"${path}.${key}" is not allowed`)
      }
    }
  }
  if (schema.type === 'array' && Array.isArray(value) && schema.items) {
    value.forEach((item, index) => violations.push(...validate(schema.items, item, `${path}[${index}]`)))
  }
  return violations
}

export function defineTool(options) {
  if (typeof options?.name !== 'string' || options.name === '') throw new Error('defineTool: name is required')
  if (typeof options.description !== 'string') throw new Error(`defineTool(${options.name}): description is required`)
  if (options.timeoutMs !== undefined && (!Number.isFinite(options.timeoutMs) || options.timeoutMs <= 0)) {
    throw new Error(`defineTool(${options.name}): timeoutMs must be a positive finite number`)
  }
  const output = options.output
  if (!output || typeof output !== 'object' || typeof output.render !== 'function') {
    throw new TypeError(`tool "${options.name}" must declare output { schema, render, presentationMeta? }`)
  }

  const parameters = { type: 'object', properties: {}, required: [] }
  for (const [key, value] of Object.entries(options.parameters ?? {})) {
    if (Object.hasOwn(value, 'required') && value.required !== true) {
      authorError(`parameters.${key}.required must be true when present`)
    }
    if (value?.required === true) parameters.required.push(key)
    parameters.properties[key] = compileNode(value, `parameters.${key}`, true)
  }
  if (parameters.required.length === 0) delete parameters.required
  const outputSchema = compileNode(output.schema, 'schema', false)

  return {
    name: options.name,
    description: options.description,
    parameters,
    output: { schema: outputSchema, render: (args, value) => output.render(args, value) },
    async execute(args, exec) {
      const violations = validate(parameters, args ?? {}, '')
      if (violations.length > 0) throw new ToolArgsError(violations)
      return options.execute(args, exec)
    },
  }
}

/** 与真实 register() 相同的最低要求，供测试里的假 ctx 使用。 */
export function assertRegistrable(definition) {
  const output = definition?.output
  if (output === undefined || typeof output !== 'object' || typeof output.render !== 'function') {
    throw new TypeError(`tool "${definition?.name}" must declare output { schema, render, presentationMeta? }`)
  }
}
