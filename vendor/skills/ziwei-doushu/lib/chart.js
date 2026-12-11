/**
 * 权威排盘模块：产出 canonical chart v2
 *
 * 本模块是全包唯一允许将出生信息转为命盘的实现（对应升级方案 D1 / D5）。
 * 其它模块收到生辰字符串必须拒绝并要求先产出 canonical chart。
 *
 * 硬性要求：
 * - 排盘全部由确定性算法完成，禁止臆造任何星曜
 * - 输出必须携带 calibration 口径声明块，使每份结果可自报家门
 * - 同时输出 legacy 兼容块，保证既有消费方在过渡期内零改动可用
 */

const { astro } = require('iztro');
const {
  computeTrueSolarTime,
  hourToTimeIndex,
  annualAnchor,
} = require('./time-calibration');
const { resolveLongitude } = require('./longitude');

const ENGINE_NAME = 'iztro';
const ENGINE_VERSION = require('../package.json').dependencies.iztro;
const CANONICAL_VERSION = '2.0';

/**
 * 从 ISO 字符串截取字面年月日时分。
 * 刻意不按时区重算钟表时间，避免跨时区场景下的隐式偏移。
 */
function parseBirth(iso) {
  const m = String(iso).trim().match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/);
  if (!m) {
    throw new Error(`invalid birth_time: 期望形如 1993-05-03T11:55:00，收到 ${iso}`);
  }
  return {
    year: Number(m[1]),
    month: Number(m[2]),
    day: Number(m[3]),
    hour: Number(m[4]),
    minute: Number(m[5]),
  };
}

/** 星曜四化空值统一为 null（消除 iztro 与既有 schema 的空串约定差异） */
function normalizeMutagen(value) {
  if (value === null || value === undefined || value === '') return null;
  return value;
}

function mapStar(star) {
  return {
    name: star.name,
    type: star.type ?? null,
    brightness: star.brightness ?? null,
    mutagen: normalizeMutagen(star.mutagen),
  };
}

/**
 * 产出 canonical chart v2。
 *
 * @param {object} payload
 * @param {string} payload.birthTime ISO 字面时间，如 1993-05-03T11:55:00
 * @param {string} payload.gender '男' | '女'
 * @param {string} [payload.birthPlace] 出生地
 * @param {number} [payload.longitude] 显式经度（东经，十进制度）
 * @param {string} [payload.timePolicy] 子时策略：early_zi | late_zi_split | true_solar_zi
 * @param {string} [payload.school] 流派标记，默认 sanhe
 * @returns {{canonical_chart_version:string, meta:object, birth_info:object,
 *            soul_palace:object, body_palace:object, five_elements_class:string,
 *            palaces:Array, annual:object, legacy:object}}
 */
function buildChart(payload = {}) {
  // 字段名双向兼容：CLI 传 snake_case，历史消费方传 camelCase
  const birthTime = payload.birth_time ?? payload.birthTime;
  const birthPlace = payload.birth_place ?? payload.birthPlace;
  const timePolicy = payload.time_policy ?? payload.timePolicy ?? 'early_zi';
  const school = payload.school ?? 'sanhe';
  const fixLeap = payload.fix_leap ?? payload.fixLeap ?? true;
  const { gender, longitude } = payload;

  if (!birthTime) throw new Error('missing required field: birth_time');
  if (!gender) throw new Error('missing required field: gender');
  if (!['男', '女'].includes(gender)) {
    throw new Error(`invalid gender: 期望「男」或「女」，收到 ${gender}`);
  }

  const birth = parseBirth(birthTime);
  const dateStr = `${birth.year}-${String(birth.month).padStart(2, '0')}-${String(birth.day).padStart(2, '0')}`;

  // ── 经度解析与真太阳时校正 ──────────────────────────────
  const lon = resolveLongitude({ birthPlace, longitude });
  const solar = computeTrueSolarTime({
    date: dateStr,
    hour: birth.hour,
    minute: birth.minute,
    longitude: lon.fallbackApplied && !lon.matched ? null : lon.value,
  });

  // true_solar_zi 策略需以校正后时间定子；其余策略以校正后小时映射时辰
  const effectiveHour = solar.applied
    ? Number(solar.correctedTime.slice(0, 2))
    : birth.hour;

  const tz = hourToTimeIndex(effectiveHour, timePolicy);

  // ── 调用权威引擎排盘 ──────────────────────────────────
  const solarDateStr = `${birth.year}-${birth.month}-${birth.day}`;
  const astrolabe = astro.bySolar(solarDateStr, tz.timeIndex, gender, fixLeap, 'zh-CN');

  // 预计算流年命宫下标（一次算全，供十二宫复用，避免 12×121 次重复调用）
  const yearlyIndexByYear = buildYearlyIndexMap(astrolabe, birth.year);

  const palaces = astrolabe.palaces.map((palace) => ({
    index: palace.index,
    name: palace.name,
    heavenly_stem: palace.heavenlyStem,
    earthly_branch: palace.earthlyBranch,
    is_body_palace: Boolean(palace.isBodyPalace),
    is_original_palace: Boolean(palace.isOriginalPalace),
    major_stars: (palace.majorStars || []).map(mapStar),
    minor_stars: (palace.minorStars || []).map(mapStar),
    adjective_stars: (palace.adjectiveStars || []).map(mapStar),
    changsheng12: palace.changsheng12 ?? null,
    boshi12: palace.boshi12 ?? null,
    jiangqian12: palace.jiangqian12 ?? null,
    suiqian12: palace.suiqian12 ?? null,
    decadal: {
      range: palace.decadal?.range ?? null,
      heavenly_stem: palace.decadal?.heavenlyStem ?? null,
      earthly_branch: palace.decadal?.earthlyBranch ?? null,
    },
    ages: Array.isArray(palace.ages) ? palace.ages : [],
    yearly: computeYearlyAges(astrolabe, birth.year, palace.index, yearlyIndexByYear),
  }));

  const soulPalace = palaces.find((p) => p.name === '命宫');
  const bodyPalace = palaces.find((p) => p.is_body_palace);

  // ── 落盘前自检：异常直接抛错，不让错误盘进入下游 ────────
  const selfCheck = runSelfCheck(palaces);
  if (!selfCheck.ok) {
    const detail = selfCheck.failures.join('; ');
    throw new Error(`canonical chart 自检未通过：${detail}`);
  }

  const warnings = [];
  if (lon.fallbackApplied) warnings.push(lon.note);
  if (birth.hour === 23 || birth.hour === 0) {
    warnings.push(
      `出生时间处于子时边界（${birth.hour}:${String(birth.minute).padStart(2, '0')}），` +
        `本盘按「${tz.policy}」口径排定，切换口径命宫与身宫可能不同`,
    );
  }

  const chart = {
    canonical_chart_version: CANONICAL_VERSION,
    meta: {
      engine: ENGINE_NAME,
      engine_version: ENGINE_VERSION,
      generated_fields: 'deterministic',
    },
    birth_info: {
      solar_date: dateStr,
      time: `${String(birth.hour).padStart(2, '0')}:${String(birth.minute).padStart(2, '0')}`,
      gender,
      birth_place: birthPlace ?? null,
      lunar_date: astrolabe.lunarDate ?? null,
      chinese_date: astrolabe.chineseDate ?? null,
      zodiac: astrolabe.zodiac ?? null,
      time_range: astrolabe.time ?? null,
      longitude: {
        value: lon.value,
        source: lon.source,
        matched: lon.matched,
        fallback_applied: lon.fallbackApplied,
        note: lon.note,
      },
      true_solar_time: {
        applied: solar.applied,
        model: solar.model,
        dst_applied: solar.dstApplied ?? false,
        dst_delta_minutes: solar.dstDeltaMinutes ?? 0,
        longitude_delta_minutes: solar.longitudeDeltaMinutes ?? 0,
        total_delta_minutes: solar.totalDeltaMinutes ?? 0,
        original_time: solar.originalTime,
        corrected_time: solar.correctedTime,
        crosses_hour_boundary: solar.crossesHourBoundary,
      },
    },
    soul_palace: {
      index: soulPalace?.index ?? null,
      name: '命宫',
      earthly_branch: soulPalace?.earthly_branch ?? null,
      major_stars: (soulPalace?.major_stars || []).map((s) => s.name),
    },
    body_palace: {
      index: bodyPalace?.index ?? null,
      earthly_branch: bodyPalace?.earthly_branch ?? null,
      body: (bodyPalace?.major_stars || []).map((s) => s.name)[0] ?? null,
    },
    five_elements_class: astrolabe.fiveElementsClass ?? null,
    palaces,
    annual: {
      boundary_rule: 'lunar_new_year',
      boundary_granularity: 'day',
      anchor_rule: '取该阳历年后续元旦锚点，仅作运限参考起点',
      year_anchor: annualAnchor(new Date().getFullYear()),
    },
    calibration: {
      school,
      engine: { name: ENGINE_NAME, version: ENGINE_VERSION },
      time_policy: {
        rule: tz.policy,
        time_index: tz.timeIndex,
        note: tz.note,
        hour_source: solar.applied ? 'true_solar' : 'clock',
        // 是否由调用方显式指定口径。未显式指定时，下游判定该口径属
        // 默认选择而非既定前提，可在置信度评估中标记为争议来源。
        time_policy_explicit: Boolean(payload.time_policy ?? payload.timePolicy),
      },
      longitude: {
        value: lon.value,
        source: lon.source,
        matched: lon.matched,
        fallback_applied: lon.fallbackApplied,
      },
      input_calendar: 'solar',
      lunar_leap_month_policy: fixLeap ? 'split_half' : 'none',
    },
    self_check: selfCheck,
    legacy: {
      note: '过渡兼容块，v3.0.0 移除；供尚未升级的消费方读取旧字段名',
      five_elements_class: astrolabe.fiveElementsClass ?? null,
      yield_v1_compatible: true,
    },
  };

  chart.warnings = warnings;
  return chart;
}

/**
 * 落盘前一致性自检。
 * 校验宫位数量、主星总数等结构性不变量，异常即阻断。
 */
function runSelfCheck(palaces) {
  const failures = [];
  if (palaces.length !== 12) failures.push(`宫位数量为 ${palaces.length}，应为 12`);

  const soul = palaces.find((p) => p.name === '命宫');
  if (!soul) failures.push('缺少命宫');
  else if (soul.major_stars.length === 0) failures.push('命宫无主星且未标记空宫借星');

  const branches = new Set(palaces.map((p) => p.earthly_branch));
  if (branches.size !== 12) failures.push(`地支去重后为 ${branches.size} 个，应为 12`);

  const majorCount = palaces.reduce((sum, p) => sum + p.major_stars.length, 0);
  if (majorCount !== 14) failures.push(`十四主星计数为 ${majorCount}，应为 14`);

  return {
    ok: failures.length === 0,
    palace_count: palaces.length,
    major_star_count: majorCount,
    soul_has_major_star: soul ? soul.major_stars.length > 0 : false,
    failures,
  };
}

/**
 * 计算各宫作为流年命宫的年份列表。
 *
 * 使用 iztro 2.6.x 的 horoscope()，并显式传入早子时索引 0。
 * 2.6.1 修复了「显式传 0 被误判为未传入」的缺陷，故此处必须显式传参。
 *
 * 性能：一次 horoscope 调用可同时得到各宫信息，故先算一次流年命宫下标，
 * 再反查归属年份，避免 121 宫 × 121 年的双重循环。
 */
function computeYearlyAges(astrolabe, birthYear, palaceIndex, yearlyIndexByYear) {
  if (!yearlyIndexByYear) return [];
  const years = [];
  for (const [year, idx] of yearlyIndexByYear) {
    if (idx === palaceIndex) years.push(year);
  }
  return years;
}

/**
 * 预计算各年份的流年命宫下标，供各宫复用。
 */
function buildYearlyIndexMap(astrolabe, birthYear) {
  const map = new Map();
  for (let y = birthYear; y <= birthYear + 120; y += 1) {
    if (y < 1900 || y > 2100) continue;
    try {
      const h = astrolabe.horoscope(`${annualAnchor(y)}`, 0);
      const idx = h?.yearly?.index;
      if (typeof idx === 'number') map.set(y, idx);
    } catch {
      // 运限推算失败不阻断本命盘，该年无流年命宫标记
    }
  }
  return map;
}

module.exports = {
  buildChart,
  parseBirth,
  runSelfCheck,
  CANONICAL_VERSION,
  ENGINE_NAME,
  ENGINE_VERSION,
};