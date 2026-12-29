"""Measured data only. Run on the controller's existing NumPy/SciPy/Matplotlib environment."""
import argparse,csv,json,math,statistics as st,hashlib
from collections import Counter
from decimal import Decimal
from pathlib import Path
import numpy as np
from scipy.stats import t as student_t
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def save(path,rows):
    if not rows:return
    with path.open('x',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def netdev(path):
    result={};container=None
    for line in path.read_text().splitlines():
        if line.startswith(('ntcp-','p4fh-')):container=line.strip()
        elif ':' in line and container:
            name,values=line.split(':',1);result[container+'/'+name.strip()]=list(map(int,values.split()))
    return result
def counter_metrics(folder,proto):
    before=netdev(folder/('before' if proto=='tcp' else 'before.txt'));after=netdev(folder/('after' if proto=='tcp' else 'after.txt'))
    delta={key:[a-b for a,b in zip(after[key],before[key])] for key in before}
    endpoint='ntcp-host2/host2-p1-sw2-p2' if proto=='tcp' else 'p4fh-h2/fhh2'
    return dict(destination_iface_rx_delta=delta[endpoint][1],interface_error_drop_delta=sum(v[i] for v in delta.values() for i in [2,3,10,11]))
def ns(s):return int(Decimal(str(s))*Decimal(10**9))
def quant(v,p):return float(np.quantile(v,p,method='linear'))
def moments(values):
    return dict(mean_ms=st.mean(values),sd_packet_ms=st.stdev(values) if len(values)>1 else None,
                median_ms=st.median(values),p95_ms=quant(values,.95),p99_ms=quant(values,.99),p999_ms=quant(values,.999),max_ms=max(values))
def native(folder,rate):
    tx=[x[8:] for x in (folder/'generator.log').read_text().splitlines() if x.startswith('Sending ')]
    assert (folder/'generator.log').read_text().splitlines()[-1]=='Finalizado o envio de pacotes.'
    with (folder/'raw.csv').open() as f:raw=list(csv.DictReader(f))
    rx=[]
    for r in raw:
        delay=float(r['delay_ms']);assert math.isfinite(delay) and delay>=0
        assert delay==(float(r['rx_timestamp_s'])-float(r['tx_timestamp_s']))*1000
        rx.append(dict(key=r['tx_timestamp_s'],tx_ns=ns(r['tx_timestamp_s']),rx_ns=ns(r['rx_timestamp_s']),delay_ms=delay))
    start,end=map(Decimal,(folder/'time.txt').read_text().split())
    metadata=dict(protocol='tcp',implementation='native-L3',nominal_rate=rate,nominal_duration_s=64,start_ns=ns(start),end_ns=ns(end),duration_real_s=float(end-start),duration_sender_s=None,wall_monotonic_residual_s=None)
    return tx,rx,metadata

def custom(folder,rate):
    txrows=list(csv.DictReader((folder/'tx.csv').open()));rxrows=list(csv.DictReader((folder/'rx.csv').open()))
    integ=list(csv.DictReader((folder/'integrity.csv').open()));assert len(integ)==len(rxrows)
    tx=[r['tx_ns'] for r in txrows];rx=[]
    for r,i in zip(rxrows,integ):
        assert i['integrity_ok']=='True' and int(i['field1'])==123 and i['field2_hex']=='00'*8
        assert ((int(r['tx_ns'])//1000)&0xffffffff)==int(i['timestamp_u32'])
        delay=(int(r['rx_ns'])-int(r['tx_ns']))/1e6;assert math.isfinite(delay) and delay>=0
        rx.append(dict(key=r['tx_ns'],tx_ns=int(r['tx_ns']),rx_ns=int(r['rx_ns']),delay_ms=delay))
    timing=json.loads((folder/'driver-timing.json').read_text());sender=json.loads((folder/'sender.json').read_text())
    assert sender['socket_mode']=='per-packet'
    metadata=dict(protocol='custom',implementation='historical-adapter-L2-per-packet',nominal_rate=rate,nominal_duration_s=64,start_ns=timing['start_ns'],end_ns=timing['end_ns'],duration_real_s=timing['duration_docker_exec_s'],duration_sender_s=(sender['end_ns']-sender['start_ns'])/1e9,wall_monotonic_residual_s=timing['wall_clock_elapsed_s']-timing['duration_docker_exec_s'])
    return tx,rx,metadata

def temporal(rx,start,end):
    assert end>start
    groups=[[] for _ in range(32)]
    for r in rx:
        if start<=r['rx_ns']<end:groups[min(31,((r['rx_ns']-start)*32)//(end-start))].append(r['delay_ms'])
    rows=[]
    for i,g in enumerate(groups):
        rows.append(dict(slice=i+1,discarded=i in (0,31),start_ns=start+(end-start)*i//32,end_ns=start+(end-start)*(i+1)//32,n=len(g),mean_ms=st.mean(g) if g else None))
    means=[r['mean_ms'] for r in rows[1:-1]]
    values=[d for g in groups[1:-1] for d in g]
    summary=dict(temporal_method='32 equal windows across measured driver interval; discard first and last',window_s=(end-start)/32e9,nonempty_central_slices=sum(x is not None for x in means),central_n=len(values),central_mean_of_means_ms=None,sd_slice_means_ms=None,ci95_t_half_ms=None,ci99_t_half_ms=None,lag1=None)
    ac=[]
    if all(x is not None for x in means):
        sd=st.stdev(means);mean=st.mean(means);n=len(means)
        summary.update(central_mean_of_means_ms=mean,sd_slice_means_ms=sd,ci95_t_half_ms=float(student_t.ppf(.975,n-1))*sd/math.sqrt(n),ci99_t_half_ms=float(student_t.ppf(.995,n-1))*sd/math.sqrt(n))
        for lag in range(1,11):
            x=np.asarray(means[:-lag]);y=np.asarray(means[lag:]);corr=float(np.corrcoef(x,y)[0,1]) if np.std(x)>0 and np.std(y)>0 else None
            ac.append(dict(lag=lag,n_pairs=len(x),pearson=corr))
        summary['lag1']=ac[0]['pearson']
    if values:
        summary.update({'central_'+k:v for k,v in moments(values).items()})
    return rows,summary,ac,values

def analyze(root,out):
    out.mkdir(parents=True,exist_ok=False)
    runs=list((root/'pilot-tcp').glob('native-tcp-*'));assert len(runs)==1
    summary=[];plotvalues={}
    for proto in ('tcp','custom'):
        for rate in (100,200,300,400):
            folder=runs[0]/str(rate) if proto=='tcp' else root/'custom-adapter/results/authorized-pilot'/('custom_'+str(rate))
            tx,rx,m=(native(folder,rate) if proto=='tcp' else custom(folder,rate))
            tc=Counter(tx);rc=Counter(r['key'] for r in rx);unknown=rc-tc;missing=tc-rc
            assert not unknown and len(tc)==len(tx),f'Ambiguous or unexpected identities: {folder}'
            delays=[r['delay_ms'] for r in rx];assert delays
            metrics={k:v for k,v in m.items() if k not in ('start_ns','end_ns')}
            metrics.update(sent=len(tx),received=len(rx),missing=sum(missing.values()),duplicate_rx=sum(max(0,v-1) for v in rc.values()),unexpected=sum(unknown.values()),loss_fraction=sum(missing.values())/len(tx),effective_rate_msg_s=len(tx)/m['duration_real_s'],received_rate_msg_s=len(rx)/m['duration_real_s'])
            metrics.update(counter_metrics(folder,proto))
            metrics['capture_deficit_vs_iface']=metrics['destination_iface_rx_delta']-len(rx)
            metrics.update(moments(delays));metrics['achieved_fraction_nominal']=metrics['effective_rate_msg_s']/rate
            slices,stats,ac,central=temporal(rx,m['start_ns'],m['end_ns']);metrics.update(stats)
            condition=proto+str(rate);dest=out/condition;dest.mkdir()
            save(dest/'latency-individual.csv',rx);save(dest/'slices.csv',slices);save(dest/'autocorrelation.csv',ac)
            summary.append(metrics);plotvalues[condition]=central
    save(out/'summary.csv',summary)
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    for alpha,name in [(.95,'95'),(.99,'99')]:
        fig,ax=plt.subplots(figsize=(9,5))
        for proto,color,offset in [('tcp','#245b9b',-3),('custom','#be652a',3)]:
            data=[x for x in summary if x['protocol']==proto]
            ax.errorbar([x['nominal_rate']+offset for x in data],[x['central_mean_of_means_ms'] for x in data],yerr=[x['ci'+name+'_t_half_ms'] for x in data],marker='o',capsize=4,label=proto+' ('+data[0]['implementation']+')',color=color)
        ax.set(xlabel='Taxa nominal (msg/s); taxas efetivas no CSV',ylabel='Média das 30 médias (ms)',title='Piloto: IC'+name+'% nominal t de Student; dependência temporal não corrigida')
        ax.grid(alpha=.2);ax.legend(fontsize=8);fig.tight_layout()
        for ext in ('png','svg'):fig.savefig(out/('mean-ci'+name+'.'+ext),dpi=170)
        plt.close(fig)
    for ccdf in (False,True):
        fig,ax=plt.subplots(figsize=(9,5))
        for condition,values in plotvalues.items():
            data=np.sort(values);n=len(data)
            y=(n-np.arange(1,n+1))/n if ccdf else np.arange(1,n+1)/n
            keep=y>0 if ccdf else np.ones(n,dtype=bool)
            ax.step(data[keep],y[keep],where='post',label=condition,linewidth=1.1)
        if ccdf:ax.set_yscale('log')
        ax.set(xlabel='Atraso individual central (ms)',ylabel='P(D > d)' if ccdf else 'P(D ≤ d)',title='Piloto: CCDF empírica' if ccdf else 'Piloto: ECDF empírica')
        ax.grid(alpha=.2);ax.legend(ncol=2,fontsize=8);fig.tight_layout()
        for ext in ('png','svg'):fig.savefig(out/(('ccdf' if ccdf else 'ecdf')+'.'+ext),dpi=170)
        plt.close(fig)
    import scipy
    (out/'analysis-environment.json').write_text(json.dumps(dict(numpy=np.__version__,scipy=scipy.__version__,matplotlib=matplotlib.__version__,quantile_method='linear (n-1)p',student_t_df=29,confidence_intervals='nominal, no temporal-dependence correction',observations='measured only'),indent=2))
    for r in summary:print(r['protocol'],r['nominal_rate'],'sent/rx',r['sent'],r['received'],'seconds',r['duration_real_s'],'rate',r['effective_rate_msg_s'],'mean',r['mean_ms'],'p99',r['p99_ms'])
    return summary
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();analyze(a.root,a.out)
