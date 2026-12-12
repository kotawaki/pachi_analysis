"""
日足OHLCチャート生成 (HTML / GitHub Pages 対応)
ロウソク足 + MA5/20/75 + 全期間Fib + 手動部分Fib
"""

import csv, os, glob, json
from collections import defaultdict

import daily_ohlc as daily_source

CSV_DIR   = 'csv/analyze'
OUT_DIR   = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'docs')
OUT_FILE  = os.path.join(OUT_DIR, 'ohlc.html')

RANGES = [
    {'id':'r008_012', 'label':'008〜012番', 'machines':list(range(8,13)), 'start':'20260907'},
    {'id':'r018_019', 'label':'018〜019番', 'machines':list(range(18,20)), 'start':'20260907'},
    {'id':'r35_38',   'label':'35〜38番',  'machines':list(range(35,39)),   'start':'20250604'},
    {'id':'r39_77',   'label':'39〜77番',  'machines':list(range(39,78)),   'start':'20250517'},
    {'id':'r118_121', 'label':'118〜121番','machines':list(range(118,122)), 'start':'20251210'},
    {'id':'r148_153', 'label':'eF.ブルーロックMZ (148〜153番)','machines':list(range(148,154)), 'start':'20251114'},
    {'id':'r154_159', 'label':'入替後台 154〜159番','machines':list(range(154,160)), 'start':'20260428'},
]

def machine_id(value):
    text = str(value).strip()
    try:
        return str(int(text))
    except ValueError:
        return text.lstrip("0") or text

# -------------------------------------------------------
# CSV → 台別・日別 OHLC
# -------------------------------------------------------
def load_ohlc(csv_dir):
    source, _meta = daily_source.load_daily_ohlc()
    if source:
        return {
            machine: {
                date: (row["net"], row["high"], row["low"])
                for date, row in days.items()
            }
            for machine, days in source.items()
        }

    sess = defaultdict(lambda: defaultdict(list))
    for path in sorted(glob.glob(os.path.join(csv_dir,'*','*_analyze.csv'))):
        date = os.path.basename(os.path.dirname(path))
        with open(path, encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                kind = row.get('種別','')
                # ※「稼働なし」も当日の差玉位置情報として使う(当日の最終差玉を正確に取るため)。
                #   伝播分析では当たり判定から除外するが、OHLCではスランプ位置の記録として有効。
                if not kind.strip():
                    continue
                m = row.get('Machine', row.get('machine','')).strip()
                if not m:
                    continue
                m = machine_id(m)
                try:
                    sb = int(row.get('開始差玉', 0) or 0)
                    eb = int(row.get('終了差玉', 0) or 0)
                    st = (row.get('開始時刻','') or '00:00').strip() or '00:00'
                    et = (row.get('終了時刻','') or st).strip() or st
                    sess[m][date].append((st, et, sb, eb))
                except:
                    pass
    # 台別・日別の「当日メトリクス」を作る
    #   net = 当日収支(その日の最終差玉。スランプグラフは毎朝0スタート)
    #   day_high / day_low = 当日の差玉レンジ(0始点を必ず含む)
    daily = {}
    for m, days in sess.items():
        daily[m] = {}
        for date, sl in days.items():
            sl.sort()                                  # 開始時刻順
            last = max(sl, key=lambda x: x[1])         # 終了時刻が最も遅い行
            net = last[3]                              # 当日の最終終了差玉 = 当日収支(0基準)
            pts = [0]                                  # 当日は必ず差玉0からスタート
            for st, et, a, b in sl:
                pts.append(a); pts.append(b)
            daily[m][date] = (net, max(pts), min(pts))
    return daily

def iso(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}"

def build_series(daily, machine_nums, start_date):
    """
    累積スランプ・ローソク足を生成。
      open  = 前日までの累積差玉（窓なし＝連続）
      close = open + 当日収支（net）
      → 色は「当日が勝ちか負けか」を正しく表す（前日比ではない）
      high/low = 当日レンジを累積値に乗せたもの
    """
    ms = [machine_id(m) for m in machine_nums]
    dates = sorted({d for m in ms if m in daily for d in daily[m] if d >= start_date})
    result = []
    cum = 0                                  # 累積差玉
    for date in dates:
        active = [m for m in ms if m in daily and date in daily[m]]
        if not active:
            continue
        net = sum(daily[m][date][0] for m in active)   # 当日収支の合計
        dh  = sum(daily[m][date][1] for m in active)   # 当日高値(0基準)の合計
        dl  = sum(daily[m][date][2] for m in active)   # 当日安値(0基準)の合計
        o = cum
        c = cum + net
        h = max(cum + dh, o, c)
        l = min(cum + dl, o, c)
        result.append({'time': iso(date), 'open':o, 'high':h, 'low':l, 'close':c})
        cum = c                              # 翌日のopenに引き継ぐ（窓なし）
    return result

print("CSV読み込み中...")
ohlc_data = load_ohlc(CSV_DIR)
print(f"  {len(ohlc_data)} 台のデータ取得完了")

os.makedirs(OUT_DIR, exist_ok=True)

chart_data  = {}
ranges_info = []
for r in RANGES:
    rid, label, machines, start = r['id'], r['label'], r['machines'], r['start']
    agg = build_series(ohlc_data, machines, start)
    ind = {}
    for m in machines:
        s = build_series(ohlc_data, [m], start)
        if s:
            ind[str(m)] = s
    chart_data[rid] = {'label': label, 'aggregate': agg, 'machines': ind}
    ranges_info.append({'id': rid, 'label': label})
    print(f"  {label}: 全体{len(agg)}日 / 個別{len(ind)}台")

json_data   = json.dumps(chart_data,  ensure_ascii=False, separators=(',',':'))
ranges_json = json.dumps(ranges_info, ensure_ascii=False)

# -------------------------------------------------------
# HTML テンプレート
# -------------------------------------------------------
HTML = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>パチンコ 差玉チャート</title>
<script src="https://unpkg.com/lightweight-charts@4.1.7/dist/lightweight-charts.standalone.production.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{height:100%;overflow:hidden}
body{background:#0d1117;color:#c9d1d9;font-family:'Segoe UI',Meiryo,sans-serif;font-size:13px;display:flex;flex-direction:column}
#header{background:#161b22;border-bottom:1px solid #30363d;padding:8px 16px;flex-shrink:0}
#header h1{font-size:13px;color:#58a6ff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#tabs{display:flex;background:#161b22;border-bottom:1px solid #30363d;padding:0 8px;gap:2px;overflow-x:auto;flex-shrink:0}
.tab{padding:7px 13px;cursor:pointer;border-bottom:2px solid transparent;color:#8b949e;white-space:nowrap;transition:.15s;user-select:none;font-size:12px}
.tab.active{color:#58a6ff;border-bottom-color:#58a6ff}
.tab:hover{color:#c9d1d9}
#sub-tabs{display:flex;background:#0d1117;padding:5px 8px;gap:4px;overflow-x:auto;flex-shrink:0;border-bottom:1px solid #1c2128;min-height:32px;align-items:center}
.sub-tab{padding:3px 9px;cursor:pointer;border:1px solid #30363d;border-radius:10px;color:#8b949e;font-size:11px;transition:.15s;white-space:nowrap;user-select:none}
.sub-tab.active{background:#1f6feb;border-color:#1f6feb;color:#fff}
.sub-tab:hover{border-color:#58a6ff;color:#c9d1d9}
.sub-tab.fib-blue{color:#79c0ff;border-color:#1f6feb;background:#0d2742}
.sub-tab.fib-yellow{color:#ffd33d;border-color:#9e7b05;background:#2d2608}
.sub-tab.fib-red{color:#ff7b72;border-color:#da3633;background:#3b1214}
.sub-tab.fib-green{color:#56d364;border-color:#238636;background:#102d18}
.sub-tab.provisional{color:#7ee787;border-color:#56d364;background:#153b23;box-shadow:inset 0 0 0 1px #56d36455}
.sub-tab.fib-blue.active{color:#fff;background:#1f6feb}.sub-tab.fib-yellow.active{color:#161b22;background:#ffd33d}.sub-tab.fib-red.active{color:#fff;background:#da3633}.sub-tab.fib-green.active{color:#fff;background:#238636}
.sub-tab.provisional.active{color:#0d1117;background:#7ee787;border-color:#7ee787}
.sub-tab.latest-signal{background:#3a2a10;border-color:#d29922;color:#ffda85}
.sub-tab.latest-signal:hover{border-color:#ffd166;color:#ffe6ab}
.sub-tab.latest-signal.active{background:#ffd166;border-color:#ffd166;color:#1f1600}
#analysis-controls{display:flex;gap:16px;align-items:center;background:#0d1117;border-bottom:1px solid #30363d;padding:7px 10px;flex-shrink:0;min-height:36px}
.analysis-toggle{display:flex;align-items:center;gap:7px;cursor:pointer;white-space:nowrap;font-size:12px;color:#c9d1d9}
.analysis-toggle input{margin:0;width:15px;height:15px}
#fourier-controls{display:flex;gap:7px 14px;align-items:center;flex-wrap:wrap;background:#161b22;border-bottom:1px solid #30363d;padding:6px 10px;flex-shrink:0;min-height:34px}
.fourier-toggle{display:flex;align-items:center;gap:6px;cursor:pointer;white-space:nowrap;font-size:11px;color:#c9d1d9}
.fourier-toggle input{margin:0}.fourier-swatch{width:17px;height:3px;display:inline-block}.fourier-empty{color:#6e7681;font-size:11px}
#main{display:flex;flex:1;min-height:0;overflow-y:auto}
#chart-stack{flex:1;min-width:0}
#chart-container{height:56vh;min-height:340px;position:relative}
.pattern-key{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;padding:6px 10px;border-top:1px solid #30363d;background:#161b22;font-size:11px}
.pattern-key label{display:inline-flex;align-items:center;gap:6px}
.pattern-key input{margin:0}
.pattern-key details{color:#8b949e}
.pattern-key summary{cursor:pointer}
.indicator{border-top:1px solid #30363d}
.indicator-heading{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center;padding:6px 10px;background:#161b22;font-size:11px}
.indicator-heading h2{font-size:12px;color:#c9d1d9}
.indicator-legend{display:flex;flex-wrap:wrap;gap:4px 12px}
.indicator-plot{height:150px;position:relative}
.shared-date-line,.shared-date-label{position:absolute;z-index:9;pointer-events:none}
.shared-date-line{top:0;width:0;border-left:1px dashed #d0d7ded9}
.shared-date-label{bottom:0;padding:3px 6px;border-radius:3px;background:#414a56;color:#f0f6fc;font-size:11px;white-space:nowrap}
.fib-line-label{position:absolute;z-index:8;pointer-events:none;transform:translateY(-50%);padding:2px 5px;border-radius:3px;background:#161b22e6;border:1px solid currentColor;font-size:10px;font-weight:700;white-space:nowrap;line-height:1.2}
#info-panel{width:215px;background:#161b22;border-left:1px solid #30363d;padding:9px 11px;overflow-y:auto;flex-shrink:0;font-size:11px}
.sec{margin-bottom:12px}
.sec-title{color:#58a6ff;font-size:10px;font-weight:700;margin-bottom:5px;text-transform:uppercase;letter-spacing:.5px;border-bottom:1px solid #21262d;padding-bottom:2px}
.row{display:flex;justify-content:space-between;align-items:center;margin:3px 0}
.lbl{color:#8b949e;flex-shrink:0}
.val{color:#c9d1d9;font-weight:600;text-align:right;word-break:break-all}
.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:700}
.gc-on{background:#1a472a;color:#56d364;border:1px solid #56d364}
.gc-off{background:#21262d;color:#6e7681;border:1px solid #30363d}
.rr-g{color:#56d364 !important}
.rr-y{color:#e3b341 !important}
.rr-r{color:#f85149 !important}
.frow{display:flex;justify-content:space-between;margin:2px 0;font-size:11px}
.flbl{color:#8b949e}
.fext{color:#e91e63}
.fval{color:#c9d1d9}
.no-data{display:flex;align-items:center;justify-content:center;height:100%;color:#8b949e;flex-direction:column;gap:8px;font-size:14px}
.ma5c{color:#ffeb3b}
.ma20c{color:#42a5f5}
.ma75c{color:#ff7043}
@media(max-width:720px){
  html,body{height:auto;min-height:100%;overflow-x:hidden;overflow-y:auto}
  body{display:block;font-size:12px}
  #header{padding:7px 9px}
  #header h1{font-size:11px}
  #tabs,#sub-tabs,#analysis-controls,#fourier-controls{overflow-x:auto;flex-wrap:nowrap;scrollbar-width:thin}
  #tabs{padding:0 4px}.tab{padding:7px 10px}
  #sub-tabs{padding:5px 6px}.sub-tab{padding:4px 9px}
  #analysis-controls{padding:7px 8px;gap:14px}
  #fourier-controls{padding:6px 8px;min-height:33px}
  #main{display:flex;flex-direction:column;min-height:0}
  #chart-container{width:100%;height:58vh;min-height:430px;max-height:620px;flex:none;border-bottom:1px solid #30363d}
  #info-panel{width:100%;padding:0 10px 18px;border-left:0;border-top:1px solid #30363d;overflow:visible;font-size:12px}
  #info-panel .sec{margin:0;padding:12px 2px;border-bottom:1px solid #30363d}
  #info-panel .sec-title{font-size:11px;margin-bottom:8px}
  #info-panel .row{margin:6px 0}
  .fib-line-label{font-size:9px;padding:2px 4px}
}
</style>
</head>
<body>
<div id="header">
  <h1><a href="index.html" style="color:#8b949e;text-decoration:none">🏠 トップ</a> &nbsp;｜&nbsp; <a href="groups.html" style="color:#58a6ff;text-decoration:none">🏆 グループ強さランキング</a> &nbsp;｜&nbsp; 🎰 差玉チャート &nbsp;/&nbsp; 日足OHLC &nbsp;/&nbsp; MA5・20・75 &nbsp;/&nbsp; Fibonacci</h1>
</div>
<div id="tabs"></div>
<div id="sub-tabs"></div>
<div id="analysis-controls">
  <label class="analysis-toggle"><input id="fib-partial-toggle" type="checkbox"><span>部分Fib</span></label>
  <button id="fib-partial-clear" type="button">部分Fib Clear</button>
  <label class="analysis-toggle"><input id="fib-global-toggle" type="checkbox"><span>全期間フィボ</span></label>
</div>
<div id="fourier-controls"></div>
<div id="main">
  <div id="chart-stack">
    <div id="chart-container"></div>
    <div class="pattern-key">
      <label><input type="checkbox" id="pattern-toggle" checked>条件シグナル・翌日結果</label>
      <span id="pattern-9-low"></span>
      <span id="pattern-9-zero"></span>
      <span id="pattern-26-low"></span>
      <span id="pattern-26-zero"></span>
      <details>
        <summary>判定条件</summary>
        <p>MACDがシグナルより上の日に、RCI9とRCI26の−80・0上抜けをそれぞれ判定します。各条件は、直前の足が基準線以下、当日の足が基準線より上で成立します。</p>
        <p>条件成立日の足の下にシグナルを表示します。翌暦日の足の上に陽線は〇、陰線は×、同値は＝を表示します。翌暦日のデータがない場合はシグナルだけを表示します。</p>
        <p>表示は「翌日陽線率（翌日陽線件数／照合済み件数）」です。</p>
        <p>☆はRCI26の検証候補です。−80上抜けは前日−90以上〜−85未満、当日−80超〜−75以下。0上抜けは前日−5以上〜0以下、当日0超〜+5以下です。</p>
      </details>
    </div>
    <section class="indicator" aria-labelledby="macd-heading">
      <div class="indicator-heading"><h2 id="macd-heading">MACD (12, 26, 9)</h2><div class="indicator-legend" id="macd-legend"></div></div>
      <div class="indicator-plot" id="macd-plot"></div>
    </section>
    <section class="indicator" aria-labelledby="rci-heading">
      <div class="indicator-heading"><h2 id="rci-heading">RCI (9, 26, 52)</h2><div class="indicator-legend" id="rci-legend"></div></div>
      <div class="indicator-plot" id="rci-plot"></div>
    </section>
  </div>
  <div id="info-panel">
    <div class="sec">
      <div class="sec-title">Fibonacci</div>
      <div id="fib-panel"><span class="flbl">上昇構造の成立時に表示</span></div>
      <div class="row"><span class="lbl">部分Fib</span><span class="val" id="partial-fib-status">OFF</span></div>
      <div class="row"><span class="lbl">始点</span><span class="val" id="partial-fib-start">-</span></div>
      <div class="row"><span class="lbl">終点</span><span class="val" id="partial-fib-end">-</span></div>
    </div>
    <div class="sec">
      <div class="sec-title">MA 最新値</div>
      <div class="row"><span class="lbl ma5c">■ MA5</span><span class="val" id="ma5v">-</span></div>
      <div class="row"><span class="lbl ma20c">■ MA20</span><span class="val" id="ma20v">-</span></div>
      <div class="row"><span class="lbl ma75c">■ MA75</span><span class="val" id="ma75v">-</span></div>
    </div>
  </div>
</div>
<script>
const ALL_DATA    = __JSON_DATA__;
const RANGES_INFO = __RANGES_JSON__;
const latestChartDay = Object.values(ALL_DATA).reduce((latest, {aggregate}) => {
  const last = aggregate.at(-1)?.time;
  return last && last > latest ? last : latest;
}, '');

// =====================================================
// MA (単純移動平均)
// =====================================================
function calcMA(data, p) {
  if (data.length < p) return [];
  const r = []; let s = 0;
  for (let i = 0; i < data.length; i++) {
    s += data[i].close;
    if (i >= p) s -= data[i-p].close;
    if (i >= p-1) r.push({time: data[i].time, value: s/p});
  }
  return r;
}

function calcEMA(data, period, field) {
  if (data.length < period) return [];
  const alpha = 2 / (period + 1);
  let value = data.slice(0, period).reduce((sum, row) => sum + row[field], 0) / period;
  return data.slice(period - 1).map((row, index) => {
    if (index) value += alpha * (row[field] - value);
    return {time: row.time, value};
  });
}

function calcMACD(data) {
  const fast = calcEMA(data, 12, 'close');
  const slow = calcEMA(data, 26, 'close');
  const macd = slow.map((row, index) => ({time: row.time, value: fast[index + 14].value - row.value}));
  const signal = calcEMA(macd, 9, 'value');
  const histogram = signal.map((row, index) => {
    const value = macd[index + 8].value - row.value;
    return {time: row.time, value, color: value >= 0 ? '#26a69a' : '#ef5350'};
  });
  return {macd, signal, histogram};
}

function calcRCI(data, period) {
  const result = [];
  const mean = (period + 1) / 2;
  const timeVariance = period * (period * period - 1) / 12;
  for (let end = period - 1; end < data.length; end++) {
    const ranked = data.slice(end - period + 1, end + 1)
      .map((row, index) => ({price: row.close, timeRank: index + 1}))
      .sort((a, b) => a.price - b.price);
    let covariance = 0, priceVariance = 0;
    for (let begin = 0; begin < period;) {
      let next = begin + 1;
      while (next < period && ranked[next].price === ranked[begin].price) next++;
      // Tied closes share their average rank.
      const priceRank = (begin + 1 + next) / 2 - mean;
      for (let i = begin; i < next; i++) {
        covariance += (ranked[i].timeRank - mean) * priceRank;
        priceVariance += priceRank * priceRank;
      }
      begin = next;
    }
    const time = data[end].time;
    result.push(priceVariance ? {
      time, value: Math.max(-100, Math.min(100, 100 * covariance / Math.sqrt(timeVariance * priceVariance))),
    } : {time});
  }
  return result;
}

const plotStyle = {
  layout: {background: {color: '#0d1117'}, textColor: '#8b949e'},
  grid: {vertLines: {color: '#1c2128'}, horzLines: {color: '#1c2128'}},
  rightPriceScale: {borderColor: '#30363d', minimumWidth: 96},
  timeScale: {borderColor: '#30363d', timeVisible: false, secondsVisible: false},
  crosshair: {vertLine: {visible: false, labelVisible: false}},
};

function mountSharedDate(panes) {
  let time;
  const cursors = panes.map(({chart, plot}) => {
    const line = document.createElement('div');
    const label = document.createElement('div');
    line.className = 'shared-date-line';
    label.className = 'shared-date-label';
    line.hidden = label.hidden = true;
    plot.append(line, label);
    return {chart, line, label};
  });

  function draw() {
    for (const {chart, line, label} of cursors) {
      const scale = chart.timeScale();
      const x = time == null ? null : scale.timeToCoordinate(time);
      const width = scale.width();
      line.hidden = label.hidden = x == null || x < 0 || x >= width;
      if (line.hidden) continue;
      const date = typeof time === 'string' ? time :
        typeof time === 'number' ? new Date(time * 1000).toISOString().slice(0, 10) :
        [time.year, String(time.month).padStart(2, '0'), String(time.day).padStart(2, '0')].join('-');
      line.style.left = x + 'px';
      line.style.bottom = scale.height() + 'px';
      label.textContent = date;
      label.style.left = Math.max(0, Math.min(x - label.offsetWidth / 2, width - label.offsetWidth)) + 'px';
    }
  }
  const move = event => {
    time = event.point ? event.time : undefined;
    draw();
  };
  panes.forEach(({chart}) => chart.subscribeCrosshairMove(move));
  return {
    draw,
    dispose: () => {
      panes.forEach(({chart}) => chart.unsubscribeCrosshairMove(move));
      cursors.forEach(({line, label}) => { line.remove(); label.remove(); });
    },
  };
}

function mountIndicators(priceChart, pricePlot, data, indicators) {
  const {macd, signal, histogram, rci9, rci26} = indicators;
  const candles = data.map(({time}) => ({time}));
  const panels = [
    {id: 'macd', guides: [0], lines: [
      ['差分', '#26a69a', histogram, true], ['MACD', '#58a6ff', macd], ['シグナル', '#ffab70', signal],
    ]},
    {id: 'rci', guides: [-80, 0, 80], lines: [
      ['RCI9', '#58a6ff', rci9], ['RCI26', '#ffab70', rci26],
      ['RCI52', '#d2a8ff', calcRCI(data, 52)],
    ]},
  ].map(({id, guides, lines}) => {
    const plot = document.getElementById(id + '-plot');
    const legend = document.getElementById(id + '-legend');
    const chart = LightweightCharts.createChart(plot, {...plotStyle,
      width: plot.clientWidth, height: plot.clientHeight, handleScroll: false, handleScale: false,
    });
    const calendar = chart.addLineSeries({lineVisible: false, lastValueVisible: false, priceLineVisible: false});
    calendar.setData(candles);
    const series = lines.map(([name, color, points, bars]) => {
      const settings = {color, lastValueVisible: false, priceLineVisible: false,
        priceFormat: {type: 'price', precision: 1, minMove: 0.1}};
      if (id === 'rci') settings.autoscaleInfoProvider = () => ({priceRange: {minValue: -100, maxValue: 100}});
      const line = bars ? chart.addHistogramSeries(settings) : chart.addLineSeries({...settings, lineWidth: 2});
      line.setData(points);
      const tag = document.createElement('span');
      tag.style.color = color;
      const value = points[points.length - 1]?.value;
      tag.textContent = name + ' ' + (value == null ? '—' : value.toFixed(1));
      legend.appendChild(tag);
      return line;
    });
    guides.forEach(price => series[0].createPriceLine({price, color: '#6e7681', lineWidth: 1,
      lineStyle: LightweightCharts.LineStyle.Dashed, axisLabelVisible: false}));
    const observer = new ResizeObserver(() => {
      chart.resize(plot.clientWidth, plot.clientHeight);
      align();
    });
    observer.observe(plot);
    return {chart, plot, calendar, observer};
  });
  const scale = priceChart.timeScale();
  const cursor = mountSharedDate([{chart: priceChart, plot: pricePlot}, ...panels]);
  let indicatorAxisWidth = plotStyle.rightPriceScale.minimumWidth;
  function align() {
    const axisWidth = priceChart.priceScale('right').width();
    if (axisWidth && axisWidth !== indicatorAxisWidth) {
      indicatorAxisWidth = axisWidth;
      panels.forEach(({chart}) => chart.priceScale('right').applyOptions({minimumWidth: axisWidth}));
    }
    const range = scale.getVisibleLogicalRange();
    if (range) panels.forEach(({chart}) => chart.timeScale().setVisibleLogicalRange(range));
    cursor.draw();
  }
  scale.subscribeVisibleLogicalRangeChange(align);
  align();
  return {
    calendar(extra) {
      const dates = [...new Set([...candles, ...extra].map(row => row.time))].sort();
      panels.forEach(({calendar}) => calendar.setData(dates.map(time => ({time}))));
      align();
    },
    dispose() {
      cursor.dispose();
      scale.unsubscribeVisibleLogicalRangeChange(align);
      panels.forEach(({chart, observer}) => {
        observer.disconnect();
        chart.remove();
      });
    },
  };
}

// =====================================================
// Fourier overlay (daily net balance)
// =====================================================
const FOURIER_COLORS = ['#f59e0b','#58a6ff','#22c55e','#f85149','#d2a8ff'];
const FREQUENCY_COLOR = '#f0f6fc';

function analyzeFourier(data, topN) {
  const n = data.length;
  if (n < 20) return null;
  const values = data.map(d => d.close - d.open);
  const mean = values.reduce((a,b) => a+b, 0) / n;
  const centered = values.map(v => v - mean);
  const coeffs = [];
  for (let k = 0; k <= Math.floor(n/2); k++) {
    let re = 0, im = 0;
    for (let t = 0; t < n; t++) {
      const angle = 2 * Math.PI * k * t / n;
      re += centered[t] * Math.cos(angle);
      im -= centered[t] * Math.sin(angle);
    }
    coeffs.push({k,re,im,period:k ? n/k : Infinity,amplitude:2*Math.hypot(re,im)/n});
  }
  const candidates = coeffs.filter(c => c.k > 0 && c.period >= 2 && c.period <= n/2);
  const local = candidates.filter((c,i,a) =>
    c.amplitude >= (i ? a[i-1].amplitude : -1) &&
    c.amplitude >= (i+1<a.length ? a[i+1].amplitude : -1)
  );
  const peaks = local.sort((a,b) => b.amplitude-a.amplitude).slice(0,topN);
  const chartLow = Math.min(...data.map(d => d.low));
  const chartHigh = Math.max(...data.map(d => d.high));
  const chartMid = (chartHigh + chartLow) / 2;
  const chartHalfRange = (chartHigh - chartLow) / 2;
  const components = peaks.map((peak,index) => {
    const phase = Math.atan2(peak.im,peak.re) + Math.PI/2;
    const raw = data.map((_,t) => peak.amplitude*Math.sin(2*Math.PI*peak.k*t/n+phase));
    const rawLow = Math.min(...raw), rawHigh = Math.max(...raw), rawRange = rawHigh-rawLow || 1;
    return {
      rank:index+1, period:peak.period, color:FOURIER_COLORS[index],
      data:data.map((d,t) => ({time:d.time,value:chartLow+(raw[t]-rawLow)*(chartHigh-chartLow)/rawRange}))
    };
  });

  const spectrum = candidates.slice().sort((a,b) => a.period-b.period);
  const logMin = Math.log(spectrum[0].period), logMax = Math.log(spectrum[spectrum.length-1].period);
  const interpolated = [];
  let right = 1;
  for (let i = 0; i < n; i++) {
    const target = logMin + (logMax-logMin)*i/Math.max(n-1,1);
    while (right < spectrum.length-1 && Math.log(spectrum[right].period) < target) right++;
    const left = Math.max(right-1,0);
    const leftLog = Math.log(spectrum[left].period), rightLog = Math.log(spectrum[right].period);
    const fraction = rightLog===leftLog ? 0 : (target-leftLog)/(rightLog-leftLog);
    interpolated.push(spectrum[left].amplitude*(1-fraction)+spectrum[right].amplitude*fraction);
  }
  const spectrumMean = interpolated.reduce((a,b)=>a+b,0)/interpolated.length;
  const deviations = interpolated.map(v=>v-spectrumMean);
  const maxDeviation = Math.max(...deviations.map(Math.abs)) || 1;
  const frequency = data.map((d,i) => ({time:d.time,value:chartMid+chartHalfRange*deviations[i]/maxDeviation}));
  return {frequency,components};
}

function buildFourierControls(analysis, frequencySeries, componentSeries) {
  const controls = document.getElementById('fourier-controls');
  if (!analysis) {
    controls.innerHTML = '<span class="fourier-empty">Fourier: 20営業日以上のデータが必要です</span>';
    return;
  }
  controls.innerHTML = `<label class="fourier-toggle"><input type="checkbox" data-layer="frequency"><span class="fourier-swatch" style="background:${FREQUENCY_COLOR}"></span>Frequency spectrum</label>` +
    analysis.components.map(c => `<label class="fourier-toggle"><input type="checkbox" data-rank="${c.rank}"><span class="fourier-swatch" style="background:${c.color}"></span>#${c.rank} ${c.period.toFixed(2)} days</label>`).join('');
  controls.onchange = event => {
    const input = event.target.closest('input');
    if (!input) return;
    if (input.dataset.layer === 'frequency') {
      frequencySeries.setData(input.checked ? analysis.frequency : []);
      return;
    }
    const item = componentSeries.get(Number(input.dataset.rank));
    if (item) item.series.setData(input.checked ? item.data : []);
  };
}

// =====================================================
// スイング高値 / 安値 検出
// lookback 本前後より高い/低いバーをスイングとみなす
// =====================================================
function detectSwings(data, lb) {
  lb = lb || 5;
  const highs = [], lows = [];
  for (let i = lb; i < data.length - lb; i++) {
    let isH = true, isL = true;
    for (let j = 1; j <= lb; j++) {
      if (data[i].high  <= data[i-j].high  || data[i].high  <= data[i+j].high)  isH = false;
      if (data[i].low   >= data[i-j].low   || data[i].low   >= data[i+j].low)   isL = false;
    }
    if (isH) highs.push({time: data[i].time, price: data[i].high, idx: i});
    if (isL)  lows.push({time: data[i].time, price: data[i].low,  idx: i});
  }
  return {highs, lows};
}

function detectCloseSwings(data, left, right) {
  const highs=[], lows=[];
  for (let i=left;i<data.length-right;i++) {
    let isH=true,isL=true;
    for (let j=1;j<=left;j++) {
      if (data[i].close<=data[i-j].close) isH=false;
      if (data[i].close>=data[i-j].close) isL=false;
    }
    for (let j=1;j<=right;j++) {
      if (data[i].close<=data[i+j].close) isH=false;
      if (data[i].close>=data[i+j].close) isL=false;
    }
    if (isH) highs.push({time:data[i].time,price:data[i].high,close:data[i].close,idx:i});
    if (isL) lows.push({time:data[i].time,price:data[i].low,close:data[i].close,idx:i});
  }
  return {highs,lows};
}

function refineLow(data, pivot) {
  let best=pivot;
  for (let i=Math.max(0,pivot.idx-1);i<=Math.min(data.length-1,pivot.idx+1);i++) {
    if (data[i].low<best.price) best={time:data[i].time,price:data[i].low,idx:i};
  }
  return best;
}

function calendarGap(a, b) {
  return Math.round((Date.parse(`${b}T00:00:00Z`)-Date.parse(`${a}T00:00:00Z`))/86400000);
}

function isValidNWave(data, sl1, sh1, sl2, sh2) {
  if (!(sl1.idx<sh1.idx && sh1.idx<sl2.idx && sl2.idx<sh2.idx)) return false;
  if (!(sl2.price>sl1.price && sh2.price>sh1.price)) return false;
  const gaps=[calendarGap(sl1.time,sh1.time),calendarGap(sh1.time,sl2.time),calendarGap(sl2.time,sh2.time)];
  const minGap=Math.min(...gaps), maxGap=Math.max(...gaps);
  if (minGap<=0 || maxGap>90 || maxGap/minGap>5) return false;
  if (calendarGap(sh2.time,data[data.length-1].time)>21) return false;
  return !data.slice(sh2.idx+1).some(bar=>bar.low<sl2.price);
}

function detectMajorBullStructure(data) {
  const major=detectCloseSwings(data,10,10);
  const medium=detectCloseSwings(data,7,7);
  const recent=detectCloseSwings(data,7,5);
  for (let h=recent.highs.length-1;h>=0;h--) {
    const sh2=recent.highs[h];
    const sl2Raw=[...medium.lows].reverse().find(p=>p.idx<sh2.idx);
    if (!sl2Raw) continue;
    const sl2=refineLow(data,sl2Raw);
    const pairs=major.highs.filter(p=>p.idx<sl2Raw.idx).map(sh1=>{
      const sl1Raw=[...major.lows].reverse().find(p=>p.idx<sh1.idx);
      return sl1Raw ? {sl1:refineLow(data,sl1Raw),sh1} : null;
    }).filter(pair=>pair && isValidNWave(data,pair.sl1,pair.sh1,sl2,sh2));
    if (!pairs.length || data[data.length-1].close<sl2.price) continue;
    const best=pairs.reduce((a,b)=>b.sh1.close>a.sh1.close?b:a);
    return {sl1:best.sl1,sh1:best.sh1,sl2,sh2,major:true};
  }
  return null;
}

function detectBullStructure(data, lb) {
  const major=detectMajorBullStructure(data);
  if (major) return major;
  const {highs,lows} = detectSwings(data,lb||5);
  if (highs.length<2 || lows.length<2) return null;
  const sh2=highs[highs.length-1];
  const sl2=[...lows].reverse().find(p=>p.idx<sh2.idx);
  if (!sl2) return null;
  const sh1=[...highs].reverse().find(p=>p.idx<sl2.idx);
  if (!sh1) return null;
  const sl1=[...lows].reverse().find(p=>p.idx<sh1.idx);
  if (!sl1) return null;
  return isValidNWave(data,sl1,sh1,sl2,sh2) ? {sl1,sh1,sl2,sh2} : null;
}

function detectProvisionalBullStructure(data, lb) {
  const lookback=lb||5;
  const confirmed=detectBullStructure(data,lookback);
  const candidate=detectBullStructure(data,Math.max(2,lookback-1));
  if (!candidate || data[data.length-1].close<candidate.sl2.price) return null;
  if (confirmed && candidate.sh2.idx<=confirmed.sh2.idx) return null;
  return {...candidate,provisional:true};
}

function latestBullStructure(data, lb) {
  const confirmed=detectBullStructure(data,lb||5);
  const provisional=detectProvisionalBullStructure(data,lb||5);
  return {confirmed,provisional,active:provisional||confirmed};
}

function fibPositionClass(data, structure) {
  if (!structure || !data.length) return '';
  const current=data[data.length-1].close;
  const high=structure.sh2.price, low=structure.sl2.price;
  if (current>high) return 'fib-green';
  if (current<low) return '';
  const retracement=(high-current)/(high-low || 1);
  if (retracement<=0.382) return 'fib-blue';
  if (retracement<=0.618) return 'fib-yellow';
  return 'fib-red';
}

function signedFmt(value) {
  const rounded=Math.round(value);
  return (rounded>0?'+':'')+rounded.toLocaleString();
}

function addCalendarDays(isoDate, days) {
  const date=new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate()+days);
  return date.toISOString().slice(0,10);
}

const PATTERNS = [
  {period: 9, threshold: -80, key: 'pattern-9-low', color: '#5eead4', shape: 'circle'},
  {period: 9, threshold: 0, key: 'pattern-9-zero', color: '#fbbf24', shape: 'square'},
  {period: 26, threshold: -80, key: 'pattern-26-low', color: '#93c5fd', shape: 'circle'},
  {period: 26, threshold: 0, key: 'pattern-26-zero', color: '#f9a8d4', shape: 'square'},
];

const thresholdLabel = threshold => threshold < 0 ? '−' + -threshold : String(threshold);

function updatePatternLegend(patterns) {
  for (const {key, period, threshold, color, bullish, evaluated} of patterns) {
    const item = document.getElementById(key);
    item.style.color = color;
    const rate = evaluated ? (100 * bullish / evaluated).toFixed(1) + '%' : '—';
    const count = evaluated == null ? '' : `(${bullish}/${evaluated})`;
    item.textContent = `RCI${period} ${thresholdLabel(threshold)} ${rate}${count}`;
  }
}

function patternSignalLabel(rule, before, after, previousIsYesterday) {
  const {period, threshold} = rule;
  const label = period + ':' + threshold;
  if (period !== 26 || !previousIsYesterday) return label;
  const near = threshold === -80
    ? before >= -90 && before < -85 && after > -80 && after <= -75
    : before >= -5 && before <= 0 && after > 0 && after <= 5;
  return near ? label + '☆' : label;
}

function patternMarkers(data, {macd, signal, rci9, rci26}) {
  const values = rows => new Map(rows.map(({time, value}) => [time, value]));
  const macdAt = values(macd), signalAt = values(signal);
  const rci = {9: values(rci9), 26: values(rci26)};
  const patterns = PATTERNS.map(rule => ({...rule, evaluated: 0, bullish: 0}));
  const markers = [];
  for (let i = 1; i < data.length; i++) {
    const previous = data[i - 1].time;
    const {time} = data[i];
    const next = data[i + 1];
    if (!(macdAt.get(time) > signalAt.get(time))) continue;
    const hits = patterns.filter(rule => {
      const line = rci[rule.period];
      return line.get(previous) <= rule.threshold && line.get(time) > rule.threshold;
    });
    if (!hits.length) continue;
    const previousIsYesterday = addCalendarDays(previous, 1) === time;
    markers.push({time, position: 'belowBar', shape: 'circle', size: 0,
      color: hits.length > 1 ? '#f0f6fc' : hits[0].color,
      text: hits.map(rule => patternSignalLabel(rule, rci[rule.period].get(previous),
        rci[rule.period].get(time), previousIsYesterday)).join(' / ')});

    if (next?.time !== addCalendarDays(time, 1)) continue;
    const delta = next.close - next.open;
    hits.forEach(rule => {
      rule.evaluated++;
      if (delta > 0) rule.bullish++;
    });
    markers.push({time: next.time, position: 'aboveBar', shape: 'circle', size: 0,
      color: delta > 0 ? '#56d364' : delta < 0 ? '#ff7b72' : '#8b949e',
      text: delta > 0 ? '〇' : delta < 0 ? '×' : '＝'});
  }
  return {markers, patterns};
}

function latestMachineSignal(rows, latestDay) {
  if (rows.at(-1)?.time !== latestDay) return '';
  const lastWindows = rows.slice(-(1 + Math.max(...PATTERNS.map(rule => rule.period))));
  const metrics = {
    ...calcMACD(rows), rci9: calcRCI(lastWindows, 9), rci26: calcRCI(lastWindows, 26),
  };
  return patternMarkers(rows.slice(-2), metrics).markers[0]?.text ?? '';
}

function horizontalLineData(startTime, endTime, value) {
  const points=[];
  const start=new Date(`${startTime}T00:00:00Z`);
  const end=new Date(`${endTime}T00:00:00Z`);
  for (let date=start; date<=end; date=new Date(date.getTime()+86400000)) {
    points.push({time:date.toISOString().slice(0,10),value});
  }
  return points;
}

// =====================================================
// ゴールデンクロス検出
// MA5 が MA75 をGC → その後 MA5 が MA20 をGC (75→20 の順)
// =====================================================
function detectGC(ma5, ma20, ma75) {
  const events = [];
  const m5 = {}, m20 = {}, m75 = {};
  ma5.forEach(d  => m5[d.time]  = d.value);
  ma20.forEach(d => m20[d.time] = d.value);
  ma75.forEach(d => m75[d.time] = d.value);

  // MA75が存在する期間を基準にする
  const times = ma75.map(d => d.time);
  let cross75 = null;  // MA5×MA75GC済みフラグ

  for (let i = 1; i < times.length; i++) {
    const t = times[i], tp = times[i-1];
    const v5  = m5[t],  v5p  = m5[tp];
    const v20 = m20[t], v20p = m20[tp];
    const v75 = m75[t], v75p = m75[tp];
    if (v5==null||v5p==null||v20==null||v20p==null||v75==null||v75p==null) continue;

    // ① MA5 が MA75 を下→上へクロス (GC①)
    if (v5p <= v75p && v5 > v75) {
      cross75 = {time: t, price: v5};
    }
    // MA5 が MA75 を上→下へクロス (DC→シーケンスリセット)
    if (v5p >= v75p && v5 < v75) {
      cross75 = null;
    }
    // ② MA5 が MA20 を下→上へクロス (GC②) かつ①済み
    if (cross75 && v5p <= v20p && v5 > v20) {
      events.push({
        type:        'GC_FULL',
        time:        t,
        price:       v5,
        cross75Time: cross75.time,
      });
      cross75 = null;
    }
  }
  return events;
}

// =====================================================
// フィボナッチ水準 (retracement + extension)
// =====================================================
function calcFibs(low, high) {
  const r = high - low;
  return [
    {level:0,     price:high,           label:'0%',      ext:false},
    {level:0.236, price:high - r*0.236, label:'23.6%',   ext:false},
    {level:0.382, price:high - r*0.382, label:'38.2%',   ext:false},
    {level:0.5,   price:high - r*0.5,   label:'50.0%',   ext:false},
    {level:0.618, price:high - r*0.618, label:'61.8%',   ext:false},
    {level:0.786, price:high - r*0.786, label:'78.6%',   ext:false},
    {level:1,     price:low,            label:'100%',    ext:false},
    {level:1.272, price:high + r*0.272, label:'127.2%↑', ext:true},
    {level:1.618, price:high + r*0.618, label:'161.8%↑', ext:true},
  ];
}

// =====================================================
// 情報パネル更新
// =====================================================
function fmt(v) { return Math.round(v).toLocaleString(); }
function lastVal(arr) { return arr.length ? arr[arr.length-1].value : null; }
function swFmt(s) {
  if (!s) return '-';
  return fmt(s.price) + ' (' + s.time.slice(5).replace('-','/') + ')';
}

function updatePanel(data, ma5, ma20, ma75, partial) {
  // MA最新値
  const lv5 = lastVal(ma5), lv20 = lastVal(ma20), lv75 = lastVal(ma75);
  document.getElementById('ma5v').textContent  = lv5  != null ? fmt(lv5)  : '-';
  document.getElementById('ma20v').textContent = lv20 != null ? fmt(lv20) : '-';
  document.getElementById('ma75v').textContent = lv75 != null ? fmt(lv75) : '-';

  const start = partial?.start;
  const end = partial?.end;
  document.getElementById('partial-fib-start').textContent = start ? `${start.time} / ${fmt(start.price)}` : '-';
  document.getElementById('partial-fib-end').textContent = end ? `${end.time} / ${fmt(end.price)}` : '-';
  document.getElementById('partial-fib-status').textContent = !partial?.enabled ? 'OFF' : end ? '表示中' : start ? '終点を選択' : '始点を選択';
  document.getElementById('fib-panel').innerHTML = partial?.layers?.length ? partial.layers.map(f => `<div class="frow"><span class="flbl">${f.label}</span><span class="fval">${fmt(f.price)} (${signedFmt(f.distance)})</span></div>`).join('') : '<span class="flbl">部分FibをONにして2点を選択</span>';
}

// =====================================================
// チャート描画
// =====================================================
let currentChart = null;
let disposeCurrent = () => {};

function renderChart(seriesData) {
  const container = document.getElementById('chart-container');

  if (currentChart) {
    disposeCurrent();
    try { currentChart.remove(); } catch(e) {}
    currentChart = null;
  }
  container.innerHTML = '';
  ['macd-legend', 'rci-legend'].forEach(id => document.getElementById(id).replaceChildren());

  if (!seriesData || seriesData.length === 0) {
    updatePatternLegend(PATTERNS);
    document.getElementById('pattern-toggle').onchange = null;
    document.getElementById('fourier-controls').innerHTML = '<span class="fourier-empty">Fourier: データなし</span>';
    container.innerHTML = '<div class="no-data"><span>📭 データなし</span><small style="color:#6e7681">このレンジはまだ取込済みCSVがありません</small></div>';
    ['ma5v','ma20v','ma75v','partial-fib-status','partial-fib-start','partial-fib-end'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.textContent = '-';
    });
    document.getElementById('fib-panel').innerHTML  = '<span class="flbl">上昇構造の成立時に表示</span>';
    document.getElementById('fib-partial-toggle').checked = false;
    document.getElementById('fib-global-toggle').checked = false;
    return;
  }

  const chart = LightweightCharts.createChart(container, {
    ...plotStyle,
    width:  container.clientWidth,
    height: container.clientHeight,
    crosshair: {...plotStyle.crosshair, mode: LightweightCharts.CrosshairMode.Normal},
  });
  currentChart = chart;

  const priceObserver = new ResizeObserver(() => {
    if (currentChart === chart) chart.applyOptions({
      width:  container.clientWidth,
      height: container.clientHeight,
    });
  });
  priceObserver.observe(container);

  // ローソク足
  const candle = chart.addCandlestickSeries({
    upColor:'#26a69a', downColor:'#ef5350',
    borderVisible: false,
    wickUpColor:'#26a69a', wickDownColor:'#ef5350',
  });
  candle.setData(seriesData);

  // Frequency spectrum + dominant sine components
  const fourier = analyzeFourier(seriesData, 5);
  let frequencySeries = null;
  const componentSeries = new Map();
  if (fourier) {
    frequencySeries = chart.addLineSeries({
      color:FREQUENCY_COLOR, lineWidth:2, title:'Frequency spectrum',
      lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:true,
    });
    frequencySeries.setData([]);
    fourier.components.forEach(component => {
      const series = chart.addLineSeries({
        color:component.color, lineWidth:2, title:`#${component.rank} ${component.period.toFixed(2)}d`,
        lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:true,
      });
      series.setData([]);
      componentSeries.set(component.rank,{series,data:component.data});
    });
  }
  buildFourierControls(fourier, frequencySeries, componentSeries);

  // MA
  const ma5  = calcMA(seriesData, 5);
  const ma20 = calcMA(seriesData, 20);
  const ma75 = calcMA(seriesData, 75);

  const addLine = (data, color, lw, title) => {
    const s = chart.addLineSeries({
      color, lineWidth:lw, title,
      lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:false,
    });
    s.setData(data);
    return s;
  };
  addLine(ma5,  '#ffeb3b', 1, 'MA5');
  addLine(ma20, '#42a5f5', 1, 'MA20');
  addLine(ma75, '#ff7043', 2, 'MA75');

  const metrics = {...calcMACD(seriesData), rci9: calcRCI(seriesData, 9), rci26: calcRCI(seriesData, 26)};
  const {markers, patterns} = patternMarkers(seriesData, metrics);
  updatePatternLegend(patterns);
  const patternToggle = document.getElementById('pattern-toggle');
  const showMarkers = () => candle.setMarkers(patternToggle.checked ? markers : []);
  patternToggle.onchange = showMarkers;
  showMarkers();

  const fibColors=['#d2a8ff','#bc8cff','#a371f7','#8957e5','#6e40c9','#553098','#d2a8ff','#f778ba','#ff7b72'];
  const currentPrice=seriesData[seriesData.length-1].close;
  const fibEndTime=addCalendarDays(seriesData[seriesData.length-1].time,12);
  const makeFibLayers=(fibs,startTime,prefix)=>fibs.map((f,i)=>{
    const data=horizontalLineData(startTime,fibEndTime,f.price);
    const distance=f.price-currentPrice;
    const series=chart.addLineSeries({color:fibColors[i],lineWidth:(f.level===0||f.level===1)?2:1,lineStyle:(f.level===0||f.level===1)?0:2,title:'',lastValueVisible:false,priceLineVisible:false,crosshairMarkerVisible:false});
    const label=document.createElement('div');
    label.className='fib-line-label';
    label.style.color=fibColors[i];
    label.textContent=`${f.label} ${signedFmt(distance)}`;
    label.style.display='none';
    container.appendChild(label);
    return {series,data,f,color:fibColors[i],distance,endTime:fibEndTime,label,visible:false};
  });
  const positionFibLabels=layers=>layers.forEach(layer=>{
    if (!layer.visible) return;
    const x=chart.timeScale().timeToCoordinate(layer.endTime);
    const y=layer.series.priceToCoordinate(layer.f.price);
    if (x==null || y==null || x<0 || x>container.clientWidth || y<0 || y>container.clientHeight) {
      layer.label.style.display='none';
      return;
    }
    layer.label.style.display='block';
    const labelWidth=layer.label.offsetWidth || 90;
    layer.label.style.left=`${Math.max(4,Math.min(container.clientWidth-labelWidth-68,x+8))}px`;
    layer.label.style.top=`${y}px`;
  });
  let syncIndicatorCalendar = () => {};
  const setFibVisibility=(layers,visible)=>{
    layers.forEach(layer=>{
      layer.series.setData(visible?layer.data:[]);
      layer.visible=visible;
      layer.label.style.display=visible?'block':'none';
    });
    syncIndicatorCalendar();
    requestAnimationFrame(()=>positionFibLabels(layers));
  };
  let partial = {enabled:false,start:null,end:null,layers:[]};
  const partialToggle=document.getElementById('fib-partial-toggle');
  const partialClear=document.getElementById('fib-partial-clear');
  const partialLayers=[];
  const rebuildPartial=()=>{
    partialLayers.splice(0).forEach(layer=>{ try{layer.series.setData([]);}catch(e){} layer.label.remove(); });
    syncIndicatorCalendar();
    partial.layers=[];
    if (partial.start && partial.end) {
      const low=Math.min(partial.start.price,partial.end.price), high=Math.max(partial.start.price,partial.end.price);
      const layers=makeFibLayers(calcFibs(low,high),partial.start.time,'Partial Fib');
      partialLayers.push(...layers); partial.layers=layers; setFibVisibility(layers,true);
    }
    updatePanel(seriesData,ma5,ma20,ma75,partial);
  };
  partialToggle.onchange=()=>{
    partial.enabled=partialToggle.checked;
    setFibVisibility(partialLayers, partial.enabled && !!partial.end);
    updatePanel(seriesData,ma5,ma20,ma75,partial);
  };
  partialClear.onclick=()=>{ partial.start=null; partial.end=null; rebuildPartial(); };
  chart.subscribeClick(param=>{
    if (!partial.enabled || !param.point || !param.time) return;
    const price=candle.coordinateToPrice(param.point.y);
    if (price==null) return;
    const point={time:String(param.time),price:Number(price)};
    if (!partial.start || partial.end) { partial.start=point; partial.end=null; }
    else partial.end=point;
    rebuildPartial();
  });
  const globalLow=Math.min(...seriesData.map(d=>d.low)), globalHigh=Math.max(...seriesData.map(d=>d.high));
  const globalFibLayers=makeFibLayers(calcFibs(globalLow,globalHigh),seriesData[0].time,'All Fib');
  setFibVisibility(globalFibLayers,false);
  const globalToggle=document.getElementById('fib-global-toggle');
  globalToggle.checked=false; globalToggle.disabled=false;
  globalToggle.onchange=()=>setFibVisibility(globalFibLayers,globalToggle.checked);

  updatePanel(seriesData, ma5, ma20, ma75, partial);
  chart.timeScale().fitContent();
  chart.timeScale().applyOptions({rightOffset:4});
  const allFibLayers=[...partialLayers,...globalFibLayers];
  const refreshFibLabels=()=>requestAnimationFrame(()=>positionFibLabels(allFibLayers));
  chart.timeScale().subscribeVisibleLogicalRangeChange(refreshFibLabels);
  const labelObserver = new ResizeObserver(refreshFibLabels);
  labelObserver.observe(container);
  const indicators = mountIndicators(chart, container, seriesData, metrics);
  syncIndicatorCalendar = () => {
    const first = [...globalFibLayers, ...partialLayers].filter(item => item.visible)
      .reduce((earliest, item) => earliest && earliest[0].time < item.data[0].time ? earliest : item.data, null);
    indicators.calendar(first ?? []);
  };
  disposeCurrent = () => {
    priceObserver.disconnect();
    labelObserver.disconnect();
    indicators.dispose();
  };
  refreshFibLabels();
}

// =====================================================
// タブ / サブタブ 制御
// =====================================================
function buildMainTabs() {
  const el = document.getElementById('tabs');
  RANGES_INFO.forEach((r, i) => {
    const t = document.createElement('div');
    t.className   = 'tab' + (i===0 ? ' active':'');
    t.textContent = r.label;
    t.dataset.rid = r.id;
    t.addEventListener('click', () => selectRange(r.id));
    el.appendChild(t);
  });
  if (RANGES_INFO.length) selectRange(RANGES_INFO[0].id);
}

function selectRange(rid) {
  document.querySelectorAll('.tab').forEach(t =>
    t.classList.toggle('active', t.dataset.rid === rid)
  );
  const d = ALL_DATA[rid];
  if (!d) return;

  const subEl = document.getElementById('sub-tabs');
  subEl.innerHTML = '';

  const addSub = (key, label, isFirst, signal = '') => {
    const t = document.createElement('div');
    t.className   = 'sub-tab' + (isFirst ? ' active':'');
    if (signal) {
      t.classList.add('latest-signal');
      t.title = latestChartDay + ' シグナル成立 ' + signal;
    }
    t.textContent = label;
    t.dataset.key = key;
    t.addEventListener('click', () => {
      document.querySelectorAll('.sub-tab').forEach(s => s.classList.remove('active'));
      t.classList.add('active');
      selectSeries(rid, key);
    });
    subEl.appendChild(t);
  };

  addSub('aggregate', '📊 全体合計', true);
  Object.keys(d.machines).sort((a,b)=>+a-+b).forEach(m =>
    addSub('m_'+m, m+'番', false, latestMachineSignal(d.machines[m], latestChartDay))
  );

  selectSeries(rid, 'aggregate');
}

function selectSeries(rid, key) {
  const d = ALL_DATA[rid];
  if (!d) return;
  const series = (key==='aggregate') ? d.aggregate : d.machines[key.replace('m_','')];
  renderChart(series || []);
}

buildMainTabs();
const requestedMachine = new URLSearchParams(location.search).get('machine');
if (requestedMachine) {
  const machine = String(Number(requestedMachine));
  const range = RANGES_INFO.find(item => ALL_DATA[item.id]?.machines?.[machine]);
  if (range) {
    selectRange(range.id);
    const target = document.querySelector(`.sub-tab[data-key="m_${machine}"]`);
    if (target) target.click();
  }
}
</script>
</body>
</html>"""

html = HTML.replace('__JSON_DATA__', json_data).replace('__RANGES_JSON__', ranges_json)

with open(OUT_FILE, 'w', encoding='utf-8') as f:
    f.write(html)

size_kb = os.path.getsize(OUT_FILE) / 1024
print(f"\nOK: generated {OUT_FILE}")
print(f"   ファイルサイズ: {size_kb:.0f} KB")
print(f"\n【使い方】")
print(f"  ブラウザで開く : {os.path.abspath(OUT_FILE)}")
print(f"  GitHub Pages  : charts/ohlc_chart.html をリポジトリにプッシュ → GitHub Pages で公開")
print(f"\n【機能】")
print(f"  ローソク足 + MA5(黄)/MA20(青)/MA75(橙)")
print(f"  全期間フィボナッチ: 各系列の High / Low をチェック操作で描画")
print(f"  部分フィボナッチ: チャート上で始点・終点を選択して描画")
