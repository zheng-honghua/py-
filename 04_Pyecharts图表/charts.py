"""Build ECharts option templates and serialize the dashboard's analysis records."""
from argparse import ArgumentParser
import json
import hashlib
from pathlib import Path

import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Bar, Boxplot, HeatMap, Line, Page, Scatter, Timeline

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "05_HTML前端与联调"
VERIFIED = WEB / "verified_batch.json"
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


def build_trend_chart(months):
    """创建月度双折线模板。技术帖总量包含 AI / ML 子集，两条线按同一月份轴对齐。"""
    trend = Line().add_xaxis(months)
    trend.add_yaxis("技术招聘帖", [], is_smooth=True, symbol="circle", symbol_size=7,
                    areastyle_opts=opts.AreaStyleOpts(opacity=.16),
                    label_opts=opts.LabelOpts(is_show=False))
    trend.add_yaxis("AI / ML", [], is_smooth=True, symbol="circle", symbol_size=6,
                    label_opts=opts.LabelOpts(is_show=False))
    return global_options(trend)


def build_mode_chart():
    """办公方式横条按含未明确项的帖子总数缩放，标签同时显示原始帖数。"""
    modes = Bar().add_xaxis(MODES).add_yaxis("办公方式", []).reversal_axis()
    return global_options(modes, "item")


def build_heat_chart(months):
    """创建类别与月份热力图模板。将类别行、月份列转换成 [月索引, 类别索引, 帖数]，颜色上限跟随筛选。"""
    heat = HeatMap().add_xaxis(months).add_yaxis("招聘帖", CATEGORIES, [],
                                                label_opts=opts.LabelOpts(is_show=True, font_size=11))

    visualmap = opts.VisualMapOpts(
        min_=0, max_=100, orient="horizontal", pos_bottom="0%", pos_left="center",
        range_color=["#edf3ff", "#87adff", "#245cf1"], is_calculable=True,
    )
    return global_options(heat, "item", visualmap=visualmap)


def build_skills_chart():
    """创建技能排行条形图模板。按提及帖数降序取前十，同数时按名称排序。"""
    skills = Bar().add_xaxis([]).add_yaxis("提及帖数", [], label_opts=opts.LabelOpts(is_show=False)).reversal_axis()
    return global_options(skills)


def build_salary_chart():
    """创建薪资箱线图模板。每类至少五条，以线性插值计算四分位数，须线取 1.5 倍四分位距范围内的最远样本。"""
    salary = Boxplot().add_xaxis([]).add_yaxis("年薪区间中点", [],
                                              itemstyle_opts=opts.ItemStyleOpts(color="#e1eaff", border_color="#2868ff"))
    return global_options(salary, "item")


def build_histogram_chart():
    """创建年薪直方图模板。单位为千美元，按 50 分箱，首尾两组分别收纳低于 100 和不低于 350 的值。"""
    histogram = Bar().add_xaxis([]).add_yaxis("薪资样本量", [], label_opts=opts.LabelOpts(is_show=False))
    return global_options(histogram)


def build_scatter_chart():
    """创建经验与薪资散点图模板。只接收同时披露经验和薪资的点，横轴为最低年数，纵轴为年薪中点（千美元）。"""
    scatter = Scatter().add_xaxis([]).add_yaxis("帖子", [], symbol_size=11,
                                               label_opts=opts.LabelOpts(is_show=False))
    return global_options(scatter, "item", True)


def build_timeline_chart(months):
    """创建月度回放柱状图模板。每月取热力矩阵的一列，所有帧统一纵轴上限，方便跨月比较。"""
    timeline = Timeline()
    timeline.add_schema(is_auto_play=False, play_interval=1700, pos_bottom="3%",
                        label_opts=opts.LabelOpts(color="#526179", font_size=10))
    for month in months or [""]:
        bar = Bar().add_xaxis(CATEGORIES).add_yaxis("招聘帖", [0] * len(CATEGORIES),
                                                 label_opts=opts.LabelOpts(is_show=False))
        global_options(bar)
        timeline.add(bar, month)
    return timeline


def chart_options(months):
    """按前端使用的图表键汇总模板，实际数据由浏览器筛选后填入。"""
    return {
        "trend": build_trend_chart(months),
        "mode": build_mode_chart(),
        "skills": build_skills_chart(),
        "salary": build_salary_chart(),
        "heat": build_heat_chart(months),
        "scatter": build_scatter_chart(),
        "histogram": build_histogram_chart(),
        "timeline": build_timeline_chart(months),
    }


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


def verified_payload(config):
    path = ROOT / json.loads(config.read_text(encoding="utf-8"))["batch"]
    result = json.loads((path / "可用记录核验汇总.json").read_text(encoding="utf-8"))
    export = path / "可用记录.csv"
    if result["status"] != "PASS" or hashlib.sha256(export.read_bytes()).hexdigest() != result["records_sha256"]:
        raise ValueError("Verified dashboard data failed integrity validation")
    records = pd.read_csv(export)
    if (len(records) != result["usable_total"] or
            records["region"].value_counts().to_dict() != result["usable_by_region"]):
        raise ValueError("Dashboard group counts disagree with the verified export")
    hn = records[records["region"] == "HN"].rename(columns={"annual_mid": "salary_mid_usd"})
    captured = pd.to_datetime(records["captured_at_utc"], utc=True).dt.tz_convert("Asia/Shanghai")
    result["capture_start_cn"] = captured.min().isoformat()
    result["capture_end_cn"] = captured.max().isoformat()
    payload = pack(hn)
    payload.update({
        "summary": result,
        "raw_count": result["hn_raw"],
        "thread_urls": result["sources"],
        "batch_path": path.relative_to(ROOT).as_posix(),
        "regional_rows": records.loc[records["region"] != "HN", [
            "region", "publisher", "title", "employer", "location_evidence", "job_url",
            "source_url", "captured_at_utc", "currency", "annual_low", "annual_high"
        ]].fillna("").to_dict(orient="records"),
    })
    return payload


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="use a standalone HN clean CSV instead of the audited batch")
    parser.add_argument("--verified-config", type=Path, default=VERIFIED)
    parser.add_argument("--output", type=Path, default=WEB / "data.js")
    args = parser.parse_args()
    if args.input is None and args.verified_config.exists():
        payload = verified_payload(args.verified_config)
    else:
        source = args.input or DATA
        payload = pack(pd.read_csv(source))
        payload["raw_count"] = json.loads((source.parent / "cleaning_audit.json").read_text(encoding="utf-8"))["raw_rows"]
    charts = chart_options(payload["months"])
    # A Page provides the shared chart composition. The frontend displays the
    # Page's serialized chart options and replaces series data on filter changes.
    page = Page().add(*charts.values())
    payload["options"] = {
        key: json.loads(chart.dump_options_with_quotes())
        for key, chart in zip(charts, page._charts)
    }
    args.output.write_text(
        "window.HIRING_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + ";\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
