"use strict";

const $ = (id) => document.getElementById(id);
const integer = new Intl.NumberFormat("zh-CN");
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 });
const number = (value) => integer.format(value);
const pct = (count, total) => total ? decimal.format(count * 100 / total) + "%" : "—";
const dollars = (value) => "$" + decimal.format(value) + "k";
const modeColors = ["#2868ff", "#8570ed", "#43b8b0", "#78b4f4", "#d9e2ee"];
const compact = ["AI / ML", "数据工程", "平台安全", "前端全栈", "后端软件", "其他技术"];
const threadIds = { "2026-05": "47975571", "2026-06": "48357725", "2026-07": "48747976",
  "2026-08": "49156683", "2026-09": "49522897", "2026-10": "49922569" };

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

const regionLabels = { JP: "日本", EU: "欧洲", KR: "韩国", CN: "中国", CA: "加拿大" };

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

function setupCoverage(payload) {
  const { summary, regional_rows: regional, months } = payload;
  if (!summary) return;
  const regionFilter = $("region");
  const counts = $("source-counts");
  const labels = Object.entries(regionLabels);
  let page = 0;
  const pageSize = 8;
  $("coverage").hidden = false;
  const range = months[0] + " – " + months.at(-1);
  $("edition-period").textContent = `${number(summary.usable_total)} 条可用记录 · 6 个来源`;
  $("coverage-total").textContent = number(summary.usable_total);
  $("coverage-note").textContent = "通过正则、OCR、联合与清洗核验的记录";
  $("records-download").href = document.body.dataset.projectRoot + payload.batch_path + "/可用记录.csv";
  const dates = [...new Set(regional.map((row) => row.captured_at_utc.slice(0, 10)))].sort();
  const period = dates.length === 1 ? dates[0] : dates.at(0) + " – " + dates.at(-1);
  $("regional-period").textContent = `来源采集日期 ${period} · 按原币种显示来源薪资`;
  regionFilter.add(new Option("全部五地区", ""));
  for (const [key, label] of labels) regionFilter.add(new Option(label, key));
  for (const [key, label] of [["HN", "Hacker News"], ...labels]) {
    const item = element("li");
    const isHn = key === "HN";
    const source = isHn ? range : regional.find((row) => row.region === key).publisher;
    const link = element("a");
    link.href = isHn ? "#hn-overview" : "#region";
    link.append(element("strong", "", number(summary.usable_by_region[key])), label + " · " + source);
    if (!isHn) link.addEventListener("click", () => {
      regionFilter.value = key;
      page = 0;
      render();
      regionFilter.focus({ preventScroll: true });
    });
    item.append(link);
    counts.append(item);
  }

  function render() {
    const key = regionFilter.value;
    const filtered = key ? regional.filter((row) => row.region === key) : regional;
    const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
    const salary = summary.salary_groups.filter((group) => group.region !== "HN" && (!key || group.region === key));
    const payNote = salary.map((group) => `${group.currency} ${number(group.median)} / 年 · n=${group.rows}`);
    const note = payNote.length ? "年薪中位数 " + payNote.join("；") : "暂无通过核验的年薪";
    $("region-summary").textContent = `${number(filtered.length)} 条 · ${note}`;
    $("region-page").textContent = `${page + 1} / ${pages}`;
    $("region-prev").disabled = page === 0;
    $("region-next").disabled = page + 1 >= pages;
    const entries = filtered.slice(page * pageSize, (page + 1) * pageSize).map((row) => {
      const item = element("li");
      const main = element("div");
      const link = element("a", "job-title", row.title + " ↗");
      link.href = row.job_url;
      link.target = "_blank";
      link.rel = "noopener";
      const detail = [regionLabels[row.region], row.publisher, row.employer, row.location_evidence].filter(Boolean);
      main.append(link, element("span", "job-detail", [...new Set(detail)].join(" · ")));
      item.append(main);
      if (row.currency) {
        const low = number(row.annual_low);
        const high = number(row.annual_high);
        item.append(element("span", "job-pay", `${row.currency} ${low === high ? low : low + "–" + high} / 年`));
      }
      return item;
    });
    $("regional-jobs").replaceChildren(...entries);
  }

  regionFilter.addEventListener("change", () => { page = 0; render(); });
  $("region-prev").addEventListener("click", () => { page--; render(); });
  $("region-next").addEventListener("click", () => { page++; render(); });
  render();
}

function setupDashboard(payload) {
  const { rows, months, categories, modes, palette, options } = payload;
  const monthLabel = (index) => months[index];
  const threadUrls = payload.thread_urls || Object.fromEntries(
    Object.entries(threadIds).map(([month, id]) => [month, "https://news.ycombinator.com/item?id=" + id]));
  const filters = [$("month"), $("category"), $("mode")];
  const states = ["trend", "mode", "heat", "skills", "salary", "histogram", "scatter", "timeline"];
  const charts = Object.fromEntries(states.map((name) =>
    [name, echarts.init($(name + "-chart"), null, { renderer: "canvas" })]));
  const chartResize = new ResizeObserver((entries) => {
    entries.forEach(({ target }) => charts[target.id.replace("-chart", "")].resize());
  });
  states.forEach((name) => chartResize.observe($(name + "-chart")));
  const appendOptions = (target, values) => values.forEach((label, index) => target.add(new Option(label, index)));
  appendOptions(filters[0], months);
  appendOptions(filters[1], categories);
  appendOptions(filters[2], modes);
  months.forEach((month) => {
    if (!threadUrls[month]) return;
    const link = document.createElement("a");
    link.href = threadUrls[month];
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = month + " ↗";
    $("sources").append(link);
  });

  const regionalSources = new Map((payload.regional_rows || []).map((row) => [row.region, row]));
  for (const { region, publisher, source_url } of regionalSources.values()) {
    const link = element("a", "", publisher + " " + regionLabels[region] + " ↗");
    link.href = source_url;
    link.target = "_blank";
    link.rel = "noopener";
    $("sources").append(link);
  }

  const modeButtons = modes.map((mode, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = mode;
    button.style.setProperty("--dot", modeColors[index]);
    button.addEventListener("click", () => toggleMode(index));
    $("mode-legend").append(button);
    return button;
  });

  function toggleMode(index) {
    const value = String(index);
    filters[2].value = filters[2].value === value ? "" : value;
    update();
  }

  function setLinkFilter(month, category) {
    filters[0].value = String(month);
    filters[1].value = String(category);
    update();
  }

  charts.mode.on("click", ({ data }) => toggleMode(data.mode));
  charts.heat.on("click", ({ value }) => setLinkFilter(value[0], value[1]));
  charts.trend.on("click", ({ dataIndex }) => {
    if (dataIndex < months.length) {
      filters[0].value = String(dataIndex);
      update();
    }
  });

  function update() {
    const selections = filters.map((filter) => filter.value);
    const subset = rows.filter((row) => selections.every((value, index) => value === "" || Number(value) === row[index]));
    const byMonth = Array(months.length).fill(0);
    const aiByMonth = Array(months.length).fill(0);
    const byMode = Array(modes.length).fill(0);
    const matrix = categories.map(() => Array(months.length).fill(0));
    const payGroups = categories.map(() => []);
    const payList = [];
    const pairs = [];
    const skills = new Map();
    for (const [month, category, mode, pay, years, keywords] of subset) {
      byMonth[month]++;
      if (category === 0) aiByMonth[month]++;
      byMode[mode]++;
      matrix[category][month]++;
      keywords.forEach((name) => skills.set(name, (skills.get(name) || 0) + 1));
      if (pay !== null) {
        payList.push(pay);
        payGroups[category].push(pay);
        if (years !== null) pairs.push({ value: [years, pay], name: categories[category],
          itemStyle: { color: palette[category], opacity: .72 } });
      }
    }
    payList.sort((a, b) => a - b);
    const aiN = aiByMonth.reduce((sum, x) => sum + x, 0);
    const known = subset.length - byMode[modes.indexOf("未明确")];
    $("scope").textContent = `当前 ${number(subset.length)} 帖 / 全部 ${number(rows.length)} 帖`;
    $("kpi-posts").textContent = number(subset.length);
    $("kpi-posts-detail").textContent = `原始快照 ${number(payload.raw_count)} 条一级帖`;
    $("kpi-ai").textContent = pct(aiN, subset.length);
    $("kpi-ai-detail").textContent = `${number(aiN)} 条 AI / ML 招聘帖`;
    $("kpi-salary").textContent = payList.length ? dollars(quantile(payList, .5)) : "—";
    $("kpi-salary-detail").textContent = `薪资有效样本 n = ${number(payList.length)}`;
    $("kpi-remote").textContent = pct(byMode[0], known);
    $("kpi-remote-detail").textContent = `仅远程 ${number(byMode[0])} 帖 / 明确方式 ${number(known)} 帖`;
    $("mode-total").textContent = number(subset.length);
    $("scatter-note").textContent = `同时披露经验和薪资的帖子 · n = ${number(pairs.length)}`;
    $("dashboard-message").hidden = subset.length > 0;
    $("dashboard-message").textContent = "这组选项没有匹配记录。可以调整筛选范围或重置。";
    modeButtons.forEach((button, index) => {
      button.textContent = `${modes[index]} ${number(byMode[index])}`;
      button.setAttribute("aria-pressed", String(selections[2] === String(index)));
    });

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
    empty(trend, subset.length);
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
    empty(heat, subset.length);
    display("heat", heat);

    const ranks = [...skills].sort(([a, nA], [b, nB]) => nB - nA || a.localeCompare(b)).slice(0, 10);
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
      empty(frame, subset.length);
      return frame;
    });
    display("timeline", timeline);
  }

  $("filters").addEventListener("change", update);
  $("filters").addEventListener("reset", () => requestAnimationFrame(update));
  update();
}

paintHero();
new ResizeObserver(paintHero).observe($("orbital").parentElement);
if (window.HIRING_DATA && window.echarts) {
  setupCoverage(window.HIRING_DATA);
  setupDashboard(window.HIRING_DATA);
} else {
  $("dashboard-message").hidden = false;
  $("dashboard-message").textContent = "看板资源未加载，请保留 index.html 与前端目录的相对位置。";
}
