/**
 * 环境自检
 *
 * 对应升级方案 I07：把「首次使用可能失败」变成「一次成功」。
 * 检查项覆盖运行时版本、依赖可用性、离线数据完整性，并给出可复制的修复指令。
 */

const fs = require('node:fs');
const path = require('node:path');
const { ENGINE_VERSION, CANONICAL_VERSION } = require('./chart');
const { loadTable } = require('./longitude');

const EXPECTED_NODE_MAJOR = 18;

/** 运行期自检。返回结构化报告，任何 blocking 项为 false 即视为环境不可用。 */
function verifyRuntime() {
  const checks = [];

  // 1. Node 版本
  const nodeMajor = Number(process.versions.node.split('.')[0]);
  checks.push({
    id: 'node_version',
    label: 'Node.js 版本',
    ok: nodeMajor >= EXPECTED_NODE_MAJOR,
    expected: `>= ${EXPECTED_NODE_MAJOR}`,
    actual: process.versions.node,
    blocking: true,
    remedy: nodeMajor >= EXPECTED_NODE_MAJOR
      ? null
      : `请升级 Node.js 至 ${EXPECTED_NODE_MAJOR} 或更高版本：brew install node@20`,
  });

  // 2. 权威引擎可用且版本符合锁定
  let engineOk = true;
  let engineActual = ENGINE_VERSION;
  try {
    // eslint-disable-next-line global-require
    require('iztro');
  } catch {
    engineOk = false;
  }
  checks.push({
    id: 'engine_available',
    label: `权威排盘引擎 ${ENGINE_VERSION}`,
    ok: engineOk,
    expected: `iztro@${ENGINE_VERSION}`,
    actual: engineOk ? ENGINE_VERSION : 'not installed',
    blocking: true,
    remedy: engineOk ? null : '请在 zwds-chart 目录执行：npm ci',
  });

  // 3. 版本锁定校验（防止 caret 浮动引入未验证版本）
  const pkgPath = path.join(__dirname, '..', 'package.json');
  let lockOk = true;
  let lockActual = null;
  try {
    const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf8'));
    lockActual = pkg?.dependencies?.iztro ?? null;
    lockOk = lockActual === ENGINE_VERSION;
  } catch {
    lockOk = false;
  }
  checks.push({
    id: 'engine_pinned',
    label: '引擎版本锁定',
    ok: lockOk,
    expected: `精确版本 ${ENGINE_VERSION}（禁止 ^ 或 ~）`,
    actual: lockActual,
    blocking: true,
    remedy: lockOk
      ? null
      : `请将 package.json 的 dependencies.iztro 改为精确版本 "${ENGINE_VERSION}"`,
  });

  // 4. 离线经度表可用
  let tableOk = true;
  let tableCount = 0;
  try {
    tableCount = loadTable()?.count ?? Object.keys(loadTable()?.entries || {}).length;
    tableOk = tableCount > 0;
  } catch {
    tableOk = false;
  }
  checks.push({
    id: 'longitude_table',
    label: '离线经度表',
    ok: tableOk,
    expected: '非空 JSON 映射',
    actual: tableOk ? `${tableCount} 条地名` : '读取失败',
    blocking: false,
    remedy: tableOk
      ? null
      : '请检查 data/longitudes.json 是否存在且格式正确（schema: zwds-longitudes-v1）',
  });

  // 5. 契约版本可读
  checks.push({
    id: 'canonical_version',
    label: '命盘契约版本',
    ok: CANONICAL_VERSION === '2.0',
    expected: '2.0',
    actual: CANONICAL_VERSION,
    blocking: false,
    remedy: null,
  });

  const blockingFailures = checks.filter((c) => c.blocking && !c.ok);
  const warnings = checks.filter((c) => !c.blocking && !c.ok);

  return {
    ok: blockingFailures.length === 0,
    engine: { name: 'iztro', version: ENGINE_VERSION },
    canonical_chart_version: CANONICAL_VERSION,
    runtime: { node: process.versions.node, platform: process.platform },
    checks,
    blocking_failures: blockingFailures.map((c) => c.id),
    warnings: warnings.map((c) => c.id),
    remedy_commands: checks.filter((c) => !c.ok && c.remedy).map((c) => c.remedy),
  };
}

module.exports = { verifyRuntime };