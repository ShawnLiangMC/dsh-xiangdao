#!/usr/bin/env node
/** 终端版环境自检：node bin/doctor.mjs [--kernel <路径>] [--skills <路径>] [--python <路径>] [--node <路径>] [--no-probe] */
import { XiangdaoBridge } from '../src/bridge.js'
import { runDoctor } from '../src/doctor.js'
import { resolveSettings } from '../src/settings.js'

const USAGE = `用法：node bin/doctor.mjs [选项]

  --kernel <路径>   内核目录（含 xiangdao/ 与 content/）
  --skills <路径>   六个技能包的根目录
  --python <路径>   Python 解释器
  --node <路径>     Node 解释器
  --no-probe        只做静态检查，不拉起内核进程
  -h, --help        显示本说明

退出码：0 环境就绪；1 有检查项未通过；2 参数错误。`

const overrides = {}
let probe = true
const argv = process.argv.slice(2)
for (let index = 0; index < argv.length; index += 1) {
  const arg = argv[index]
  if (arg === '--kernel') overrides.kernelPath = argv[++index]
  else if (arg === '--skills') overrides.skillsRoot = argv[++index]
  else if (arg === '--python') overrides.pythonPath = argv[++index]
  else if (arg === '--node') overrides.nodePath = argv[++index]
  else if (arg === '--no-probe') probe = false
  else if (arg === '--help' || arg === '-h') {
    console.log(USAGE)
    process.exit(0)
  } else {
    console.error(`未知参数：${arg}\n\n${USAGE}`)
    process.exit(2)
  }
}

const settings = resolveSettings(overrides)
const bridge = new XiangdaoBridge(settings)
try {
  const report = await runDoctor(settings, { probe, bridge })
  console.log(JSON.stringify(report, null, 2))
  process.exitCode = report.ok ? 0 : 1
} finally {
  bridge.stop()
}
