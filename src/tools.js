/** DSH 工具定义：把司香的五个内核工具与一个自检工具注册给模型。 */
import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools'
import { runDoctor } from './doctor.js'

const DISCLAIMER = '所有内容是传统文化与用香参考，不构成医疗、法律、投资建议。'
const MAX_RANGE_DAYS = 60
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/
const DATETIME_RE = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?$/

const renderObject = (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }]
const renderText = (_args, value) => [{ type: 'text', text: value }]

function requireText(value, field) {
  if (typeof value !== 'string' || value.trim() === '') throw new ToolArgsError([`${field} 不能为空`])
  return value.trim()
}

function optionalText(value) {
  return typeof value === 'string' ? value.trim() : ''
}

function isRealDate(text) {
  const [year, month, day] = text.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, day))
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day
}

function requireDate(value, field) {
  const text = requireText(value, field)
  if (!DATE_RE.test(text) || !isRealDate(text)) {
    throw new ToolArgsError([`${field} 必须是 YYYY-MM-DD 格式的真实日期，收到 ${text}`])
  }
  return text
}

function requireDateTime(value, field) {
  const text = requireText(value, field)
  if (!DATETIME_RE.test(text)) {
    throw new ToolArgsError([`${field} 必须是 ISO 8601 日期时间（如 1993-05-03T11:55:00），收到 ${text}`])
  }
  return text
}

function requireIntInRange(value, field, min, max) {
  if (!Number.isInteger(value) || value < min || value > max) {
    throw new ToolArgsError([`${field} 必须是 ${min} 到 ${max} 之间的整数`])
  }
  return value
}

function requireNumberInRange(value, field, min, max) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max) {
    throw new ToolArgsError([`${field} 必须是 ${min} 到 ${max} 之间的数字`])
  }
  return value
}

function requireStringArray(value, field) {
  if (!Array.isArray(value) || value.some((item) => typeof item !== 'string')) {
    throw new ToolArgsError([`${field} 必须是字符串数组`])
  }
  return value.map((item) => item.trim()).filter(Boolean)
}

function parseJson(text, toolName) {
  try {
    return JSON.parse(text)
  } catch {
    throw new Error(`[dsh-xiangdao] ${toolName} 返回的不是 JSON：${text.slice(0, 200)}`)
  }
}

function callOptions(settings, exec) {
  return { signal: exec?.signal, timeoutMs: settings.callTimeoutMs }
}

function chatTool({ settings, bridge, sessions }) {
  return defineTool({
    name: 'xiangdao_chat',
    description: [
      '司香对话式渐进解读：把用户这一句话的原话传进来，返回本轮该讲的卡片、追问与阶段进度。',
      '用法：每轮只传一句用户原话，不要改写；session_id 首次留空，之后把返回的 session_id 原样回传。',
      '返回的 replies 里 kind 为 stage 的卡片含 digest（通俗解读）与 items（依据），照原文讲给用户，不要改数字。',
      '六节讲完后返回 report_id，用 xiangdao_report 导出。',
      '出生信息属于个人数据：未取得用户同意前不要追问或代填。',
      DISCLAIMER,
    ].join(''),
    parameters: {
      message: { type: 'string', required: true, description: '用户这句话的原话，不要改写' },
      session_id: { type: 'string', description: '会话编号；首次调用留空，之后原样回传' },
      new_session: { type: 'boolean', description: '为 true 时丢弃当前会话重新开始（用户明确要重来时用）' },
    },
    output: { schema: { type: 'object', additionalProperties: true }, render: renderObject },
    async execute(args, exec) {
      const message = requireText(args.message, 'message')
      const agent = exec?.agent
      const key = settings.autoSession && agent !== null && typeof agent === 'object' ? agent : null
      let sessionId = args.new_session === true ? '' : optionalText(args.session_id)
      if (key) {
        if (args.new_session === true) sessions.delete(key)
        else if (!sessionId) sessionId = sessions.get(key) ?? ''
      }
      const text = await bridge.callTool('xiangdao_chat', { session_id: sessionId, message }, callOptions(settings, exec))
      const value = parseJson(text, 'xiangdao_chat')
      if (key && typeof value?.session_id === 'string' && value.session_id) sessions.set(key, value.session_id)
      return value
    },
  })
}

function planTool({ settings, bridge }) {
  return defineTool({
    name: 'xiangdao_plan',
    description: [
      '一次性生成用香方案：需要出生日期时间、用香日期与场景，返回香品、构成、器具、流程与安全边界。',
      '只在用户已明确同意个人信息处理告知时调用；consent 未取得时不要传 true。',
      '用户是未成年人时把 is_minor 设为 true。',
      '输出带来源、断言等级与规则编号，照原文转述，不要改数字。',
      DISCLAIMER,
    ].join(''),
    parameters: {
      birth_datetime: { type: 'string', required: true, description: '公历出生日期时间，ISO 8601，如 1993-05-03T11:55:00' },
      use_date: { type: 'string', required: true, description: '用香日期 YYYY-MM-DD' },
      scene: { type: 'string', required: true, description: '用香场景，如 静坐、阅读、待客' },
      consent: { type: 'boolean', required: true, description: '用户是否已确认个人信息处理告知' },
      timezone: { type: 'string', description: '出生地时区，默认 Asia/Shanghai' },
      gender: { type: 'string', description: '男 或 女，可空' },
      use_hour: { type: 'integer', description: '用香时辰，0 至 23，可空' },
      duration_min: { type: 'integer', description: '可用时长（分钟），5 至 480，可空' },
      question: { type: 'string', description: '用户想问的事，可空' },
      tools: { type: 'array', items: { type: 'string' }, description: '手边可用的器具，如 香炉、香灰' },
      avoid_materials: { type: 'array', items: { type: 'string' }, description: '要规避的香材，可空' },
      is_minor: { type: 'boolean', description: '用户是否为未成年人；为 true 时进入未成年人严格模式' },
      longitude: { type: 'number', description: '出生地经度，用于真太阳时校准，可空' },
      latitude: { type: 'number', description: '出生地纬度，可空' },
    },
    output: { schema: { type: 'object', additionalProperties: true }, render: renderObject },
    async execute(args, exec) {
      const payload = {
        birth_datetime: requireDateTime(args.birth_datetime, 'birth_datetime'),
        use_date: requireDate(args.use_date, 'use_date'),
        scene: requireText(args.scene, 'scene'),
        consent: args.consent,
      }
      if (args.consent !== true) throw new ToolArgsError(['consent 必须为 true：先向用户说明个人信息处理告知并取得同意'])
      if (optionalText(args.timezone)) payload.timezone = optionalText(args.timezone)
      if (optionalText(args.gender)) payload.gender = optionalText(args.gender)
      if (args.use_hour !== undefined) payload.use_hour = requireIntInRange(args.use_hour, 'use_hour', 0, 23)
      if (args.duration_min !== undefined) payload.duration_min = requireIntInRange(args.duration_min, 'duration_min', 5, 480)
      if (optionalText(args.question)) payload.question = optionalText(args.question)
      if (args.tools !== undefined) payload.tools = requireStringArray(args.tools, 'tools')
      if (args.avoid_materials !== undefined) payload.avoid_materials = requireStringArray(args.avoid_materials, 'avoid_materials')
      if (args.is_minor !== undefined) payload.is_minor = args.is_minor === true
      if (args.longitude !== undefined) payload.longitude = requireNumberInRange(args.longitude, 'longitude', -180, 180)
      if (args.latitude !== undefined) payload.latitude = requireNumberInRange(args.latitude, 'latitude', -90, 90)

      const text = await bridge.callTool('xiangdao_plan', payload, callOptions(settings, exec))
      return parseJson(text, 'xiangdao_plan')
    },
  })
}

function reportTool({ settings, bridge }) {
  return defineTool({
    name: 'xiangdao_report',
    description: '导出完整报告：把 xiangdao_chat 返回的 report_id 换成 Markdown 或 HTML 全文。报告只存在于内核进程内存里，过期或进程重启后需要重新生成。',
    parameters: {
      report_id: { type: 'string', required: true, description: 'xiangdao_chat 返回的报告编号' },
      format: { type: 'string', enum: ['md', 'html'], default: 'md', description: '导出格式，默认 md' },
    },
    output: { schema: { type: 'string' }, render: renderText },
    async execute(args, exec) {
      const reportId = requireText(args.report_id, 'report_id')
      const format = args.format === 'html' ? 'html' : 'md'
      return bridge.callTool('xiangdao_report', { report_id: reportId, format }, callOptions(settings, exec))
    },
  })
}

function dateSelectTool({ settings, bridge }) {
  return defineTool({
    name: 'xiangdao_date_select',
    description: [
      '择吉：在日期范围内挑适合用香的日子，返回候选与理由。区间最长 60 天。',
      '分数只表示传统偏好匹配度，不代表传统吉凶或现实结果。',
      DISCLAIMER,
    ].join(''),
    parameters: {
      start: { type: 'string', required: true, description: '起始日期 YYYY-MM-DD' },
      end: { type: 'string', required: true, description: '结束日期 YYYY-MM-DD' },
      timezone: { type: 'string', description: '时区，默认 Asia/Shanghai' },
      user_animal: { type: 'string', description: '用户生肖，可空' },
      exclude_weekdays: { type: 'array', items: { type: 'integer' }, description: '要排除的星期，0 为周一，6 为周日' },
    },
    output: { schema: { type: 'object', additionalProperties: true }, render: renderObject },
    async execute(args, exec) {
      const start = requireDate(args.start, 'start')
      const end = requireDate(args.end, 'end')
      const days = Math.round((Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86400000) + 1
      if (days < 1) throw new ToolArgsError(['end 不能早于 start'])
      if (days > MAX_RANGE_DAYS) throw new ToolArgsError([`区间 ${days} 天超过上限 ${MAX_RANGE_DAYS} 天，请缩短范围`])

      const payload = { start, end }
      if (optionalText(args.timezone)) payload.timezone = optionalText(args.timezone)
      if (optionalText(args.user_animal)) payload.user_animal = optionalText(args.user_animal)
      if (args.exclude_weekdays !== undefined) {
        if (!Array.isArray(args.exclude_weekdays)) throw new ToolArgsError(['exclude_weekdays 必须是整数数组'])
        payload.exclude_weekdays = args.exclude_weekdays.map((day, index) =>
          requireIntInRange(day, `exclude_weekdays[${index}]`, 0, 6),
        )
      }

      const text = await bridge.callTool('xiangdao_date_select', payload, callOptions(settings, exec))
      return parseJson(text, 'xiangdao_date_select')
    },
  })
}

function capabilitiesTool({ settings, bridge }) {
  return defineTool({
    name: 'xiangdao_capabilities',
    description: '能力清单：返回司香已接入的全部能力、触发词与所需信息。不确定该用哪个工具时先调它。',
    parameters: {},
    output: { schema: { type: 'object', additionalProperties: true }, render: renderObject },
    async execute(_args, exec) {
      const text = await bridge.callTool('xiangdao_capabilities', {}, callOptions(settings, exec))
      return parseJson(text, 'xiangdao_capabilities')
    },
  })
}

function doctorTool({ settings, bridge }) {
  return defineTool({
    name: 'xiangdao_doctor',
    description: '环境自检：逐项检查 Python、内核、六个技能包、Node 与内核握手，返回缺什么、怎么补。其他 xiangdao 工具报错时先调它。',
    parameters: {
      probe: { type: 'boolean', description: '是否真的拉起内核进程做一次握手，默认 true' },
    },
    output: { schema: { type: 'object', additionalProperties: true }, render: renderObject },
    async execute(args) {
      return runDoctor(settings, { probe: args.probe !== false, bridge })
    },
  })
}

/**
 * @param options.settings resolveSettings 的结果
 * @param options.bridge XiangdaoBridge 或同形替身
 * @param options.sessions 自动会话绑定表（agent -> session_id），默认新建
 */
export function buildTools({ settings, bridge, sessions = new WeakMap() }) {
  return [
    chatTool({ settings, bridge, sessions }),
    planTool({ settings, bridge }),
    reportTool({ settings, bridge }),
    dateSelectTool({ settings, bridge }),
    capabilitiesTool({ settings, bridge }),
    doctorTool({ settings, bridge }),
  ]
}
