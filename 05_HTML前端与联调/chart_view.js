"use strict";

window.hiringChartView = (() => {
  const $ = (id) => document.getElementById(id);
  const integer = new Intl.NumberFormat("zh-CN");
  const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 });
  const number = (value) => integer.format(value);
  const dollars = (value) => "$" + decimal.format(value) + "k";
  const modeColors = ["#2868ff", "#8570ed", "#43b8b0", "#78b4f4", "#d9e2ee"];
  const compact = ["AI / ML", "数据工程", "平台安全", "前端全栈", "后端软件", "其他技术"];
  function quantile(sorted, p) {
    const rank = (sorted.length - 1) * p;
    const low = Math.floor(rank);
    return sorted[low] + (sorted[Math.min(low + 1, sorted.length - 1)] - sorted[low]) * (rank - low);
  }

  function configure(option, grid = {}) {
    option.textStyle = { fontFamily: getComputedStyle(document.body).fontFamily, fontSize: 11 };
    option.animation = !matchMedia("(prefers-reduced-motion: reduce)").matches;
    option.animationDuration = 390;
    option.animationDurationUpdate = 285;
    option.aria = { enabled: true, decal: { show: false } };
    option.color = ["#2868ff", "#6958e7"];
    option.grid = { left: 19, right: 23, top: 31, bottom: 20, containLabel: true, ...grid };
    if (option.toolbox) {
      Object.assign(option.toolbox, { top: 5, itemSize: 13, iconStyle: { borderColor: "#77859c" } });
      option.toolbox.feature.saveAsImage.backgroundColor = "#ffffff";
    }
    for (const axis of [...(option.xAxis || []), ...(option.yAxis || [])]) {
      axis.axisLabel = { color: "#516178", fontSize: 11, margin: 9, hideOverlap: true };
      axis.axisLine = { show: axis.type !== "value", lineStyle: { color: "#e2e8f2" } };
      axis.axisTick = { show: false };
      axis.splitLine = { show: axis.type === "value", lineStyle: { color: "#edf1f6" } };
    }
    return option;
  }

  function empty(option, hasData, message = "当前筛选下没有样本") {
    if (!hasData) {
      option.graphic = [{ type: "text", left: "center", top: "middle",
        style: { text: message, fill: "#526179", fontSize: 12, backgroundColor: "#ffffff", padding: [8, 12] } }];
    }
  }

  /** 月度双折线。技术帖总量包含 AI / ML 子集，两条线按同一月份轴对齐。 */
  function buildTrendOption(template, { months }, { total, byMonth, aiByMonth }) {
    const trend = configure(template);
    trend.xAxis[0].data = months.slice();
    trend.yAxis[0].type = "value";
    trend.yAxis[0].minInterval = 1;
    trend.series[0].data = byMonth;
    trend.series[1].data = aiByMonth;
    trend.series[0].areaStyle.color = { type: "linear", x: 0, y: 0, x2: 0, y2: 1,
      colorStops: [{ offset: 0, color: "#4681ff" }, { offset: 1, color: "#ffffff" }] };
    empty(trend, total);
    return trend;
  }

  /** 办公方式环形图。保留未明确类别，扇区携带原索引供点击筛选。 */
  function buildModeOption(template, { modes }, { byMode }) {
    const donut = configure(template);
    donut.color = modeColors;
    donut.series[0].data = modes.map((name, index) => ({ name, value: byMode[index], mode: index }));
    donut.series[0].stillShowZeroSum = false;
    donut.series[0].itemStyle = { borderRadius: 5, borderColor: "#fff", borderWidth: 3 };
    return donut;
  }

  /** 类别与月份热力图。将类别行、月份列转换成 [月索引, 类别索引, 帖数]，颜色上限跟随筛选。 */
  function buildHeatmapOption(template, { months, categories }, { total, matrix }) {
    const heat = configure(template, { bottom: 48 });
    heat.xAxis[0].data = months.slice();
    heat.yAxis[0].data = compact;
    heat.series[0].label.show = months.length <= 12;
    heat.series[0].data = matrix.flatMap((values, y) => values.map((count, x) => [x, y, count]));
    heat.series[0].itemStyle = { borderColor: "#ffffff", borderWidth: 2, borderRadius: 5 };
    heat.visualMap.max = Math.max(1, ...matrix.flat());
    heat.visualMap.precision = 0;
    heat.visualMap.itemWidth = 11;
    heat.visualMap.itemHeight = 122;
    heat.tooltip.formatter = ({ value }) => `${months[value[0]]} · ${categories[value[1]]}<br>招聘帖 ${number(value[2])} 条`;
    empty(heat, total);
    return heat;
  }

  /** 技能排行条形图。按提及帖数降序取前十，同数时按名称排序。 */
  function buildSkillsOption(template, _payload, { skills }) {
    const ranks = Object.entries(skills).sort(([a, nA], [b, nB]) => nB - nA || a.localeCompare(b)).slice(0, 10);
    const bars = configure(template, { top: 31, bottom: 16 });
    bars.xAxis[0].type = "value";
    bars.yAxis[0].type = "category";
    bars.yAxis[0].inverse = true;
    bars.yAxis[0].data = ranks.map(([name]) => name);
    bars.series[0].data = ranks.map(([, count]) => count);
    bars.series[0].barMaxWidth = 13;
    bars.series[0].itemStyle = { color: "#3973f6", borderRadius: [0, 4, 4, 0] };
    empty(bars, ranks.length, "当前筛选下没有可识别技能");
    return bars;
  }

  /** 薪资箱线图。每类至少五条，以线性插值计算四分位数，须线取 1.5 倍四分位距范围内的最远样本。 */
  function buildSalaryOption(template, { categories }, { payGroups }) {
    const box = configure(template, { bottom: 24 });
    const groups = payGroups.map((values, index) => ({ values: values.slice().sort((a, b) => a - b), index }))
      .filter(({ values }) => values.length >= 5);
    box.xAxis[0].data = groups.map(({ index }) => compact[index]);
    box.xAxis[0].axisLabel.interval = 0;
    box.xAxis[0].axisLabel.rotate = groups.length > 4 && $("salary-chart").clientWidth < 420 ? 25 : 0;
    box.yAxis[0].type = "value";
    box.yAxis[0].axisLabel.formatter = dollars;
    box.series[0].data = groups.map(({ values }) => {
      const [q1, median, q3] = [.25, .5, .75].map((p) => quantile(values, p));
      const iqr = q3 - q1;
      const inside = values.filter((x) => x >= q1 - 1.5 * iqr && x <= q3 + 1.5 * iqr);
      return [inside[0], q1, median, q3, inside.at(-1)];
    });
    box.tooltip.formatter = ({ dataIndex, data }) => {
      const group = groups[dataIndex];
      const names = ["下须", "P25", "中位数", "P75", "上须"];
      return `${categories[group.index]} · n = ${group.values.length}<br>` +
        data.slice(-5).map((x, index) => names[index] + " " + dollars(x)).join("<br>");
    };
    empty(box, groups.length, "各类别的薪资样本均少于 5 条");
    return box;
  }

  /** 年薪直方图。单位为千美元，按 50 分箱，首尾两组分别收纳低于 100 和不低于 350 的值。 */
  function buildHistogramOption(template, _payload, { payList }) {
    const bins = [0, 0, 0, 0, 0, 0, 0];
    payList.forEach((value) => bins[Math.max(0, Math.min(6, Math.floor((value - 50) / 50)))]++);
    const histogram = configure(template, { bottom: 15 });
    histogram.xAxis[0].data = ["<100", "100–149", "150–199", "200–249", "250–299", "300–349", "350+"];
    histogram.xAxis[0].axisLabel.rotate = 25;
    histogram.xAxis[0].axisLabel.interval = 0;
    histogram.yAxis[0].type = "value";
    histogram.yAxis[0].minInterval = 1;
    histogram.series[0].data = bins;
    histogram.series[0].barMaxWidth = 26;
    histogram.series[0].itemStyle = { color: "#5d70ec", borderRadius: [5, 5, 0, 0] };
    histogram.tooltip.valueFormatter = (value) => number(value) + " 帖";
    empty(histogram, payList.length, "当前筛选下没有可用薪资");
    return histogram;
  }

  /** 经验与薪资散点图。只接收同时披露经验和薪资的点，横轴为最低年数，纵轴为年薪中点（千美元）。 */
  function buildScatterOption(template, _payload, { pairs }) {
    const scatter = configure(template, { bottom: 49, right: 36 });
    scatter.xAxis[0].type = "value";
    scatter.xAxis[0].name = "年";
    scatter.xAxis[0].minInterval = 1;
    scatter.yAxis[0].type = "value";
    scatter.yAxis[0].axisLabel.formatter = dollars;
    scatter.series[0].data = pairs;
    scatter.dataZoom[1].height = 17;
    scatter.dataZoom[1].bottom = 13;
    scatter.tooltip.formatter = ({ name, value }) => `${name}<br>经验门槛 ${value[0]} 年<br>区间中点 ${dollars(value[1])}`;
    empty(scatter, pairs.length, "当前筛选下没有同时披露的样本");
    return scatter;
  }

  /** 月度回放柱状图。每月取热力矩阵的一列，所有帧统一纵轴上限，方便跨月比较。 */
  function buildTimelineOption(template, { months, categories, palette }, { selections, total, matrix }) {
    const timeline = template;
    const monthIndices = selections[0] === "" ? months.map((_, index) => index) : [Number(selections[0])];
    timeline.baseOption.timeline.data = monthIndices.map(index => months[index]);
    timeline.baseOption.timeline.label = { color: "#526179", fontSize: 10,
      interval: (index) => index % 4 === 0 || index === monthIndices.length - 1 };
    timeline.baseOption.timeline.bottom = 10;
    timeline.baseOption.timeline.left = 33;
    timeline.baseOption.timeline.right = 27;
    timeline.options = monthIndices.map((index) => {
      const frame = configure(timeline.options[index], { bottom: 56 });
      frame.xAxis[0].data = compact;
      frame.xAxis[0].axisLabel.interval = 0;
      frame.xAxis[0].axisLabel.rotate = 22;
      frame.yAxis[0].type = "value";
      frame.yAxis[0].minInterval = 1;
      frame.yAxis[0].max = Math.max(1, ...matrix.flat());
      frame.series[0].data = categories.map((_, category) => ({
        value: matrix[category][index], itemStyle: { color: palette[category], borderRadius: [5, 5, 0, 0] }
      }));
      frame.series[0].barMaxWidth = 31;
      empty(frame, total);
      return frame;
    });
    return timeline;
  }

  // 键名同时对应 Python 模板和页面的「键名-chart」容器。
  const builders = {
    trend: buildTrendOption,
    mode: buildModeOption,
    heat: buildHeatmapOption,
    skills: buildSkillsOption,
    salary: buildSalaryOption,
    histogram: buildHistogramOption,
    scatter: buildScatterOption,
    timeline: buildTimelineOption,
  };

  /** 初始化一次图表与事件，返回供 Flutter 和离线版共用的筛选刷新函数。 */
  function mount(payload, filters) {
    const states = Object.keys(builders);
    const charts = Object.fromEntries(states.map((name) =>
      [name, echarts.init($(name + "-chart"), null, { renderer: "canvas" })]));
    const chartResize = new ResizeObserver((entries) => {
      entries.forEach(({ target }) => charts[target.id.replace("-chart", "")].resize());
    });
    states.forEach((name) => chartResize.observe($(name + "-chart")));

    charts.mode.on("click", ({ data }) => filters.mode(data.mode));
    charts.heat.on("click", ({ value }) => filters.heat(value[0], value[1]));
    charts.trend.on("click", ({ dataIndex }) => filters.month(dataIndex));
    window.hiringExperience.mount(payload, filters);
    return function renderCharts(stats) {
      for (const name of states) {
        // 每张图只修改自己的模板副本，重置筛选时不会沿用上一轮的坐标轴或空态提示。
        const template = structuredClone(payload.options[name]);
        const option = builders[name](template, payload, stats);
        charts[name].setOption(option, { notMerge: true });
      }
    };
  }

  return { mount };
})();
