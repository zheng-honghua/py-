"use strict";

window.hiringChartView = (() => {
const $ = (id) => document.getElementById(id);
const integer = new Intl.NumberFormat("zh-CN");
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 });
const number = (value) => integer.format(value);
const pct = (count, total) => total ? decimal.format(count * 100 / total) + "%" : "—";
const dollars = (value) => "$" + decimal.format(value) + "k";
const modeColors = ["#2868ff", "#8570ed", "#43b8b0", "#78b4f4", "#d9e2ee"];
const compact = ["AI / ML", "数据工程", "平台安全", "前端全栈", "后端软件", "其他技术"];
function paintHero() {
  const canvas = $("orbital");
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const scale = Math.min(devicePixelRatio || 1, 2);
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const ox = width * .57;
  const oy = height * .48;
  const radius = Math.min(width * .34, height * .50);
  const bloom = ctx.createRadialGradient(ox, oy, 0, ox, oy, radius * 1.6);
  bloom.addColorStop(0, "#4673ff31");
  bloom.addColorStop(.43, "#294cf23c");
  bloom.addColorStop(1, "#0c1e6700");
  ctx.fillStyle = bloom;
  ctx.fillRect(0, 0, width, height);
  ctx.globalCompositeOperation = "screen";

  const tilt = -.43;
  for (let band = 0; band < 37; band++) {
    const r = radius * (.47 + band * .0147);
    const depth = Math.sin(band * .12) * .16;
    for (let step = 0; step < 138; step++) {
      const a = step * Math.PI * 2 / 138;
      const b = (step + 1) * Math.PI * 2 / 138;
      const point = (theta) => {
        const wave = 1 + .073 * Math.sin(3 * theta + band * .083) + .056 * Math.cos(2 * theta);
        const x = r * wave * Math.cos(theta) * 1.21;
        const y = r * wave * Math.sin(theta) * (.66 + depth) + (band - 17) * .54;
        return [ox + x * Math.cos(tilt) - y * Math.sin(tilt), oy + x * Math.sin(tilt) + y * Math.cos(tilt)];
      };
      const light = .5 + .5 * Math.sin(a * 2 - band * .10 + 1.82);
      const glow = .68 + .32 * Math.sin(band * .25);
      ctx.strokeStyle = `hsla(${225 + 31 * (.5 + .5 * Math.sin(a * 2.1 + band * .085))}, 97%, ${46 + light * 32}%, ${(.08 + light * .30) * glow})`;
      ctx.lineWidth = band % 9 === 0 ? 1.45 : .92;
      ctx.beginPath();
      ctx.moveTo(...point(a));
      ctx.lineTo(...point(b));
      ctx.stroke();
    }
  }
  ctx.globalCompositeOperation = "source-over";
  for (let i = 0; i < 36; i++) {
    const x = width * (.19 + ((i * 51 % 103) / 103) * .78);
    const y = height * (.10 + ((i * 71 % 113) / 113) * .78);
    ctx.fillStyle = i % 5 === 0 ? "#96b5ff96" : "#7aa4ff39";
    ctx.beginPath();
    ctx.arc(x, y, i % 5 === 0 ? 1.35 : .72, 0, Math.PI * 2);
    ctx.fill();
  }
}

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


function mount(payload, filters) {
  const { months, categories, modes, palette, options } = payload;
  const monthLabel = (index) => months[index];
  const states = ["trend", "mode", "heat", "skills", "salary", "histogram", "scatter", "timeline"];
  const charts = Object.fromEntries(states.map((name) =>
    [name, echarts.init($(name + "-chart"), null, { renderer: "canvas" })]));
  const chartResize = new ResizeObserver((entries) => {
    entries.forEach(({ target }) => charts[target.id.replace("-chart", "")].resize());
  });
  states.forEach((name) => chartResize.observe($(name + "-chart")));

  charts.mode.on("click", ({ data }) => filters.mode(data.mode));
  charts.heat.on("click", ({ value }) => filters.heat(value[0], value[1]));
  charts.trend.on("click", ({ dataIndex }) => filters.month(dataIndex));
  paintHero();
  new ResizeObserver(paintHero).observe($("orbital").parentElement);
  return ({ selections, total, byMonth, aiByMonth, byMode, matrix, payGroups, payList, pairs, skills }) => {
    const option = (name, grid) => configure(structuredClone(options[name]), grid);
    const display = (name, config) => charts[name].setOption(config, { notMerge: true });

    const trend = option("trend");
    trend.xAxis[0].data = months.map((_, index) => monthLabel(index));
    trend.yAxis[0].type = "value";
    trend.yAxis[0].minInterval = 1;
    trend.series[0].data = byMonth;
    trend.series[1].data = aiByMonth;
    trend.series[0].areaStyle.color = { type: "linear", x: 0, y: 0, x2: 0, y2: 1,
      colorStops: [{ offset: 0, color: "#4681ff" }, { offset: 1, color: "#ffffff" }] };
    empty(trend, total);
    display("trend", trend);

    const donut = option("mode");
    donut.color = modeColors;
    donut.series[0].data = modes.map((name, index) => ({ name, value: byMode[index], mode: index }));
    donut.series[0].stillShowZeroSum = false;
    donut.series[0].itemStyle = { borderRadius: 5, borderColor: "#fff", borderWidth: 3 };
    display("mode", donut);

    const heat = option("heat", { bottom: 48 });
    heat.xAxis[0].data = months.map((_, index) => monthLabel(index));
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
    display("heat", heat);

    const ranks = Object.entries(skills).sort(([a, nA], [b, nB]) => nB - nA || a.localeCompare(b)).slice(0, 10);
    const bars = option("skills", { top: 31, bottom: 16 });
    bars.xAxis[0].type = "value";
    bars.yAxis[0].type = "category";
    bars.yAxis[0].inverse = true;
    bars.yAxis[0].data = ranks.map(([name]) => name);
    bars.series[0].data = ranks.map(([, count]) => count);
    bars.series[0].barMaxWidth = 13;
    bars.series[0].itemStyle = { color: "#3973f6", borderRadius: [0, 4, 4, 0] };
    empty(bars, ranks.length, "当前筛选下没有可识别技能");
    display("skills", bars);

    const box = option("salary", { bottom: 24 });
    const groups = payGroups.map((values, index) => ({ values: values.sort((a, b) => a - b), index }))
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
    display("salary", box);

    const bins = [0, 0, 0, 0, 0, 0, 0];
    payList.forEach((value) => bins[Math.max(0, Math.min(6, Math.floor((value - 50) / 50)))]++);
    const histogram = option("histogram", { bottom: 15 });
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
    display("histogram", histogram);

    const scatter = option("scatter", { bottom: 49, right: 36 });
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
    display("scatter", scatter);

    const timeline = structuredClone(options.timeline);
    const monthIndices = selections[0] === "" ? months.map((_, index) => index) : [Number(selections[0])];
    timeline.baseOption.timeline.data = monthIndices.map(monthLabel);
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
    display("timeline", timeline);
  };
}

return { mount };
})();
