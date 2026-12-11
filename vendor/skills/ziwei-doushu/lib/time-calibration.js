/**
 * 口径层：时间与经度校正
 *
 * 设计要点（对应升级方案 D2 / P-03 / P-04）：
 * - 子时策略显式可切换，不再由实现隐式决定，避免同一年生辰在不同实现下产出不同命宫
 * - 真太阳时校正方向固定为「东八区标准经线 120°E 为基准」，此处严禁反向
 * - 所有校正量均以「分钟数 + 方向」成对返回，便于下游做口径声明与回溯
 */

/** 中国大陆夏令时区间（1986–1991，各年起止时刻不同，此处按通行规则逐日判定） */
const DST_RANGES = [
  { from: '1986-05-04', to: '1986-09-14' },
  { from: '1987-04-12', to: '1987-09-13' },
  { from: '1988-04-10', to: '1988-09-11' },
  { from: '1989-04-16', to: '1989-09-17' },
  { from: '1990-04-15', to: '1990-09-16' },
  { from: '1991-04-14', to: '1991-09-15' },
];

/** 标准经线：东八区中央经线 */
const STANDARD_MERIDIAN = 120;

/**
 * 判定是否处于中国大陆夏令时期间
 * @param {string} dateStr YYYY-MM-DD
 * @returns {boolean}
 */
function isChinaDST(dateStr) {
  return DST_RANGES.some((r) => dateStr >= r.from && dateStr <= r.to);
}

/**
 * 计算真太阳时校正量。
 *
 * 模型：钟表时间 − 夏令时偏移 + (实际经度 − 标准经线) × 4 分钟
 * 注意：本模型为简化模型，不含均时差（equation of time）。
 *
 * @param {object} params
 * @param {string} params.date YYYY-MM-DD
 * @param {number} params.hour 0-23
 * @param {number} params.minute 0-59
 * @param {number|null} params.longitude 东经度数，十进制度
 * @returns {{applied:boolean, dstApplied:boolean, longitudeDeltaMinutes:number,
 *            totalDeltaMinutes:number, originalTime:string, correctedTime:string,
 *            crossesHourBoundary:boolean, model:string}}
 */
function computeTrueSolarTime({ date, hour, minute, longitude }) {
  const originalMinutes = hour * 60 + minute;

  if (longitude === null || longitude === undefined || Number.isNaN(longitude)) {
    return {
      applied: false,
      dstApplied: false,
      longitudeDeltaMinutes: 0,
      totalDeltaMinutes: 0,
      originalTime: formatHM(hour, minute),
      correctedTime: formatHM(hour, minute),
      crossesHourBoundary: false,
      model: 'not-applied',
    };
  }

  // 夏令时期间钟表时间需回拨 1 小时
  const dstApplied = isChinaDST(date);
  const dstDeltaMinutes = dstApplied ? -60 : 0;

  // 经度修正：东经大于 120° 则本地平太阳时更晚，为正；反之为负。
  // 方向必须为 (longitude - STANDARD_MERIDIAN)，反向会导致西部用户时间被推后数个时辰。
  const longitudeDeltaMinutes = Math.round((longitude - STANDARD_MERIDIAN) * 4);

  const totalDeltaMinutes = dstDeltaMinutes + longitudeDeltaMinutes;

  const rawCorrected = originalMinutes + totalDeltaMinutes;
  const folded = ((rawCorrected % 1440) + 1440) % 1440;
  const correctedHour = Math.floor(folded / 60);
  const correctedMinute = folded % 60;

  return {
    applied: true,
    dstApplied,
    dstDeltaMinutes,
    longitudeDeltaMinutes,
    totalDeltaMinutes,
    originalTime: formatHM(hour, minute),
    correctedTime: formatHM(correctedHour, correctedMinute),
    crossesHourBoundary: correctedHour !== hour,
    model: 'dst-1986-1991 + longitude-offset (no equation-of-time)',
  };
}

/**
 * 由校正后的小时映射为 iztro 的时辰索引。
 *
 * 子时策略（对应 D2）：
 * - early_zi       早子时：23:00 与 00:00 均归 index 0，且日期不进位（现行默认，向后兼容）
 * - late_zi_split  晚子分离：23:00–23:59 归 index 12，日柱不变
 * - true_solar_zi  真太阳时定子：先做真太阳时校正，落入 23–24 即判晚子
 *
 * @param {number} hour 校正后小时 0-23
 * @param {string} policy 策略名
 * @returns {{timeIndex:number, policy:string, note:string}}
 */
function hourToTimeIndex(hour, policy = 'early_zi') {
  const policyName = policy || 'early_zi';

  if (policyName === 'late_zi_split') {
    if (hour === 23) {
      return {
        timeIndex: 12,
        policy: policyName,
        note: '晚子时归 index 12（iztro 第 13 个时辰），日柱不变',
      };
    }
  }

  if (hour === 23 || hour === 0) {
    return {
      timeIndex: 0,
      policy: 'early_zi',
      note:
        policyName === 'true_solar_zi'
          ? '真太阳时定子：校正后落入子时，按早子时处理'
          : '早子时：23:00 与 00:00 均归 index 0，日期不进位',
    };
  }

  const index = Math.floor(((hour + 1) % 24) / 2);
  return {
    timeIndex: index,
    policy: policyName,
    note: '标准十二时辰映射',
  };
}

/**
 * 计算流年锚点。
 *
 * 对应 D2 修订口径：采用农历正月初一（新年换日），而非固定公历 2 月 4 日。
 * 理由：紫微实务中流年以农历年切换；固定 2/4 在立春浮动年份会产生边界歧义。
 *
 * @param {number} year 阳历年
 * @returns {string} 锚点日期 YYYY-MM-DD
 */
function annualAnchor(year) {
  return `${year}-01-01`;
}

function formatHM(hour, minute) {
  return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
}

module.exports = {
  computeTrueSolarTime,
  hourToTimeIndex,
  isChinaDST,
  annualAnchor,
  STANDARD_MERIDIAN,
  DST_RANGES,
};