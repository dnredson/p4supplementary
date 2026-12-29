"""Plot only measured future campaign outputs; fail on any missing condition."""
import argparse,json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import csv
p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
data=[];delays={}
for protocol in ['tcp','custom']:
 for rate in [100,200,300,400]:
  label=protocol+str(rate);root=a.root/label;metrics=json.loads((root/'analysis/metrics.json').read_text());window=json.loads((root/'window.json').read_text())
  if metrics['nonempty_central_slices']!=30:raise SystemExit('Incomplete central slices: '+label)
  low=window['start_ns']+60*10**9;high=window['end_ns']-60*10**9
  rows=list(csv.DictReader((root/'analysis/latency-individual.csv').open()))
  values=[float(r['delay_ms']) for r in rows if low<=int(r['rx_ns'])<high]
  assert values
  data.append((label,rate,metrics));delays[label]=np.sort(values)
a.out.mkdir(parents=True,exist_ok=False)
for confidence in [95,99]:
 fig,ax=plt.subplots(figsize=(9,5))
 for protocol,offset in [('tcp',-3),('custom',3)]:
  selected=[(rate,m) for label,rate,m in data if label.startswith(protocol)]
  ax.errorbar([r+offset for r,m in selected],[m['central_mean_of_means_ms'] for r,m in selected],yerr=[m['ci'+str(confidence)+'_t_half_ms'] for r,m in selected],marker='o',capsize=4,label=protocol)
 ax.set(xlabel='Taxa nominal (msg/s)',ylabel='Média das 30 médias temporais (ms)',title='IC'+str(confidence)+'% nominal t de Student; consultar autocorrelação')
 ax.legend();ax.grid(alpha=.2);fig.tight_layout()
 for ext in ['png','svg']:fig.savefig(a.out/('mean-ci'+str(confidence)+'.'+ext),dpi=170)
 plt.close(fig)
for ccdf in [False,True]:
 fig,ax=plt.subplots(figsize=(9,5))
 for label,values in delays.items():
  n=len(values);y=(n-np.arange(1,n+1))/n if ccdf else np.arange(1,n+1)/n;keep=y>0 if ccdf else np.ones(n,dtype=bool)
  ax.step(values[keep],y[keep],where='post',label=label)
 if ccdf:ax.set_yscale('log')
 ax.set(xlabel='Atraso individual central (ms)',ylabel='P(D > d)' if ccdf else 'P(D ≤ d)',title='CCDF empírica' if ccdf else 'ECDF empírica')
 ax.legend(ncol=2);ax.grid(alpha=.2);fig.tight_layout()
 for ext in ['png','svg']:fig.savefig(a.out/(('ccdf' if ccdf else 'ecdf')+'.'+ext),dpi=170)
 plt.close(fig)
