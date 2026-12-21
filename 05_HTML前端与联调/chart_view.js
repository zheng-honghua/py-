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
    option.animationDuration = 600;
    option.animationEasing = "cubicOut";
    option.tooltip = { ...option.tooltip, backgroundColor: "#0e1524f5", borderColor: "#3c5278",
      textStyle: { color: "#eaf1ff", fontSize: 12 }, padding: 12 };
    option.animationDurationUpdate = 285;
    option.aria = { enabled: true, decal: { show: false } };
    option.color = ["#5085ff", "#4be4de"];
    option.grid = { left: 19, right: 23, top: 31, bottom: 20, containLabel: true, ...grid };
    if (option.toolbox) {
      Object.assign(option.toolbox, { top: 1, right:14, itemSize: 13, iconStyle: { borderColor: "#9eacc0" } });
      option.toolbox.feature.saveAsImage.backgroundColor = "#10141c";
    }
    for (const axis of [...(option.xAxis || []), ...(option.yAxis || [])]) {
      axis.nameTextStyle = { color: "#b0bdd5" };
      axis.axisLabel = { color: "#a1b0c8", fontSize: Math.max(11,Math.floor(innerWidth/132)), margin: 9, hideOverlap: true };
      axis.axisLine = { show: axis.type !== "value", lineStyle: { color: "#374358" } };
      axis.axisTick = { show: false };
      axis.splitLine = { show: axis.type === "value", lineStyle: { color: "#252e3e" } };
    }
    return option;
  }

  function empty(option, hasData, message = "当前筛选下没有样本") {
    if (!hasData) {
      option.graphic = [{ type: "text", left: "center", top: "middle",
        style: { text: message, fill: "#bbcae2", fontSize: 12, backgroundColor: "#10141c", padding: [8, 12] } }];
    }
  }

  /** 月度双折线。技术帖总量包含 AI / ML 子集，两条线按同一月份轴对齐。 */
  function buildTrendOption(template, { months }, { total, byMonth, aiByMonth }, type="line") {
    const trend = configure(template);
    trend.yAxis[0].splitNumber=4;
    trend.xAxis[0].data = months.slice();
    trend.yAxis[0].type = "value";
    trend.yAxis[0].minInterval = 1;
    trend.series.forEach(line => { line.lineStyle.width = 2.2; });
    trend.series[0].areaStyle.opacity = .5;
    trend.series[0].data = byMonth;
    trend.series[1].data = aiByMonth;
    trend.series[0].areaStyle.color = { type: "linear", x: 0, y: 0, x2: 0, y2: 1,
      colorStops: [{ offset: 0, color: "#3778ff" }, { offset: 1, color: "#10141c" }] };
    if (type==="bar") {
      // 同一月份的两组柱子并列，AI / ML 属于总帖数的子集，不能堆叠相加。
      trend.series=trend.series.map(({name,data})=>({
        type:"bar", name, data, barMaxWidth:16, itemStyle:{borderRadius:[3,3,0,0]}
      }));
    }
    empty(trend, total);
    return trend;
  }

  /** 办公方式占比。各条以全部当前帖数为基准，保留 mode 索引供点击和键盘筛选。 */
  function buildModeOption(template, { modes }, { byMode, total }) {
    const bars = configure(template, {top:28,left:23,right:108,bottom:18});
    const share = value => total ? decimal.format(100*value/total)+"%" : "—";
    bars.xAxis[0] = { type:"value", max:total || 1, show:false };
    Object.assign(bars.yAxis[0], { type:"category", inverse:true, data:modes,
      axisLine:{show:false},axisLabel:{color:"#bec9da",fontSize:12,margin:14} });
    Object.assign(bars.series[0], {
      barWidth:14, showBackground:true, backgroundStyle:{color:"#212b3d",borderRadius:3},
      data:modes.map((name,mode)=>({name,mode,value:byMode[mode],
        itemStyle:{color:modeColors[mode],borderRadius:3}})),
      label:{show:true,position:"right",distance:9,color:"#f1f5ff",fontSize:12,
        formatter:({value})=>number(value)+"  ·  "+share(value)}
    });
    bars.tooltip.formatter=({data})=>data.name+"　"+number(data.value)+" 帖　"+share(data.value);
    empty(bars,total);
    return bars;
  }

  /** 类别与月份热力图。将类别行、月份列转换成 [月索引, 类别索引, 帖数]，颜色上限跟随筛选。 */
  function buildHeatmapOption(template, { months, categories }, { total, matrix }) {
    const heat = configure(template, { bottom: 44 });
    heat.xAxis[0].data = months.slice();
    heat.yAxis[0].data = compact;
    heat.series[0].label={show:months.length<=18,fontSize:11,
      rich:{light:{color:"#f3f7ff",fontSize:11},dark:{color:"#061530",fontSize:11}},
      formatter:({value})=>value[2]?"{"+(value[2]>heat.visualMap.max*.6?"dark":"light")+"|"+value[2]+"}":""};
    heat.series[0].data = matrix.flatMap((values, y) => values.map((count, x) => [x, y, count]));
    heat.series[0].itemStyle = { borderColor: "#10141c", borderWidth: 2, borderRadius: 3 };
    heat.visualMap.max = Math.max(1, ...matrix.flat());
    heat.visualMap.inRange.color = ["#192338", "#244799", "#306cff", "#6daaff", "#87f6fa"];
    heat.visualMap.textStyle = {color:"#b6c3dc"};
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
    const bars = configure(template, { top: 31, bottom: 16, right: 58 });
    bars.xAxis[0].type = "value";
    bars.yAxis[0].type = "category";
    bars.yAxis[0].inverse = true;
    Object.assign(bars.yAxis[0].axisLabel,{interval:0,hideOverlap:false});
    bars.yAxis[0].data = ranks.map(([name]) => name);
    bars.series[0].data = ranks.map(([, count]) => count);
    bars.series[0].barMaxWidth = 13;
    bars.series[0].label={show:true,position:"right",color:"#ccd9ef",distance:8,
      formatter:({value})=>number(value)};
    bars.xAxis[0].show=false;
    bars.series[0].itemStyle = { color: "#477eff", borderRadius: [0, 4, 4, 0] };
    empty(bars, ranks.length, "当前筛选下没有可识别技能");
    return bars;
  }

  /** 薪资箱线图。每类至少五条，以线性插值计算四分位数，须线取 1.5 倍四分位距范围内的最远样本。 */
  function buildSalaryOption(template, { categories }, { payGroups }) {
    const box = configure(template, { bottom: 10 });
    const groups = payGroups.map((values, index) => ({ values: values.slice().sort((a, b) => a - b), index }))
      .filter(({ values }) => values.length >= 5);
    box.xAxis[0].data = groups.map(({ index }) => compact[index]);
    box.xAxis[0].axisLabel.interval = 0;
    box.xAxis[0].axisLabel.formatter=(name,index)=>name+"\nn="+groups[index].values.length;
    box.xAxis[0].axisLabel.lineHeight = 15;
    box.yAxis[0].splitNumber = 3;
    box.yAxis[0].type = "value";
    box.yAxis[0].axisLabel.formatter = dollars;
    box.series[0].itemStyle = { color:"#21489a", borderColor:"#77afff", borderWidth:1.6 };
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
    const peak=Math.max(...bins);
    histogram.series[0].itemStyle = { color: ({value}) => value===peak ? "#54dfd7":"#487bfa", borderRadius: [5, 5, 0, 0] };
    histogram.series[0].label = {show:true,position:"top",color:"#d7e5ff",formatter:({value})=>value || ""};
    histogram.yAxis[0].splitNumber = 4;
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
    scatter.yAxis[0].splitNumber = 3;
    scatter.yAxis[0].axisLabel.formatter = dollars;
    scatter.series[0].data = pairs;
    Object.assign(scatter.dataZoom[1], { height: 17, borderColor:"#37455d", textStyle:{color:"#c9dbff"},
      fillerColor:"#447fff36", handleStyle:{color:"#95b6ff",borderColor:"#95b6ff"} });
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
    timeline.baseOption.timeline.label = { color: "#bbcae2", fontSize: 10,
      interval: (index) => (index % 4 === 0 && index < monthIndices.length - 2) || index === monthIndices.length - 1 };
    Object.assign(timeline.baseOption.timeline, {
      controlStyle:{color:"#9ab7ff",borderColor:"#9ab7ff"}, lineStyle:{color:"#516380"},
      itemStyle:{color:"#7999de"}, checkpointStyle:{color:"#427dff",borderColor:"#b1d0ff"},
      bottom:12
    });
    timeline.baseOption.timeline.left = 33;
    timeline.baseOption.timeline.right = 27;
    timeline.options = monthIndices.map((index) => {
      const frame = configure(timeline.options[index], { bottom: 56 });
      frame.xAxis[0].data = compact;
      frame.xAxis[0].axisLabel.interval = 0;
      frame.xAxis[0].axisLabel.rotate = 0;
      frame.yAxis[0].type = "value";
      frame.yAxis[0].minInterval = 1;
      frame.yAxis[0].splitNumber=3;
      frame.yAxis[0].max = Math.max(1, ...matrix.flat());
      frame.series[0].data = categories.map((_, category) => ({
        value: matrix[category][index], itemStyle: { color: palette[category], borderRadius: [5, 5, 0, 0] }
      }));
      frame.series[0].barMaxWidth = 31;
      frame.series[0].label={show:true,position:"top",color:"#d5e7ff",formatter:({value})=>value || ""};
      frame.title={text:months[index],top:3,left:"center",textStyle:{color:"#a8bfff",fontSize:12}};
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
      entries.forEach(({ target }) => {
        if (target.clientWidth && target.clientHeight) charts[target.id.replace("-chart", "")].resize();
      });
    });
    states.forEach((name) => chartResize.observe($(name + "-chart")));

    charts.mode.on("click", ({ data }) => filters.mode(data.mode));
    charts.heat.on("click", ({ value }) => filters.heat(value[0], value[1]));
    charts.trend.on("click", ({ dataIndex }) => filters.month(dataIndex));
    // 只切换趋势图表现方式，保留所有筛选状态以及其他图的缩放和回放进度。
    let trendType="line", current;
    for(const type of ["line","bar"]) $("trend-"+type).addEventListener("click",()=>{
      trendType=type;
      for(const key of ["line","bar"]) $("trend-"+key).setAttribute("aria-pressed",String(type===key));
      $("trend-chart").setAttribute("aria-label",type==="line"?"招聘帖月度趋势折线图":"招聘帖月度趋势柱形图");
      charts.trend.setOption(buildTrendOption(structuredClone(payload.options.trend),payload,current,type),{notMerge:true});
    });
    window.hiringExperience.mount(payload, filters);
    return function renderCharts(stats) {
      current=stats;
      const selected=["month","category","mode"].map(id=>$(id)).filter(el=>el.value!=="");
      $("deck-clear").hidden=!selected.length;
      $("deck-scope").textContent=selected.length?selected.map(el=>el.selectedOptions[0].textContent).join(" · ")+"  /  "+number(stats.total)+" 帖":"Hacker News  ·  "+number(stats.total)+" 帖";
      for (const name of states) {
        // 每张图只修改自己的模板副本，重置筛选时不会沿用上一轮的坐标轴或空态提示。
        const template = structuredClone(payload.options[name]);
        const option = builders[name](template, payload, stats, trendType);
        charts[name].setOption(option, { notMerge: true });
      }
    };
  }

  return { mount };
})();
