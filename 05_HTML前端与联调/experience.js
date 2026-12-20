"use strict";

window.hiringExperience = (() => {
  const $ = id => document.getElementById(id);
  const number = new Intl.NumberFormat("zh-CN");

  function navigation() {
    const links = [...document.querySelectorAll("[data-section]")];
    const sections = links.map(link => $(link.dataset.section));
    const scroller = document.querySelector(".dashboard-scroll") || window;
    let frame = 0;
    function update() {
      frame = 0;
      const readingLine = document.querySelector(".navigation").getBoundingClientRect().bottom + 120;
      let active = 0;
      sections.forEach((section, index) => {
        if (section && !section.hidden && section.getBoundingClientRect().top <= readingLine) active = index;
      });
      const root = scroller === window ? document.documentElement : scroller;
      if (root.scrollTop > 0 && root.scrollTop + root.clientHeight >= root.scrollHeight - 2) {
        active = sections.length - 1;
      }
      links.forEach((link, index) => {
        if (index === active) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      });
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(update);
    }
    scroller.addEventListener("scroll", schedule, { passive: true });
    new ResizeObserver(schedule).observe(document.querySelector("main"));
    const deepLink = sections.find(section => section && `#${section.id}` === location.hash);
    if (deepLink) requestAnimationFrame(() => deepLink.scrollIntoView({ behavior: "instant" }));
    schedule();
  }

  /** 首屏按主题月份汇总全部 HN 帖子，点击月份联动主图，首屏自身保持全量。 */
  function preview(payload, filters) {
    const { months, rows, summary } = payload;
    if (!months.length) return;
    const counts = Array(months.length).fill(0);
    rows.forEach(([month]) => counts[month]++);
    $("hero-count").textContent = number.format(rows.length);
    $("hero-period").textContent = `${months[0]} — ${months.at(-1)}`;
    $("summary-count").textContent = number.format(summary?.usable_total ?? rows.length);
    $("summary-sources").textContent = number.format(Object.keys(summary?.usable_by_region ?? { HN: 0 }).length);
    $("summary-months").textContent = number.format(months.length);
    const element = $("hero-trend");
    const chart = echarts.init(element, null, { renderer: "canvas" });
    chart.setOption({
      animation: !matchMedia("(prefers-reduced-motion: reduce)").matches,
      animationDuration: 420,
      color: ["#a5c5ff"],
      textStyle: { fontFamily: getComputedStyle(document.body).fontFamily },
      grid: { left: 38, right: 29, top: 18, bottom: 26 },
      xAxis: {
        type: "category", data: months, boundaryGap: false,
        axisLine: { lineStyle: { color: "#6782b35a" } }, axisTick: { show: false },
        axisLabel: { color: "#b2c8ed", fontSize: 10, hideOverlap: true, interval: index => index === 0 || index === months.length - 1 || (index % 4 === 0 && index < months.length - 3) }
      },
      yAxis: {
        type: "value", splitNumber: 4, minInterval: 1,
        axisLabel: { color: "#a9bee5", fontSize: 10 },
        splitLine: { lineStyle: { color: "#a8bdf12a", type: "dashed" } }
      },
      tooltip: { trigger: "axis", confine: true, valueFormatter: value => `${number.format(value)} 帖` },
      series: [{
        type: "line", name: "技术招聘帖", data: counts, showSymbol: true, symbol: "circle", symbolSize: 4,
        lineStyle: { color: "#a5c5ff", width: 2.5 },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: "#83aaff60" }, { offset: 1, color: "#83aaff07" }
        ]) }
      }]
    });
    chart.on("click", ({ dataIndex }) => {
      if (!Number.isInteger(dataIndex)) return;
      filters.month(dataIndex);
      $("hn-overview").scrollIntoView();
    });
    new ResizeObserver(() => chart.resize()).observe(element);
  }

  function mount(payload, filters) {
    navigation();
    preview(payload, filters);
  }

  return { mount };
})();
