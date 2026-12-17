"""Offline only. Run once per fresh output directory."""
import csv
import math
import statistics as st
import sys
from collections import Counter
from pathlib import Path


def save(path, header, rows):
    with Path(path).open('x', newline='') as f:
        w = csv.writer(f)
        w.writerow(header.split(','))
        w.writerows(rows)


def validate(folder):
    tx = (folder/'generator.log').read_text().splitlines()
    rx = (folder/'receiver.log').read_text().splitlines()
    if not tx or tx.pop() != 'Finalizado o envio de pacotes.':
        raise ValueError('Incomplete generation')
    if not rx or rx.pop(0) != 'Listening on tcp port 12345':
        raise ValueError('Unexpected capture header')
    sent = [line.removeprefix('Sending ') for line in tx]
    if not sent or any('Sending '+v != line or not math.isfinite(float(v))
                       or float(v) <= 0 for v, line in zip(sent, tx)):
        raise ValueError('Invalid generator log')
    start, end = map(float, (folder/'time.txt').read_text().split())
    if not math.isfinite(end-start) or not 0 < start < end:
        raise ValueError('Invalid execution interval')
    times = list(map(float, sent))
    if times != sorted(times) or not start <= times[0] <= times[-1] <= end:
        raise ValueError('Check sender clock')
    rows = list(csv.reader(rx))
    if not rows or Counter(r[0] for r in rows) - Counter(sent):
        raise ValueError('Missing capture, unknown timestamp or excess copies')
    for row in rows:
        t, r, d = map(float, row)
        if not all(map(math.isfinite, (t, r, d))) or d < 0 or d != (r-t)*1000:
            raise ValueError(row)
    if len(set(sent)) != len(sent):
        raise ValueError('Ambiguous timestamp identities')
    save(folder/'raw.csv', 'tx_timestamp_s,rx_timestamp_s,delay_ms', rows)
    stats = [len(sent)/(end-start), end-start, len(sent), len(rows)]
    print(folder, 'sent/s, elapsed s, sent, received', *stats)
    return stats


def partition(rows):
    rows = sorted(rows, key=lambda r: r[1])
    n, extra = divmod(len(rows), 32)
    if not n:
        raise ValueError('Fewer than 32 observations')
    bins, windows = [], [[] for _ in range(32)]
    offset = 0
    for i in range(32):
        stop = offset + n + (i < extra)
        bins.append([r[2] for r in rows[offset:stop]])
        offset = stop
    first, last = rows[0][1], rows[-1][1]
    if last <= first:
        raise ValueError('No reception interval')
    for _, rx, delay in rows:
        windows[min(31, int(32*(rx-first)/(last-first)))].append(delay)
    return bins, windows


def summarize(groups):
    means = [st.mean(g) if g else None for g in groups]
    middle = means[1:-1]
    if None in middle:
        return means, [None]*3
    sd = st.stdev(middle)
    return means, [st.mean(middle), sd, 1.96*sd/math.sqrt(30)]


def pilot():
    summary, slices = [], []
    for rate in (100, 200, 300, 400):
        folder = Path(str(rate))
        stats = validate(folder)
        with (folder/'raw.csv').open() as f:
            data = [tuple(map(float, row)) for row in list(csv.reader(f))[1:]]
        result = [rate, *stats]
        for mode, groups in zip(('count', 'time'), partition(data)):
            means, values = summarize(groups)
            result.extend(values)
            slices.extend((rate, mode, i, i in (1, 32), len(g), m)
                          for i, (g, m) in enumerate(zip(groups, means), 1))
        summary.append(result)
    save('slices.csv', 'nominal,mode,slice,discarded,n,mean_ms', slices)
    save('summary.csv', 'nominal,effective,elapsed_s,sent,received,mean_ms,sd_ms,ic95_half_ms,time_mean_ms,time_sd_ms,time_ic95_half_ms', summary)
    plot(summary)


def plot(rows):
    cap = max(m+c for *_, m, sd, c, a, b, d in rows) or 1
    low = min(0, *(r[5]-r[7] for r in rows))
    def y(v):
        return 340-260*(v-low)/(cap-low)
    with open('tcp.svg', 'x') as f:
        print('<svg xmlns="http://www.w3.org/2000/svg" width="720" height="420" font-family="sans-serif" text-anchor="middle"><rect width="100%" height="100%" fill="white"/><text x="360" y="35" font-size="20">Latência média TCP (ms) ± IC nominal de 95%</text>', file=f)
        for i in range(6):
            v = low+(cap-low)*i/5
            print(f'<path d="M100 {y(v)}h560" stroke="#ddd"/><text x="55" y="{y(v)+5}">{v:.4g}</text>', file=f)
        for i, row in enumerate(rows):
            x = 160+145*i
            mid, ci = row[5], row[7]
            a, b = y(mid+ci), y(mid-ci)
            print(f'<path d="M{x} {a}V{b} M{x-9} {a}h18 M{x-9} {b}h18" stroke="#12476b" stroke-width="2"/><circle cx="{x}" cy="{y(mid)}" r="4" fill="#007970"/><text x="{x}" y="370">{row[0]}</text>', file=f)
        print('<text x="360" y="403">Taxa nominal (mensagens/s)</text></svg>', file=f)


if __name__ == '__main__':
    if sys.argv[1:] == ['pilot']:
        pilot()
    elif sys.argv[1:] == ['functional']:
        validate(Path('functional'))
    else:
        sys.exit('Use functional or pilot')
