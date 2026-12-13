"use strict";

const $ = (id) => document.getElementById(id);
const integer = new Intl.NumberFormat("zh-CN");
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 });
const number = (value) => integer.format(value);
const pct = (count, total) => total ? decimal.format(count * 100 / total) + "%" : "—";
const dollars = (value) => "$" + decimal.format(value) + "k";
const modeColors = ["#2868ff", "#8570ed", "#43b8b0", "#78b4f4", "#d9e2ee"];
const threadIds = { "2026-05": "47975571", "2026-06": "48357725", "2026-07": "48747976",
  "2026-08": "49156683", "2026-09": "49522897", "2026-10": "49922569" };

function quantile(sorted, p) {
  const rank = (sorted.length - 1) * p;
  const low = Math.floor(rank);
  return sorted[low] + (sorted[Math.min(low + 1, sorted.length - 1)] - sorted[low]) * (rank - low);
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
  const { rows, months, categories, modes, palette } = payload;
  const threadUrls = payload.thread_urls || Object.fromEntries(
    Object.entries(threadIds).map(([month, id]) => [month, "https://news.ycombinator.com/item?id=" + id]));
  const filters = [$("month"), $("category"), $("mode")];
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

  const renderCharts = hiringChartView.mount(payload, {
    mode: toggleMode, heat: setLinkFilter,
    month: (index) => {
      if (index < months.length) {
        filters[0].value = String(index);
        update();
      }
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

    renderCharts({ selections, total: subset.length, byMonth, aiByMonth, byMode, matrix, payGroups, payList,
      pairs, skills: Object.fromEntries(skills) });
  }

  $("filters").addEventListener("change", update);
  $("filters").addEventListener("reset", () => requestAnimationFrame(update));
  update();
}

if (window.HIRING_DATA && window.echarts) {
  setupCoverage(window.HIRING_DATA);
  setupDashboard(window.HIRING_DATA);
} else {
  $("dashboard-message").hidden = false;
  $("dashboard-message").textContent = "看板资源未加载，请保留 index.html 与前端目录的相对位置。";
}
