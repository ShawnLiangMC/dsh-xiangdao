#!/usr/bin/env node
/**
 * 把 Python 内核与（可选）六个技能包复制进 vendor/，让插件脱离源码仓库独立分发。
 *
 *   node scripts/vendor.mjs --kernel <xiangdao-agent 路径> [--skills <技能包根目录>] [--clean]
 *
 * 内核只复制运行期需要的 xiangdao/ 与 content/；assets/ 只给 Web 界面用，不复制。
 */
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { PACKAGE_ROOT, SKILL_DIRS } from '../src/settings.js'

// node_modules 是运行期依赖：星座本命盘（engine/astro）与紫微（iztro）都要用，必须保留。
const SKIP = new Set(['__pycache__', '.git', '.DS_Store', '.pytest_cache'])
const filter = (source) => {
  const name = source.split(/[\\/]/).pop() ?? ''
  return !SKIP.has(name) && !name.endsWith('.pyc')
}

function sizeOf(path) {
  let total = 0
  const stack = [path]
  while (stack.length > 0) {
    const current = stack.pop()
    const info = statSync(current)
    if (info.isDirectory()) {
      for (const name of readdirSync(current)) stack.push(join(current, name))
    } else {
      total += info.size
    }
  }
  return total
}

function declaredLicense(root) {
  const sources = [
    ['manifest.json', (json) => json.license ?? json.metadata?.license],
    ['package.json', (json) => json.license],
  ]
  for (const [file, pick] of sources) {
    const path = join(root, file)
    if (!existsSync(path)) continue
    try {
      const value = pick(JSON.parse(readFileSync(path, 'utf8')))
      if (value) return String(value)
    } catch {
      // 继续尝试下一个文件
    }
  }
  const skill = join(root, 'SKILL.md')
  if (existsSync(skill)) {
    const match = readFileSync(skill, 'utf8').match(/^license:\s*(.+)$/im)
    if (match) return match[1].trim()
  }
  return '未声明（分发前必须核实）'
}

const argv = process.argv.slice(2)
let kernelSrc = ''
let skillsSrc = ''
let clean = false
for (let index = 0; index < argv.length; index += 1) {
  const arg = argv[index]
  if (arg === '--kernel') kernelSrc = argv[++index] ?? ''
  else if (arg === '--skills') skillsSrc = argv[++index] ?? ''
  else if (arg === '--clean') clean = true
  else {
    console.error(`未知参数：${arg}`)
    process.exit(2)
  }
}
if (!kernelSrc) {
  console.error('必须提供 --kernel <xiangdao-agent 路径>')
  process.exit(2)
}

const kernelRoot = resolve(kernelSrc)
if (!existsSync(join(kernelRoot, 'xiangdao', 'mcp_server.py'))) {
  console.error(`内核目录不完整（缺少 xiangdao/mcp_server.py）：${kernelRoot}`)
  process.exit(2)
}

const vendorRoot = join(PACKAGE_ROOT, 'vendor')
if (clean && existsSync(vendorRoot)) rmSync(vendorRoot, { recursive: true, force: true })

const kernelDest = join(vendorRoot, 'kernel')
mkdirSync(kernelDest, { recursive: true })
for (const part of ['xiangdao', 'content']) {
  const from = join(kernelRoot, part)
  if (!existsSync(from)) {
    console.error(`内核缺少 ${part}/：${from}`)
    process.exit(2)
  }
  cpSync(from, join(kernelDest, part), { recursive: true, filter })
}
console.log(`内核已复制到 ${kernelDest}（${(sizeOf(kernelDest) / 1048576).toFixed(2)} MB）`)

if (skillsSrc) {
  const skillsRoot = resolve(skillsSrc)
  const skillsDest = join(vendorRoot, 'skills')
  mkdirSync(skillsDest, { recursive: true })
  const notices = [
    '# 随包分发的技能包与许可',
    '',
    '许可字段取自各技能包的 manifest.json / package.json / SKILL.md；分发前请逐包复核。',
    '',
  ]
  for (const name of Object.values(SKILL_DIRS)) {
    const from = join(skillsRoot, name)
    if (!existsSync(from)) {
      console.error(`技能包缺失：${from}`)
      process.exit(2)
    }
    cpSync(from, join(skillsDest, name), { recursive: true, filter })
    const declared = declaredLicense(from)
    notices.push(`- \`${name}\`：${declared}`)
    console.log(`技能包 ${name}：${declared}`)
  }
  writeFileSync(join(skillsDest, 'LICENSES.md'), `${notices.join('\n')}\n`, 'utf8')
  console.log(`技能包已复制到 ${skillsDest}（${(sizeOf(skillsDest) / 1048576).toFixed(2)} MB）`)
} else {
  console.log('未提供 --skills：技能包仍需通过 config.skillsRoot 或 XIANGDAO_SKILLS_ROOT 指定。')
}
