#!/usr/bin/env node
/**
 * zwds-chart CLI 入口
 *
 * Shell 契约：
 * - 标准输入：单行或多行 JSON（解析前 trim）
 * - 标准输出：单行 JSON。解析顶层 success；为 true 时使用 data，为 false 时读 error
 * - 失败时错误写入 stderr 并以非零码退出，便于消费方区分成功/失败流
 */

const { buildChart } = require('./chart');
const { ENGINE_NAME, ENGINE_VERSION, CANONICAL_VERSION } = require('./chart');
const { verifyRuntime } = require('./selftest');

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  return Buffer.concat(chunks).toString('utf8');
}

/**
 * 构造失败响应。
 * 必须序列化为字符串后再写入 stdout —— 直接写对象会抛 ERR_INVALID_ARG_TYPE，
 * 从而掩盖真实错误。
 */
function fail(message, code = 'E_CHART') {
  return JSON.stringify({ success: false, error: { code, message: String(message) } });
}

async function main() {
  const raw = await readStdin();
  const trimmed = raw.trim();

  if (!trimmed) {
    process.stdout.write(
      fail('empty stdin; 需要提供 JSON 载荷', 'E_EMPTY_INPUT'),
    );
    process.exit(1);
    return;
  }

  let payload;
  try {
    payload = JSON.parse(trimmed);
  } catch (err) {
    process.stdout.write(fail(`invalid JSON: ${err.message}`, 'E_PARSE'));
    process.exit(1);
    return;
  }

  // 内建动作：环境自检
  if (payload.action === 'selftest') {
    const report = verifyRuntime();
    process.stdout.write(JSON.stringify({ success: report.ok, data: report }));
    process.exit(report.ok ? 0 : 1);
    return;
  }

  // 内建动作：版本信息
  if (payload.action === 'version') {
    process.stdout.write(
      JSON.stringify({
        success: true,
        data: {
          engine: ENGINE_NAME,
          engine_version: ENGINE_VERSION,
          canonical_chart_version: CANONICAL_VERSION,
          node: process.version,
        },
      }),
    );
    return;
  }

  try {
    const data = buildChart(payload);
    process.stdout.write(JSON.stringify({ success: true, data }));
  } catch (err) {
    process.stdout.write(fail(err.message || String(err), 'E_CHART'));
    process.exit(1);
  }
}

main().catch((err) => {
  process.stdout.write(fail(err.message || String(err), 'E_FATAL'));
  process.exit(1);
});