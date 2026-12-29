"""Analyze a future fixed 1920-second measured collection; never creates observations."""
import argparse,csv,json,math,statistics as st
from collections import Counter
from decimal import Decimal
from pathlib import Path
from analyze_pilot import save,ns,moments,temporal

def analyze(root,out):
 meta=json.loads((root/'window.json').read_text());start=meta['start_ns'];end=meta['end_ns']
 assert end-start==1920*10**9 and meta['completed_real_interval'],'Collection was not completed; preserve as a failed attempt'
 sources=list(csv.DictReader((root/'source-transmitted.csv').open()))
 sent=Counter(r['key'] for r in sources if start<=int(r['wire_tx_ns'])<end)
 received=[];proto=meta['condition']['protocol']
 if proto=='tcp':
  for row in csv.reader((root/'receiver-original.txt').read_text().splitlines()):
   if len(row)!=3:continue
   tx,rx,delay=row
   try:record=dict(key=tx,tx_ns=ns(tx),rx_ns=ns(rx),delay_ms=float(delay))
   except (ValueError,ArithmeticError):continue
   if not math.isfinite(record['delay_ms']) or record['delay_ms']<0:raise ValueError('Invalid latency')
   received.append(record)
 else:
  for r in csv.DictReader((root/'custom-shared-output/rx.csv').open()):
   tx=int(r['tx_ns']);rx=int(r['rx_ns']);received.append(dict(key=str(tx),tx_ns=tx,rx_ns=rx,delay_ms=(rx-tx)/1e6))
 seen=Counter(r['key'] for r in received)
 unknown=[r for r in received if start<=r['rx_ns']<end and r['key'] not in sent]
 selected=[r for r in received if start<=r['rx_ns']<end and r['key'] in sent]
 assert selected,'No measured reception in fixed window'
 out.mkdir(parents=True,exist_ok=False)
 slices,stats,ac,central=temporal(selected,start,end)
 assert len(slices)==32 and all(r['end_ns']-r['start_ns']==60*10**9 for r in slices)
 metrics=dict(protocol=proto,nominal_rate=meta['condition']['nominal_rate_msg_s'],real_window_s=1920,sent_observed=sum(sent.values()),received_matched_including_drain=sum(min(n,seen[k]) for k,n in sent.items()),lost_after_drain=sum((sent-seen).values()),duplicates=sum(max(0,seen[k]-sent[k]) for k in sent),effective_rate_msg_s=sum(sent.values())/1920,latency_window='reception timestamp; first and last 60-second slices discarded',clock_residual_ns=meta['clock_residual_ns'])
 metrics['loss_fraction']=metrics['lost_after_drain']/metrics['sent_observed'] if metrics['sent_observed'] else None
 metrics['unexpected_receptions_in_window']=len(unknown)
 metrics['quality_flags']=meta['quality_flags']
 metrics['all_quality_checks_pass']=all(meta['quality_flags'].values()) and not unknown
 metrics.update(stats);save(out/'slices.csv',slices);save(out/'autocorrelation.csv',ac);save(out/'latency-individual.csv',selected)
 (out/'metrics.json').write_text(json.dumps(metrics,indent=2));print(json.dumps(metrics,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();analyze(a.root,a.out)
