/**
 * golden fixture 生成与回归校验
 *
 * 用途：为 canonical chart v2 建立稳定的比对基准。
 * 引擎版本或口径逻辑变更时，须显式重新生成并复核差异，不得静默更新。
 *
 * 运行：
 *   node scripts/manage-fixtures.js save    # 生成/更新基准
 *   node scripts/manage-fixtures.js verify  # 回归比对（CI 门禁使用）
 */

const fs = require('node:fs');
const path = require('node:path');
const { buildChart } = require('./chart');

const FIXTURE_DIR = path.join(__dirname, '..', 'tests-golden.json');
const FIXTURE_FILE = FIXTURE_DIR;

/** 边界样本集：覆盖子时、夏令时、真太阳时跨时辰、港澳台经度 */
const CASES = [
  {
    id: 'ningbo-1993-05-03-male',
    note: '真太阳时跨时辰样本（11:55→12:01），宁波 121.5°E',
    payload: { birth_time: '1993-05-03T11:55:00', gender: '男', birth_place: '宁波市' },
  },
  {
    id: 'urumqi-1990-05-15-male',
    note: '西部经度样本（87.6°E，回拨约 130 分钟），验证校正方向',
    payload: { birth_time: '1990-05-15T14:30:00', gender: '男', birth_place: '乌鲁木齐' },
  },
  {
    id: 'beijing-1988-08-08-female',
    note: '夏令时区间内样本（1988），验证夏令时回拨',
    payload: { birth_time: '1988-08-08T20:00:00', gender: '女', birth_place: '北京市' },
  },
  {
    id: 'zi-hour-2300-male',
    note: '子时边界样本（23:30），早子时口径',
    payload: { birth_time: '1985-11-11T23:30:00', gender: '男', birth_place: '上海市' },
  },
  {
    id: 'macau-1995-07-07-female',
    note: '港澳台经度样本，澳門 113.54°E',
    payload: { birth_time: '1995-07-07T09:15:00', gender: '女', birth_place: '澳門' },
  },
  {
    id: 'no-longitude-fallback',
    note: '无出生地降级样本，验证 fallback 告警链路',
    payload: { birth_time: '2000-08-16T06:00:00', gender: '女' },
  },
];

/** 提取稳定字段用于比对（排除流年列表这类随实现演进可能变化的派生数据） */
function extractStable(chart) {
  return {
    canonical_chart_version: chart.canonical_chart_version,
    soul_palace: chart.soul_palace,
    body_palace: chart.body_palace,
    five_elements_class: chart.five_elements_class,
    time_index: chart.calibration.time_policy.time_index,
    time_policy: chart.calibration.time_policy.rule,
    true_solar_time: {
      corrected_time: chart.birth_info.true_solar_time.corrected_time,
      total_delta_minutes: chart.birth_info.true_solar_time.total_delta_minutes,
      crosses_hour_boundary: chart.birth_info.true_solar_time.crosses_hour_boundary,
    },
    longitude: {
      value: chart.birth_info.longitude.value,
      source: chart.birth_info.longitude.source,
      fallback_applied: chart.birth_info.longitude.fallback_applied,
    },
    self_check: chart.self_check,
    palaces: chart.palaces.map((p) => ({
      index: p.index,
      name: p.name,
      earthly_branch: p.earthly_branch,
      heavenly_stem: p.heavenly_stem,
      major_stars: p.major_stars.map((s) => `${s.name}:${s.brightness ?? ''}:${s.mutagen ?? ''}`),
      minor_stars: p.minor_stars.map((s) => s.name),
      adjective_stars: p.adjective_stars.map((s) => s.name),
      decadal_range: p.decadal.range,
    })),
  };
}

function save() {
  const out = {
    schema: 'zwds-golden-v1',
    engine: require('./chart').ENGINE_VERSION,
    note: 'canonical chart v2 回归基准。引擎升级或口径变更时须显式复核差异后重新生成。',
    cases: CASES.map((c) => ({
      id: c.id,
      note: c.note,
      input: c.payload,
      expected: extractStable(buildChart(c.payload)),
    })),
  };
  fs.writeFileSync(FIXTURE_FILE, JSON.stringify(out, null, 2), 'utf8');
  console.log(`已生成基准: ${FIXTURE_FILE}（${out.cases.length} 例）`);
  return out;
}

function verify() {
  if (!fs.existsSync(FIXTURE_FILE)) {
    console.error('基准文件不存在，请先运行 save');
    process.exit(1);
  }
  const golden = JSON.parse(fs.readFileSync(FIXTURE_FILE, 'utf8'));
  const failures = [];

  for (const c of golden.cases) {
    try {
      const actual = extractStable(buildChart(c.input));
      const a = JSON.stringify(actual);
      const b = JSON.stringify(c.expected);
      if (a !== b) {
        failures.push({ id: c.id, kind: 'mismatch' });
        // 逐字段定位差异
        for (const key of Object.keys(c.expected)) {
          if (JSON.stringify(actual[key]) !== JSON.stringify(c.expected[key])) {
            failures[failures.length - 1][key] = {
              expected: c.expected[key],
              actual: actual[key],
            };
          }
        }
      }
    } catch (err) {
      failures.push({ id: c.id, kind: 'error', message: err.message });
    }
  }

  if (failures.length > 0) {
    console.error(`回归比对失败：${failures.length}/${golden.cases.length} 例不一致`);
    console.error(JSON.stringify(failures, null, 2).slice(0, 2000));
    process.exit(1);
  }
  console.log(`回归比对通过：${golden.cases.length}/${golden.cases.length} 例一致`);
}

const cmd = process.argv[2];
if (cmd === 'save') save();
else if (cmd === 'verify') verify();
else {
  console.log('用法: node scripts/manage-fixtures.js [save|verify]');
  process.exit(1);
}