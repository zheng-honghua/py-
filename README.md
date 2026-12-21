# AI 与技术岗位招聘市场洞察

Python 数据分析与可视化课程项目，方向 A「区域就业市场与薪资竞争力分析」。新版看板收录 5,053 条通过核验的记录。样本覆盖 Hacker News 2025 年 6 月至 2026 年 11 月的 18 期招聘主题，以及日本、欧洲、韩国、中国和加拿大五个来源。看板分别展示 Hacker News 的月度趋势和五地区样本，本币薪资按来源展示。

[大屏预览](./05_HTML前端与联调/看板预览.png) · [滚动版全览](./05_HTML前端与联调/网页实拍/全页.png) · [图表预览与接口说明 PDF](./04_Pyecharts图表/图表预览与接口说明.pdf) · [单张图表](./04_Pyecharts图表/图表预览/)

## 打开看板

HireScope 默认使用五屏演示，方向键翻页。右上角可打开全屏、开始每 12 秒轮播或切换到滚动版。[演示操作说明](./05_HTML前端与联调/前端说明与验收.md)

Flutter Web 看板通过本地 HTTP 打开。运行 `python run.py --web` 后访问 `http://127.0.0.1:8000/`。源码检出或修改后，已安装 Flutter SDK 时用 `python run.py --web --build-frontend` 编译并启动。

Flutter/Dart 管理筛选、分页、指标计算和图表联动。桌面版使用 ECharts 展示八种二维交互图表。

解压后双击根目录的 **index.html**。ECharts 和分析数据已随项目提供，可离线查看。保留五个目录及其相对位置。页面展示可用记录总数与六个来源的样本量，支持五地区岗位筛选、原帖跳转和 CSV 下载，并保留 Hacker News 的 8 张图表与月度回放。

[可用记录 CSV](./03_数据清洗与分析/数据验证/results/20261202-expanded-hn-capture/可用记录.csv) · [核验批次](./03_数据清洗与分析/数据验证/results/20261202-expanded-hn-capture/) · [核验汇总](./03_数据清洗与分析/数据验证/results/20261202-expanded-hn-capture/可用记录核验汇总.json)

## 五人分工与提交

| 成员 | 目录 | 主要工作和提交件 |
| --- | --- | --- |
| 01 | `01_项目统筹与答辩` | 选题、课程检查点、PDF 报告、立项和答辩 PPT、AI 协作记录、演示 MP4 |
| 02 | `02_数据采集与溯源` | Requests + BeautifulSoup 爬虫、18 期原始一级帖、五地区快照、日志和字段字典 |
| 03 | `03_数据清洗与分析` | Pandas 清洗、正则提取、OCR 交叉验证、可用记录 CSV 和独立重算 |
| 04 | `04_Pyecharts图表` | Pyecharts 图表配置、数据导出、图表口径和答辩代码要点 |
| 05 | `05_HTML前端与联调` | Flutter Web、ECharts 交互图表、浏览器测试记录和看板截图 |

## 复现

建议 Python 3.10–3.13。运行命令时将终端工作目录切换到本目录。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

Windows PowerShell 使用 `py -m venv .venv` 和 `.\.venv\Scripts\Activate.ps1`。重建读取 `05_HTML前端与联调/verified_batch.json` 指向的已核验 CSV，检查文件哈希和各来源计数后重写 `data.js`。运行 `python run.py --collect` 会重新采集当前 18 期 Hacker News 主题，保留原有五地区快照，自动核验并在可用总量达到 3,000 时重建看板。HN 串行采集间隔至少 30 秒，18 期下载约需 9 分钟，另计 OCR 用时。报告、幻灯片和录屏使用上一版六期快照。

单独复采五地区可运行 `spider_regions.py`。要将新的 Hacker News 和五地区核验批次合并，运行 `build_verified_dataset.py` 并依次传入两份批次目录，再运行 `python run.py`。

## 样本口径

Hacker News 以一级招聘帖为单位，一帖可含多个岗位。五地区以站点岗位链接为单位。来源内按记录 ID 去重，企业或岗位可能跨月或跨站重复出现。主题月份用于观察 HN 发帖变化。薪资提取要求文本写明美元或给出支持美元口径的美国地点线索，有效值为年薪区间中点，未披露或无法确认的记录在薪资统计中留空。报告、看板及数据字典给出更多规则与样本限制。

## 四位成员上传 GitHub

Windows 同学先解压提交包，再在自己的成员目录中双击 **Windows上传到GitHub.cmd**。保留同目录中的 `upload-to-github.ps1`。Mac 同学双击 **上传到GitHub.command**，或在对应目录的终端运行 `/bin/bash ./上传到GitHub.command`。

脚本把成员目录提交到 [zheng-honghua/py-](https://github.com/zheng-honghua/py-) 的 `main` 分支。首次运行需要用有该仓库写权限的个人 GitHub 账号完成浏览器授权。Windows 会通过 WinGet 安装缺少的 Git 或 GitHub CLI。有 Homebrew 的 Mac 会安装缺少的 GitHub CLI。Windows 电脑没有 WinGet 时，可以先安装 [Git for Windows](https://git-scm.com/download/win) 和 [GitHub CLI](https://cli.github.com/)，再双击启动器。

本地 Git 工作区位于各成员目录的隐藏子目录 `.github-upload/worktree`。脚本拉取最新 `main`，新增或更新同名文件，保留远端的其他目录和仅在远端存在的文件。没有文件改动时跳过提交。上传成功后终端会显示提交链接，可作为分工凭据。

## 五地区扩展样本

五地区数据来自 Japan Dev、Arbeitnow、Coupang 招聘站、V2EX 和加拿大 Job Bank。[来源、逐条 CSV 和复采方法](./03_数据清洗与分析/数据验证/五地区来源与核验.md)

## 数据真实性与准确性测试

每次爬取结束后自动做正则、来源截图 OCR、联合对照和清洗测试。每批次的 HTTP 原文、截图、原始与清洗数据和所有核验结果集中放在 `03_数据清洗与分析/数据验证/results/` 的对应文件夹。先打开批次内的 `逐条核验.csv` 查看原文、OCR 文字、来源和差异。已有批次可以重跑并保留新结果。[采集后自动核验](./03_数据清洗与分析/数据验证/采集后自动核验.md)

复采前安装项目依赖。有 Microsoft Edge 时可直接运行，亦可用 `python -m playwright install chromium` 安装浏览器。每次修改清洗和统计规则后，用对应的数据快照重跑核验。新版核验保留全部候选及待复核记录。只有通过正则、OCR、联合检查和清洗核验的记录进入可用 CSV 和看板。[核验说明、代码与结果](./03_数据清洗与分析/数据验证/README.md)

## 提交前

把压缩包文件名中的「待填写组号」替换成实际组号，并在成员 01 的分工登记表补上实名、学号与真实 Git 链接。课程平台的周度打卡和现场答辩由小组按实际安排完成。演示为 2 分 12 秒的字幕录屏。此工程采用离线交互路线。
