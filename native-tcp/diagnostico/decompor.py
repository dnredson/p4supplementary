from pathlib import Path
import csv
from statistics import mean

p = Path('sonda')
with (p/'ntcp-probe.csv').open() as f:
    tx = list(csv.reader(f))[1:]
rx = list(csv.reader((p/'100/receiver.log').read_text().splitlines()[1:]))
received = {r[0]:list(map(float,r[1:])) for r in rx}
sent = [r[8:] for r in (p/'100/generator.log').read_text().splitlines()[:-1]]
assert len(tx)==len(received)==len(rx) and sent==[r[0] for r in tx] and set(sent)==set(received)
rows = []
for t,*vals in tx:
    pre,build,send,init,l3,close = [int(n)/1e6 for n in vals]
    calc,delay,capture,callback = received[t]
    assert delay == (calc-float(t))*1000
    rows.append([t,pre,build,send,init,l3,close,send-init-l3-close,
                 (capture-float(t))*1000,(callback-capture)*1000,(calc-callback)*1000,delay])
names = 'tx_s pre build send init l3send close send_other tx_capture capture_callback callback_calc tx_calc'.split()
with (p/'componentes.csv').open('x') as f:
    w = csv.writer(f)
    w.writerow([names[0]]+[k+'_ms' for k in names[1:]])
    w.writerows(rows)
m = {k:mean(v) for k,v in zip(names[1:],list(zip(*rows))[1:])}
m['loop'] = int((p/'ntcp-elapsed.ns').read_text())/1e6/len(rows)
m['outside'] = m['loop']-m['pre']-m['build']-m['send']
print(len(rows),m)
with (p/'medias.csv').open('x') as f:
    w = csv.writer(f)
    w.writerow(['component','mean_ms','n'])
    w.writerows((k,v,len(rows)) for k,v in m.items())
