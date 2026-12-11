/**
 * 口径层单元测试：覆盖时间校正与子时策略的三档边界
 *
 * 重点保护两件事：
 * 1. 真太阳时校正方向恒为「经度 - 120°E」，西部用户时间只能提前、不能推后
 * 2. 三档子时策略产出可预期的 time_index，不因实现隐式漂移
 */

const assert = require('node:assert');
const test = require('node:test');
const {
  computeTrueSolarTime,
  hourToTimeIndex,
  isChinaDST,
} = require('../src/time-calibration');
const { resolveLongitude } = require('../src/longitude');

test('真太阳时：西部经度必须把时间提前，而非推后', () => {
  // 乌鲁木齐 87.6°E，位于 120°E 以西 32.4°，应回拨 129.6 分钟
  const r = computeTrueSolarTime({ date: '1993-05-15', hour: 14, minute: 0, longitude: 87.6 });
  assert.ok(r.applied);
  assert.strictEqual(r.longitudeDeltaMinutes, -130);
  assert.ok(r.totalDeltaMinutes < 0, '西部经度的总校正量必须为负（时间提前）');
  assert.strictEqual(r.correctedTime, '11:50');
});

test('真太阳时：东部经度把时间推后', () => {
  // 上海 121.5°E，偏离 +1.5°，应推后 6 分钟
  const r = computeTrueSolarTime({ date: '1993-05-15', hour: 11, minute: 55, longitude: 121.5 });
  assert.strictEqual(r.longitudeDeltaMinutes, 6);
  assert.strictEqual(r.correctedTime, '12:01');
  assert.strictEqual(r.crossesHourBoundary, true, '11:55→12:01 应标记跨时辰');
});

test('真太阳时：临界跨时辰须被标记，供解读层警示', () => {
  const r = computeTrueSolarTime({ date: '1993-05-15', hour: 11, minute: 58, longitude: 121.5 });
  assert.strictEqual(r.correctedTime, '12:04');
  assert.strictEqual(r.crossesHourBoundary, true);
});

test('真太阳时：夏令时期间额外回拨 1 小时', () => {
  assert.strictEqual(isChinaDST('1988-05-10'), true, '1988 年夏令时区间内');
  assert.strictEqual(isChinaDST('1988-10-10'), false, '1988 年区间外');
  const r = computeTrueSolarTime({ date: '1988-05-10', hour: 14, minute: 0, longitude: 120 });
  assert.strictEqual(r.dstApplied, true);
  assert.strictEqual(r.dstDeltaMinutes, -60);
  assert.strictEqual(r.correctedTime, '13:00');
});

test('真太阳时：无经度时不校正，且如实标记未应用', () => {
  const r = computeTrueSolarTime({ date: '1993-05-15', hour: 14, minute: 0, longitude: null });
  assert.strictEqual(r.applied, false);
  assert.strictEqual(r.totalDeltaMinutes, 0);
  assert.strictEqual(r.correctedTime, '14:00');
});

test('子时策略：早子时为默认，23 点与 0 点均归 index 0 且日期不进位', () => {
  assert.strictEqual(hourToTimeIndex(23, 'early_zi').timeIndex, 0);
  assert.strictEqual(hourToTimeIndex(0, 'early_zi').timeIndex, 0);
  assert.strictEqual(hourToTimeIndex(23, 'early_zi').policy, 'early_zi');
});

test('子时策略：晚子分离时 23 点归 index 12，日柱不变', () => {
  const r = hourToTimeIndex(23, 'late_zi_split');
  assert.strictEqual(r.timeIndex, 12);
  assert.strictEqual(r.policy, 'late_zi_split');
  assert.ok(r.note.includes('日柱不变'), '必须明示不推进日期');
});

test('子时策略：standard 时段映射正确', () => {
  assert.strictEqual(hourToTimeIndex(11, 'early_zi').timeIndex, 6); // 午时
  assert.strictEqual(hourToTimeIndex(3, 'early_zi').timeIndex, 2); // 卯时
  assert.strictEqual(hourToTimeIndex(15, 'early_zi').timeIndex, 8); // 申时
});

test('经度解析：用户显式值优先于离线表', () => {
  const r = resolveLongitude({ birthPlace: '宁波市', longitude: 121.55 });
  assert.strictEqual(r.source, 'input');
  assert.strictEqual(r.value, 121.55);
  assert.strictEqual(r.fallbackApplied, false);
});

test('经度解析：命中离线表时标记来源与匹配项', () => {
  const r = resolveLongitude({ birthPlace: '宁波市' });
  assert.strictEqual(r.source, 'offline_table');
  assert.strictEqual(r.value, 121.5);
});

test('经度解析：表外地名降级为 120°E 并显式告警，不得静默', () => {
  const r = resolveLongitude({ birthPlace: '火星基地一号' });
  assert.strictEqual(r.fallbackApplied, true);
  assert.strictEqual(r.value, 120);
  assert.ok(r.note.includes('仅供参考'), '降级必须携带告警说明');
});

test('经度解析：繁体与别名可命中', () => {
  assert.strictEqual(resolveLongitude({ birthPlace: '澳門' }).value, 113.54);
  assert.strictEqual(resolveLongitude({ birthPlace: '乌鲁木齐' }).value, 87.6);
});