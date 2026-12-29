import csv,json,math,statistics as st
from pathlib import Path
from collections import Counter

def quantile(x,p):
    x=sorted(x); i=(len(x)-1)*p; j=int(i);return x[j]+(x[min(j+1,len(x)-1)]-x[j])*(i-j)

def analyze(run,warm,tail):
    m=json.loads((run/'sender.json').read_text()); duration=m['duration_s']; rate=m['rate']; start=m['start_ns']; lo=start+warm*10**9; hi=start+(duration-tail)*10**9
    if hi<=lo:raise ValueError('empty measurement interval')
    with (run/'tx.csv').open() as f: tx=list(csv.DictReader(f))
    with (run/'rx.csv').open() as f: rx=list(csv.DictReader(f))
    tc=Counter(int(r['tx_ns']) for r in tx);rc=Counter(int(r['tx_ns']) for r in rx);tmap={int(r['tx_ns']):int(r['send_done_ns']) for r in tx}
    selected={k for k in tc if lo<=k<hi}; bins=[[] for _ in range(30)]; delays=[]; neg=0
    for r in rx:
        k=int(r['tx_ns']); delay=(int(r['rx_ns'])-k)/1e6
        if k in selected and tc[k]==rc[k]==1:
            if delay<0: neg+=1;continue
            bins[min(29,(k-lo)*30//(hi-lo))].append(delay);delays.append(delay)
    if not delays: raise ValueError('No valid paired observations')
    missing=sum(rc[k]==0 for k in selected); dup=sum(n-1 for n in rc.values() if n>1)+sum(n-1 for n in tc.values() if n>1); unexpected=sum(n for k,n in rc.items() if k not in tc)
    means=[st.mean(x) for x in bins if x]; sd=st.stdev(means) if len(means)>1 else None
    rate_real=len(selected)/((hi-lo)/1e9); elapsed=(m['end_ns']-start)/1e9
    clock_drift=abs(elapsed-(m['end_monotonic_s']-m['start_monotonic_s'])) if 'start_monotonic_s' in m else None
    overrun=max(0,(max(tmap.values())-(start+duration*10**9))/1e6)
    # Explicit gates, not historical equivalence. Duration and rate are particularly important with Scapy.
    gate=(len(means)==30 and missing==0 and dup==0 and unexpected==0 and neg==0 and abs(rate_real/rate-1)<=.20 and overrun<=5 and elapsed<=duration+1 and (clock_drift is None or clock_drift<=.005))
    result=dict(protocol=m['protocol'],rate=rate,tx_total=len(tx),rx_total=len(rx),tx_measured=len(selected),rx_paired=len(delays),missing=missing,duplicates=dup,unexpected=unexpected,negative=neg,rate_actual=rate_real,elapsed_s=elapsed,clock_drift_s=clock_drift,send_overrun_ms=overrun,mean_ms=st.mean(delays),mean_of_30_ms=st.mean(means),sd_30_ms=sd,ci95_normal_half_ms=1.96*sd/math.sqrt(30) if len(means)==30 else None,ci95_t_half_ms=2.04523*sd/math.sqrt(30) if len(means)==30 else None,p95_ms=quantile(delays,.95),p99_ms=quantile(delays,.99),gate=gate,nonempty_slices=len(means))
    with (run/'slices.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['slice','n','mean_ms']);w.writerows((i+1,len(x),st.mean(x) if x else '') for i,x in enumerate(bins))
    (run/'metrics.json').write_text(json.dumps(result,indent=2));return result
