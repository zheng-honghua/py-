import 'dart:js_interop';
import 'dart:math' as math;

import 'package:flutter/widgets.dart';
import 'package:intl/intl.dart' show NumberFormat;
import 'package:web/web.dart' as web;

@JS('HIRING_DATA')
external JSObject? get hiringData;

@JS('hiringChartView.mount')
external JSFunction mountCharts(JSObject payload, ChartFilters filters);

extension type ChartFilters._(JSObject _) implements JSObject {
  external ChartFilters({
    required JSFunction mode,
    required JSFunction heat,
    required JSFunction month,
  });
}

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  try {
    final response = await web.window.fetch('dashboard.html'.toJS).toDart;
    if (!response.ok || hiringData == null) {
      throw StateError('Dashboard assets unavailable');
    }
    final template = (await response.text().toDart).toDart;
    runApp(DashboardApp(template: template, payload: hiringData!));
  } catch (_) {
    runApp(
      const Directionality(
        textDirection: TextDirection.ltr,
        child: Center(child: Text('看板资源未加载。请通过项目的本地服务器打开。')),
      ),
    );
  }
}

class DashboardApp extends StatefulWidget {
  const DashboardApp({
    super.key,
    required this.template,
    required this.payload,
  });

  final String template;
  final JSObject payload;

  @override
  State<DashboardApp> createState() => _DashboardAppState();
}

class _DashboardAppState extends State<DashboardApp> {
  @override
  Widget build(BuildContext context) {
    // Flutter owns the application lifecycle. The platform view retains the
    // existing semantic elements, CSS breakpoints and ECharts canvas renderer.
    return Directionality(
      textDirection: TextDirection.ltr,
      child: HtmlElementView.fromTagName(
        tagName: 'div',
        onElementCreated: (Object element) {
          final host = element as web.HTMLDivElement;
          host.style
            ..width = '100%'
            ..height = '100%'
            ..overflow = 'auto'
            ..font = '16px var(--font)'
            ..color = 'var(--ink)'
            ..setProperty('scroll-padding-top', '80px')
            ..setProperty(
              'scroll-behavior',
              web.window.matchMedia('(prefers-reduced-motion: reduce)').matches
                  ? 'auto'
                  : 'smooth',
            );
          host.innerHTML = widget.template.toJS;
          // ECharts measures canvases only after Flutter attaches the platform view.
          void connect(JSNumber _) {
            if (!mounted) return;
            if (!host.isConnected) {
              web.window.requestAnimationFrame(connect.toJS);
              return;
            }
            DashboardController(host, widget.payload).start();
            host.setAttribute('data-flutter-ready', 'true');
          }

          web.window.requestAnimationFrame(connect.toJS);
        },
      ),
    );
  }
}

class DashboardController {
  DashboardController(this.host, this.source)
    : payload = source.dartify() as Map;

  final web.HTMLDivElement host;
  final JSObject source;
  final Map payload;

  static const regionLabels = {
    'JP': '日本',
    'EU': '欧洲',
    'KR': '韩国',
    'CN': '中国',
    'CA': '加拿大',
  };
  static const fallbackThreads = {
    '2026-05': '47975571',
    '2026-06': '48357725',
    '2026-07': '48747976',
    '2026-08': '49156683',
    '2026-09': '49522897',
    '2026-10': '49922569',
  };
  static const modeColors = [
    '#2868ff',
    '#8570ed',
    '#43b8b0',
    '#78b4f4',
    '#d9e2ee',
  ];
  static final integer = NumberFormat.decimalPattern('zh_CN');
  static final decimal = NumberFormat('#,##0.#', 'zh_CN');

  late final List<String> months = List<String>.from(payload['months'] as List);
  late final List<String> categories = List<String>.from(
    payload['categories'] as List,
  );
  late final List<String> modes = List<String>.from(payload['modes'] as List);
  late final List regional = payload['regional_rows'] as List? ?? [];
  late final List rows = payload['rows'] as List;
  late final List<web.HTMLSelectElement> filters = [
    for (final id in ['month', 'category', 'mode'])
      node(id) as web.HTMLSelectElement,
  ];
  late final List<web.HTMLButtonElement> modeButtons;
  late final JSFunction renderCharts;
  int regionPage = 0;

  web.HTMLElement node(String id) =>
      host.querySelector('#$id')! as web.HTMLElement;
  void label(String id, String value) => node(id).textContent = value;
  String number(dynamic value) => integer.format(value);
  String percent(int count, int total) =>
      total == 0 ? '—' : '${decimal.format(count * 100 / total)}%';

  web.HTMLElement element(String tag, {String? cssClass, String? text}) {
    final element = web.document.createElement(tag) as web.HTMLElement;
    if (cssClass != null) element.className = cssClass;
    if (text != null) element.textContent = text;
    return element;
  }

  void listen(web.EventTarget target, String event, void Function() callback) {
    target.addEventListener(event, ((web.Event _) => callback()).toJS);
  }

  void option(web.HTMLSelectElement select, String value, String label) {
    final entry = web.HTMLOptionElement()
      ..value = value
      ..text = label;
    select.appendChild(entry);
  }

  web.HTMLAnchorElement externalLink(
    String href,
    String text, {
    String? cssClass,
  }) {
    return (element('a', cssClass: cssClass, text: text)
          as web.HTMLAnchorElement)
      ..href = href
      ..target = '_blank'
      ..rel = 'noopener';
  }

  void start() {
    setupCoverage();
    final filterOptions = [months, categories, modes];
    for (var i = 0; i < filterOptions.length; i++) {
      for (final (index, value) in filterOptions[i].indexed) {
        option(filters[i], '$index', value);
      }
    }
    final threadUrls =
        payload['thread_urls'] as Map? ??
        {
          for (final entry in fallbackThreads.entries)
            entry.key: 'https://news.ycombinator.com/item?id=${entry.value}',
        };
    for (final month in months) {
      final url = threadUrls[month] as String?;
      if (url != null)
        node('sources').appendChild(externalLink(url, '$month ↗'));
    }
    final regions = {for (final row in regional) row['region']: row};
    for (final row in regions.values) {
      node('sources').appendChild(
        externalLink(
          row['source_url'] as String,
          "${row['publisher']} ${regionLabels[row['region']]} ↗",
        ),
      );
    }

    modeButtons = [
      for (final (index, name) in modes.indexed)
        (element('button', text: name) as web.HTMLButtonElement)
          ..type = 'button'
          ..style.setProperty('--dot', modeColors[index]),
    ];
    for (final (index, button) in modeButtons.indexed) {
      listen(button, 'click', () => toggleMode(index));
      node('mode-legend').appendChild(button);
    }
    renderCharts = mountCharts(
      source,
      ChartFilters(
        mode: ((JSNumber index) => toggleMode(index.toDartInt)).toJS,
        heat: ((JSNumber month, JSNumber category) {
          filters[0].value = '${month.toDartInt}';
          filters[1].value = '${category.toDartInt}';
          update();
        }).toJS,
        month: ((JSNumber index) {
          if (index.toDartInt < months.length) {
            filters[0].value = '${index.toDartInt}';
            update();
          }
        }).toJS,
      ),
    );
    listen(node('filters'), 'change', update);
    listen(node('filters'), 'reset', () {
      web.window.requestAnimationFrame(((JSNumber _) => update()).toJS);
    });
    update();
  }

  void toggleMode(int index) {
    final value = '$index';
    filters[2].value = filters[2].value == value ? '' : value;
    update();
  }

  void setupCoverage() {
    final summary = payload['summary'] as Map?;
    if (summary == null) return;
    final select = node('region') as web.HTMLSelectElement;
    node('coverage').removeAttribute('hidden');
    label('edition-period', "${number(summary['usable_total'])} 条可用记录 · 6 个来源");
    label('coverage-total', number(summary['usable_total']));
    label('coverage-note', '通过正则、OCR、联合与清洗核验的记录');
    (node('records-download') as web.HTMLAnchorElement).href =
        "../../../../${payload['batch_path']}/可用记录.csv";
    final dates =
        regional
            .map((row) => (row['captured_at_utc'] as String).substring(0, 10))
            .toSet()
            .toList()
          ..sort();
    final period = dates.length == 1
        ? dates.first
        : '${dates.first} – ${dates.last}';
    label('regional-period', '来源采集日期 $period · 按原币种显示来源薪资');
    option(select, '', '全部五地区');
    for (final entry in regionLabels.entries) {
      option(select, entry.key, entry.value);
    }

    void render() => renderRegions(select.value, summary);
    final labels = {'HN': 'Hacker News', ...regionLabels};
    for (final entry in labels.entries) {
      final isHn = entry.key == 'HN';
      final publisher = isHn
          ? '${months.first} – ${months.last}'
          : regional.firstWhere(
              (row) => row['region'] == entry.key,
            )['publisher'];
      final item = element('li');
      final link = element('a') as web.HTMLAnchorElement;
      link.href = isHn ? '#hn-overview' : '#region';
      link.appendChild(
        element('strong', text: number(summary['usable_by_region'][entry.key])),
      );
      link.appendChild(
        web.document.createTextNode('${entry.value} · $publisher'),
      );
      if (!isHn) {
        listen(link, 'click', () {
          select.value = entry.key;
          regionPage = 0;
          render();
          select.focus(web.FocusOptions(preventScroll: true));
        });
      }
      item.appendChild(link);
      node('source-counts').appendChild(item);
    }

    listen(select, 'change', () {
      regionPage = 0;
      render();
    });
    listen(node('region-prev'), 'click', () {
      regionPage--;
      render();
    });
    listen(node('region-next'), 'click', () {
      regionPage++;
      render();
    });
    render();
  }

  void renderRegions(String key, Map summary) {
    const pageSize = 8;
    final filtered = key.isEmpty
        ? regional
        : regional.where((r) => r['region'] == key).toList();
    final pages = math.max(1, (filtered.length / pageSize).ceil());
    final pay = (summary['salary_groups'] as List)
        .where(
          (group) =>
              group['region'] != 'HN' &&
              (key.isEmpty || group['region'] == key),
        )
        .map(
          (group) =>
              "${group['currency']} ${number(group['median'])} / 年 · n=${group['rows']}",
        );
    final note = pay.isEmpty ? '暂无通过核验的年薪' : '年薪中位数 ${pay.join('；')}';
    label('region-summary', '${number(filtered.length)} 条 · $note');
    label('region-page', '${regionPage + 1} / $pages');
    (node('region-prev') as web.HTMLButtonElement).disabled = regionPage == 0;
    (node('region-next') as web.HTMLButtonElement).disabled =
        regionPage + 1 >= pages;
    final list = node('regional-jobs')..textContent = '';
    for (final row in filtered.skip(regionPage * pageSize).take(pageSize)) {
      final item = element('li');
      final detail = {
        regionLabels[row['region']],
        row['publisher'],
        row['employer'],
        row['location_evidence'],
      }.whereType<String>().where((value) => value.isNotEmpty).join(' · ');
      item.appendChild(
        element('div')
          ..appendChild(
            externalLink(
              row['job_url'] as String,
              "${row['title']} ↗",
              cssClass: 'job-title',
            ),
          )
          ..appendChild(element('span', cssClass: 'job-detail', text: detail)),
      );
      if ((row['currency'] as String?)?.isNotEmpty ?? false) {
        final low = number(row['annual_low']);
        final high = number(row['annual_high']);
        final range = low == high ? low : '$low–$high';
        item.appendChild(
          element(
            'span',
            cssClass: 'job-pay',
            text: "${row['currency']} $range / 年",
          ),
        );
      }
      list.appendChild(item);
    }
  }

  void update() {
    final selections = [for (final filter in filters) filter.value];
    final selected = selections.map(int.tryParse).toList();
    final byMonth = List.filled(months.length, 0);
    final aiByMonth = List.filled(months.length, 0);
    final byMode = List.filled(modes.length, 0);
    final matrix = List.generate(
      categories.length,
      (_) => List.filled(months.length, 0),
    );
    final payGroups = List.generate(categories.length, (_) => <num>[]);
    final payList = <num>[];
    final pairs = <Map<String, Object>>[];
    final skills = <String, int>{};
    var total = 0;
    for (final row in rows) {
      if (selected.indexed.any(
        (entry) => entry.$2 != null && entry.$2 != row[entry.$1],
      ))
        continue;
      total++;
      final month = (row[0] as num).toInt();
      final category = (row[1] as num).toInt();
      final mode = (row[2] as num).toInt();
      byMonth[month]++;
      if (category == 0) aiByMonth[month]++;
      byMode[mode]++;
      matrix[category][month]++;
      for (final skill in (row[5] as List).cast<String>()) {
        skills.update(skill, (count) => count + 1, ifAbsent: () => 1);
      }
      final pay = row[3] as num?;
      if (pay == null) continue;
      payList.add(pay);
      payGroups[category].add(pay);
      if (row[4] != null) {
        pairs.add({
          'value': [row[4], pay],
          'name': categories[category],
          'itemStyle': {
            'color': (payload['palette'] as List)[category],
            'opacity': .72,
          },
        });
      }
    }
    payList.sort();
    final ai = aiByMonth.fold(0, (sum, count) => sum + count);
    final known = total - byMode[modes.indexOf('未明确')];
    label('scope', '当前 ${number(total)} 帖 / 全部 ${number(rows.length)} 帖');
    label('kpi-posts', number(total));
    label('kpi-posts-detail', "原始快照 ${number(payload['raw_count'])} 条一级帖");
    label('kpi-ai', percent(ai, total));
    label('kpi-ai-detail', '${number(ai)} 条 AI / ML 招聘帖');
    final mid = payList.length ~/ 2;
    final median = payList.isEmpty
        ? null
        : (payList[mid] + payList[(payList.length - 1) ~/ 2]) / 2;
    label('kpi-salary', median == null ? '—' : '\$${decimal.format(median)}k');
    label('kpi-salary-detail', '薪资有效样本 n = ${number(payList.length)}');
    label('kpi-remote', percent(byMode.first, known));
    label(
      'kpi-remote-detail',
      '仅远程 ${number(byMode.first)} 帖 / 明确方式 ${number(known)} 帖',
    );
    label('mode-total', number(total));
    label('scatter-note', '同时披露经验和薪资的帖子 · n = ${number(pairs.length)}');
    node('dashboard-message').toggleAttribute('hidden', total > 0);
    label('dashboard-message', '这组选项没有匹配记录。可以调整筛选范围或重置。');
    for (final (index, button) in modeButtons.indexed) {
      button.textContent = '${modes[index]} ${number(byMode[index])}';
      button.setAttribute('aria-pressed', '${selected[2] == index}');
    }
    renderCharts.callAsFunction(
      null,
      {
        'selections': selections,
        'total': total,
        'byMonth': byMonth,
        'aiByMonth': aiByMonth,
        'byMode': byMode,
        'matrix': matrix,
        'payGroups': payGroups,
        'payList': payList,
        'pairs': pairs,
        'skills': skills,
      }.jsify(),
    );
  }
}
