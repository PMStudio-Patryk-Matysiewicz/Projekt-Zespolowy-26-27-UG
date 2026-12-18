"""SVG charts of a trained Q table: the learned strategy next to basic strategy, and the learning curve."""

import math
from pathlib import Path
from xml.sax.saxutils import escape

from .blackjack import Action
from .qlearning import DEALER_UPCARDS, HARD_ROWS, PAIR_ROWS, SOFT_ROWS, chart

SURFACE = '#ffffff'
INK = '#191919'
MUTED = '#666666'
GRID = '#e5e5e5'
SERIES = '#257de0'
ACTIONS = {
    Action.HIT: ('H', 'Dobierz (hit)', '#ec4647'),
    Action.STAND: ('S', 'Stój (stand)', '#f2a600'),
    Action.DOUBLE: ('D', 'Podwój (double)', '#00b894'),
    Action.SPLIT: ('P', 'Rozdziel (split)', '#257de0'),
}
UNKNOWN = '#d9d9d9'
FONT = 'font-family="system-ui, -apple-system, Segoe UI, sans-serif"'

CELL_W, CELL_H, GAP = 28, 20, 2
LABEL_W, PANEL_GAP, SECTION_GAP = 44, 36, 34


def _text(x, y, text, size=12, anchor='start', fill=INK, weight='normal'):
    return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
            f'font-weight="{weight}">{escape(str(text))}</text>')


def _row_label(section, row):
    if section == 'soft':
        return f'A,{row - 11}'
    if section == 'pair':
        return 'A,A' if row == 11 else f'{row},{row}'
    return str(row)


def _dealer_label(dealer):
    return 'A' if dealer == 11 else str(dealer)


def heatmap_svg(q):
    cells = {(s, r, d): (learned, basic) for s, r, d, learned, basic in chart(q)}
    sections = (('hard', 'Ręce twarde', HARD_ROWS), ('soft', 'Ręce miękkie', SOFT_ROWS), ('pair', 'Pary', PAIR_ROWS))
    grid_w = LABEL_W + len(DEALER_UPCARDS) * (CELL_W + GAP)
    width = 2 * grid_w + PANEL_GAP + 40
    parts, y = [], 92
    differ = sum(learned != basic for learned, basic in cells.values())

    parts.append(_text(20, 30, 'Strategia wyuczona przez Q-learning a podstawowa strategia', 18, weight='600'))
    parts.append(_text(20, 52, f'6 talii, krupier staje na miękkim 17. Obwiedzione pola: decyzja inna niż w '
                               f'podstawowej strategii ({differ} z {len(cells)}).', 12, fill=MUTED))
    legend_x = 20
    for letter, label, color in ACTIONS.values():
        parts.append(f'<rect x="{legend_x}" y="64" width="14" height="14" rx="3" fill="{color}"/>')
        parts.append(_text(legend_x + 4, 75, letter, 10, fill=INK, weight='700'))
        parts.append(_text(legend_x + 20, 75, label, 12))
        legend_x += 30 + 7 * len(label)

    for section, title, rows in sections:
        y += SECTION_GAP
        for panel, (heading, pick) in enumerate((('Q-learning', 0), ('Podstawowa strategia', 1))):
            x0 = 20 + panel * (grid_w + PANEL_GAP)
            parts.append(_text(x0, y - 22, f'{title} – {heading}', 13, weight='600'))
            for col, dealer in enumerate(DEALER_UPCARDS):
                cx = x0 + LABEL_W + col * (CELL_W + GAP) + CELL_W / 2
                parts.append(_text(cx, y - 6, _dealer_label(dealer), 11, 'middle', MUTED))
            for i, row in enumerate(rows):
                ry = y + i * (CELL_H + GAP)
                parts.append(_text(x0 + LABEL_W - 8, ry + 14, _row_label(section, row), 11, 'end', MUTED))
                for col, dealer in enumerate(DEALER_UPCARDS):
                    learned, basic = cells[section, row, dealer]
                    action = (learned, basic)[pick]
                    letter, _, color = ACTIONS[action] if action else ('–', '', UNKNOWN)
                    cx = x0 + LABEL_W + col * (CELL_W + GAP)
                    parts.append(f'<rect x="{cx}" y="{ry}" width="{CELL_W}" height="{CELL_H}" rx="3" fill="{color}"/>')
                    if pick == 0 and learned != basic:
                        parts.append(f'<rect x="{cx + 1.25}" y="{ry + 1.25}" width="{CELL_W - 2.5}" '
                                     f'height="{CELL_H - 2.5}" rx="2" fill="none" stroke="{INK}" stroke-width="2.5"/>')
                    parts.append(_text(cx + CELL_W / 2, ry + 14, letter, 11, 'middle', INK, '700'))
        parts.append(_text(20 + LABEL_W, y + len(rows) * (CELL_H + GAP) + 14,
                           'kolumny: odkryta karta krupiera', 10, fill=MUTED))
        y += len(rows) * (CELL_H + GAP) + 20

    return _svg(width, y + 16, parts)


def _ticks(lo, hi, count=5):
    span = (hi - lo) or abs(hi) or 1
    raw = span / (count - 1)
    magnitude = 10 ** math.floor(math.log10(raw))
    step = next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)
    start = math.floor(lo / step) * step
    ticks = [start]
    while ticks[-1] < hi - 1e-12:
        ticks.append(ticks[-1] + step)
    return ticks


def _line_chart(x0, y0, w, h, points, title, y_label, fmt, reference=None, y_range=None):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points] + ([reference[0]] if reference else [])
    y_ticks = _ticks(*(y_range or (min(ys), max(ys))))
    lo, hi = y_ticks[0], y_ticks[-1]
    x_max = max(xs) or 1

    def px(v):
        return x0 + v / x_max * w

    def py(v):
        return y0 + h - (v - lo) / (hi - lo) * h

    parts = [_text(x0 - 50, y0 - 30, title, 14, weight='600'), _text(x0 - 50, y0 - 12, y_label, 11, fill=MUTED)]
    for v in y_ticks:
        parts.append(f'<line x1="{x0}" x2="{x0 + w}" y1="{py(v):.1f}" y2="{py(v):.1f}" stroke="{GRID}"/>')
        parts.append(_text(x0 - 8, py(v) + 4, fmt(v), 10, 'end', MUTED))
    for v in _ticks(0, x_max, 6):
        if v <= x_max:
            parts.append(_text(px(v), y0 + h + 16, f'{v / 1e6:g}'.replace('.', ','), 10, 'middle', MUTED))
    parts.append(_text(x0 + w / 2, y0 + h + 34, 'rozegrane rozdania treningowe (mln)', 11, 'middle', MUTED))
    if reference:
        value, label = reference
        parts.append(f'<line x1="{x0}" x2="{x0 + w}" y1="{py(value):.1f}" y2="{py(value):.1f}" '
                     f'stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="5 4"/>')
        parts.append(_text(x0 + 6, py(value) + 16, f'{label}: {fmt(value)}', 11, 'start', INK))
    path = ' '.join(f'{"M" if i == 0 else "L"}{px(x):.1f},{py(y):.1f}' for i, (x, y) in enumerate(points))
    parts.append(f'<path d="{path}" fill="none" stroke="{SERIES}" stroke-width="2" stroke-linejoin="round"/>')
    for x, y in points:
        parts.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="3.5" fill="{SERIES}" stroke="{SURFACE}" stroke-width="2"/>')
    last_x, last_y = points[-1]
    parts.append(_text(px(last_x) - 6, py(last_y) + 18, f'po treningu: {fmt(last_y)}', 11, 'end', INK, '600'))
    return parts


def curve_svg(data):
    curve = data['curve']

    def percent(v):
        return f'{v * 100:+.1f}%'.replace('.', ',')

    def share(v):
        return f'{v * 100:.0f}%'

    returns = [(p['episodes'], p['return']) for p in curve]
    agreement = [(p['episodes'], p['agreement']) for p in curve]
    baseline = data.get('baseline_return')
    parts = _line_chart(
        80, 70, 620, 200, returns[1:] if returns[0][1] < -0.2 else returns,
        'Krzywa uczenia: średni wynik na rozdanie', 'w % stawki: 50 tys. rozdań z tego samego shoe po każdym etapie (szum pomiaru ok. ±0,5 pp.)',
        percent, (baseline, 'podstawowa strategia') if baseline is not None else None,
    )
    parts += _line_chart(
        80, 430, 620, 200, agreement,
        'Zgodność z podstawową strategią', f'odsetek pól tabeli strategii z tą samą decyzją ({len(list(chart({})))} pól)',
        share, y_range=(0, 1),
    )
    if returns[0][1] < -0.2:
        parts.append(_text(30, 330, f'Przed treningiem bot zawsze dobiera: {percent(returns[0][1])} na rozdanie '
                                    '(poza skalą wykresu).', 11, fill=MUTED))
    return _svg(740, 690, parts)


def _svg(width, height, parts):
    body = '\n'.join(parts)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" {FONT}>\n<rect width="100%" height="100%" fill="{SURFACE}"/>\n'
            f'{body}\n</svg>\n')


def write_charts(data, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {'qlearning-strategy.svg': heatmap_svg(data['q']), 'qlearning-curve.svg': curve_svg(data)}
    for name, svg in files.items():
        (out_dir / name).write_text(svg, encoding='utf-8')
    return [out_dir / name for name in files]
