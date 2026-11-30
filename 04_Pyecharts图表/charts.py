"""Build ECharts option templates and serialize the dashboard's analysis records."""
from argparse import ArgumentParser
import json
from pathlib import Path

import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Bar, Boxplot, HeatMap, Line, Page, Pie, Scatter, Timeline

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "05_HTML前端与联调"
DATA = ROOT / "03_数据清洗与分析" / "clean_data.csv"
PALETTE = ["#2868ff", "#6359e8", "#32a5ee", "#51bda7", "#a995ed", "#8d99af"]
CATEGORIES = ["AI / ML", "数据工程", "平台与安全", "前端与全栈", "后端与通用软件", "其他技术岗位"]
MODES = ["远程", "混合", "现场", "多种方式", "未明确"]


def global_options(chart, tooltip="axis", zoom=False, visualmap=None):
    return chart.set_global_opts(
        tooltip_opts=opts.TooltipOpts(trigger=tooltip, is_confine=True),
        toolbox_opts=opts.ToolboxOpts(is_show=True, pos_right="13px",
                                      feature={"saveAsImage": {"title": "保存图表"}}),
        datazoom_opts=[opts.DataZoomOpts(type_="inside", range_start=0, range_end=100),
                       opts.DataZoomOpts(type_="slider", range_start=0, range_end=100, pos_bottom="1%")] if zoom else None,
        legend_opts=opts.LegendOpts(is_show=False), visualmap_opts=visualmap,
    )


def chart_options(months):
    trend = Line().add_xaxis(months)
    trend.add_yaxis("技术招聘帖", [], is_smooth=True, symbol="circle", symbol_size=7,
                    areastyle_opts=opts.AreaStyleOpts(opacity=.16),
                    label_opts=opts.LabelOpts(is_show=False))
    trend.add_yaxis("AI / ML", [], is_smooth=True, symbol="circle", symbol_size=6,
                    label_opts=opts.LabelOpts(is_show=False))
    modes = Pie().add("办公方式", [("未明确", 0)], radius=["54%", "73%"], center=["50%", "50%"],
                      label_opts=opts.LabelOpts(is_show=False))
    skills = Bar().add_xaxis([]).add_yaxis("提及帖数", [], label_opts=opts.LabelOpts(is_show=False)).reversal_axis()
    salary = Boxplot().add_xaxis([]).add_yaxis("年薪区间中点", [],
                                              itemstyle_opts=opts.ItemStyleOpts(color="#e1eaff", border_color="#2868ff"))
    heat = HeatMap().add_xaxis(months).add_yaxis("招聘帖", CATEGORIES, [],
                                                label_opts=opts.LabelOpts(is_show=True, font_size=11))
    scatter = Scatter().add_xaxis([]).add_yaxis("帖子", [], symbol_size=11,
                                               label_opts=opts.LabelOpts(is_show=False))
    histogram = Bar().add_xaxis([]).add_yaxis("薪资样本量", [], label_opts=opts.LabelOpts(is_show=False))
    timeline = Timeline()
    timeline.add_schema(is_auto_play=False, play_interval=1700, pos_bottom="3%",
                        label_opts=opts.LabelOpts(color="#526179", font_size=10))
    for month in months or [""]:
        bar = Bar().add_xaxis(CATEGORIES).add_yaxis("招聘帖", [0] * len(CATEGORIES),
                                                 label_opts=opts.LabelOpts(is_show=False))
        global_options(bar)
        timeline.add(bar, month)

    visualmap = opts.VisualMapOpts(
        min_=0, max_=100, orient="horizontal", pos_bottom="0%", pos_left="center",
        range_color=["#edf3ff", "#87adff", "#245cf1"], is_calculable=True,
    )
    charts = {
        "trend": global_options(trend), "mode": global_options(modes, "item"),
        "skills": global_options(skills), "salary": global_options(salary, "item"),
        "heat": global_options(heat, "item", visualmap=visualmap), "scatter": global_options(scatter, "item", True),
        "histogram": global_options(histogram), "timeline": timeline,
    }
    return charts


def pack(data):
    months = sorted(data["thread_month"].unique().tolist())
    rows = []
    for record in data.itertuples(index=False):
        rows.append([
            months.index(record.thread_month), CATEGORIES.index(record.category),
            MODES.index(record.work_mode),
            None if pd.isna(record.salary_mid_usd) else record.salary_mid_usd / 1000,
            None if pd.isna(record.experience_min_years) else int(record.experience_min_years),
            [] if pd.isna(record.skills) else record.skills.split(";"),
        ])
    return {"months": months, "categories": CATEGORIES, "modes": MODES,
            "palette": PALETTE, "rows": rows}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DATA)
    args = parser.parse_args()
    data = pd.read_csv(args.input)
    payload = pack(data)
    charts = chart_options(payload["months"])
    # A Page provides the shared chart composition. The frontend displays the
    # Page's serialized chart options and replaces series data on filter changes.
    page = Page().add(*charts.values())
    payload["options"] = {
        key: json.loads(chart.dump_options_with_quotes())
        for key, chart in zip(charts, page._charts)
    }
    payload["raw_count"] = json.loads((DATA.parent / "cleaning_audit.json").read_text())["raw_rows"]
    (WEB / "data.js").write_text(
        "window.HIRING_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + ";\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
