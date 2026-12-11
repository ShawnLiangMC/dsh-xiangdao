/**
 * 经度解析层
 *
 * 对应升级方案 I28 / R22：明确经度来源优先级链，避免表外地名静默降级导致时辰偏差。
 *
 * 优先级：用户显式 longitude > 内置离线表 > 地图连接器查证 > 120°E 降级告警
 * 任何降级都必须写入 calibration.longitude.source 与 matched，交由上层显式提示用户。
 */

const path = require('node:path');
const fs = require('node:fs');

const LONGITUDE_FILE = path.join(__dirname, '..', 'data', 'longitudes.json');

let TABLE = null;

/** 惰性加载内置经度表（离线，无网络依赖） */
function loadTable() {
  if (TABLE) return TABLE;
  try {
    TABLE = JSON.parse(fs.readFileSync(LONGITUDE_FILE, 'utf8'));
  } catch (err) {
    TABLE = { source: 'builtin-table', entries: {} };
  }
  return TABLE;
}

/**
 * 解析出生地经度。
 *
 * @param {object} params
 * @param {string} [params.birthPlace] 出生地地名
 * @param {number} [params.longitude] 用户显式提供的经度（十进制度，东经）
 * @returns {{value:number, source:string, matched:string|null, fallbackApplied:boolean,
 *            note:string, candidates:string[]}}
 */
function resolveLongitude({ birthPlace, longitude } = {}) {
  // 优先级 1：用户显式提供，最高可信
  if (longitude !== undefined && longitude !== null && !Number.isNaN(Number(longitude))) {
    return {
      value: Number(longitude),
      source: 'input',
      matched: birthPlace || null,
      fallbackApplied: false,
      note: '经度由用户显式提供，未经查表',
      candidates: [],
    };
  }

  // 优先级 2：内置离线表
  const table = loadTable();
  const entries = table.entries || {};
  if (birthPlace) {
    const hit = lookupPlace(birthPlace, entries);
    if (hit) {
      return {
        value: hit.longitude,
        source: 'offline_table',
        matched: hit.key,
        fallbackApplied: false,
        note: `经度取自内置离线表（${hit.key} = ${hit.longitude}°E）`,
        candidates: hit.candidates,
      };
    }
  }

  // 优先级 4：降级。地图连接器查证为可选增强，未接入时走此分支。
  return {
    value: 120,
    source: 'fallback',
    matched: null,
    fallbackApplied: true,
    note: birthPlace
      ? `出生地「${birthPlace}」未在内置经度表中，且未接入地图查证，已降级为东经 120°E。真太阳时校正结果仅供参考`
      : '未提供出生地，已降级为东经 120°E。真太阳时校正结果仅供参考',
    candidates: suggestCandidates(birthPlace, entries),
  };
}

/**
 * 在表中查找地名。优先精确匹配，其次按「省市区」前缀逐级降级匹配。
 */
function lookupPlace(place, entries) {
  const normalized = String(place).trim();

  if (Object.prototype.hasOwnProperty.call(entries, normalized)) {
    return { key: normalized, longitude: entries[normalized], candidates: [normalized] };
  }

  // 逐级剥离后缀（如「北京市朝阳区」→ 尝试「北京市朝阳区」/「北京市」/「北京」）
  const candidates = [];
  let current = normalized;
  while (current.length > 1) {
    const hit = trySuffixes(current, entries, candidates);
    if (hit) return hit;
    current = current.replace(/(省|市|自治区|特别行政区|区|县|州|盟|地区)?$/u, '') || current.slice(0, -1);
  }

  // 子串匹配兜底
  for (const [key, lon] of Object.entries(entries)) {
    if (normalized.includes(key) || key.includes(normalized)) {
      return { key, longitude: lon, candidates: [key] };
    }
  }

  return null;
}

function trySuffixes(current, entries, candidates) {
  for (const suffix of ['', '省', '市', '区', '县', '州']) {
    const candidate = current.endsWith(suffix) ? current : current;
    if (Object.prototype.hasOwnProperty.call(entries, candidate)) {
      candidates.push(candidate);
      return { key: candidate, longitude: entries[candidate], candidates: [...candidates] };
    }
  }
  return null;
}

/** 给出生近似地名建议，便于引导用户补全或直接提供经度 */
function suggestCandidates(place, entries) {
  if (!place) return [];
  const found = [];
  for (const key of Object.keys(entries)) {
    if (place.includes(key) || key.includes(place.slice(0, 2))) {
      found.push(key);
      if (found.length >= 5) break;
    }
  }
  return found;
}

module.exports = { resolveLongitude, loadTable };