#!/usr/bin/env python3
"""Execute the original P4FlowForge functions, patched only as recorded in build/*.diff."""
import argparse,csv,importlib.util,json,sys,time,os
from decimal import Decimal
from pathlib import Path
from schema import load,scapy_field,packet_class
ROOT=Path(__file__).resolve().parent
SRC_MAC='02:00:00:00:01:02'; DST_MAC='02:00:00:00:01:01'; SRC_IP='10.0.1.2'; DST_IP='10.0.2.2'
def now_ns(): return time.time_ns() if hasattr(time,'time_ns') else int(time.time()*1e9)
def now_us32(): return (now_ns()//1000) & 0xffffffff
def stamp_ns(value,proto,reference=None):
    if proto!='custom': return int(Decimal(str(value))*1000000000)
    ref=(now_ns() if reference is None else reference)//1000
    # Unwrap microsecond counter around the nearest epoch (wrap every 71.58 minutes).
    delta=(int(value)-(ref & 0xffffffff)+2**31)%2**32-2**31
    return (ref+delta)*1000
def module(name):
    spec=importlib.util.spec_from_file_location('pff_'+name,str(ROOT/'build'/(name+'.py')))
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def send(a):
    from scapy.all import conf,sendp
    import numpy as np
    m=module('generator'); m.get_scapy_field=scapy_field; m.now_us32=now_us32
    m.SRC_MAC=SRC_MAC; m.DST_MAC=DST_MAC; m.SRC_IP=SRC_IP
    np.random.seed(a.seed); meta={'duration_s':a.duration,'rate':a.rate,'protocol':a.protocol,'seed':a.seed,'socket_mode':a.socket_mode}
    def start(t):
        meta['start_ns']=stamp_ns(t,'tcp'); meta['start_monotonic_s']=time.monotonic()
    m.record_start=start
    with (a.out/'tx.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['tx_ns','send_done_ns','frame_bytes'])
        # One persistent Scapy L2 socket: necessary to avoid per-packet socket setup.
        sock=conf.L2socket(iface='fhh1') if a.socket_mode=='persistent' else None
        try:
            def emit(packet,stamp):
                if sock is None: sendp(packet,iface='fhh1',verbose=False)
                else: sock.send(packet)
                done=now_ns(); w.writerow([stamp_ns(stamp,a.protocol,done),done,len(packet)])
            m.emit=emit
            if a.protocol=='tcp': m.generate_tcp_traffic(a.duration,a.rate,DST_IP,'fhh1',12345)
            else: m.generate_custom_traffic(a.duration,a.rate,DST_IP,'fhh1',str(ROOT/'build/custom.json'))
        finally:
            if sock is not None: sock.close()
    meta['end_ns']=now_ns(); meta['end_monotonic_s']=time.monotonic(); (a.out/'sender.json').write_text(json.dumps(meta,indent=2))

def receive(a):
    from scapy.all import AsyncSniffer
    m=module('receiver'); m.get_scapy_field=scapy_field; m.args=argparse.Namespace(port=12345)
    with (a.out/'rx.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['tx_ns','rx_ns'])
        def calculate(value):
            rx=now_ns(); tx=stamp_ns(value,a.protocol,rx);w.writerow([tx,rx]); delay=(rx-tx)/1e6
            print('Delay: %.9f ms'%delay);return delay
        m.calculate_delay=calculate
        def sniff(**kwargs):
            def started(): (a.out/'ready').touch()
            sn=AsyncSniffer(iface='fhh2',started_callback=started,**kwargs);sn.start()
            try:
                while not (a.out/'stop').exists():
                    if not sn.thread.is_alive(): sn.join(); raise RuntimeError('sniffer stopped unexpectedly')
                    time.sleep(.05)
            finally:
                if sn.running: sn.stop()
                else: sn.join()
        m.sniff=sniff
        if a.protocol=='tcp': m.listen_network('tcp',12345)
        else: m.listen_custom(str(ROOT/'build/custom.json'))

def probe(a):
    from scapy.all import Ether,IP,TCP,Raw,sniff,conf,bind_layers
    d=load(ROOT/'build/custom.json'); P=packet_class(d); bind_layers(Ether,P,type=0x1234)
    if a.role=='probe_rx':
        def ready(): (a.out/'ready').touch()
        packets=sniff(iface='fhh2',timeout=8,started_callback=ready,filter='ether proto 0x1234 or tcp port 12345')
        custom=[(int(p[P].field1),bytes(p[P])[4:12].hex(),int(p[P].timestamp)) for p in packets if p.haslayer(P)]
        tcp=[(p[IP].dst, int(p[IP].ttl), bytes(p[Raw].load).decode()) for p in packets if p.haslayer(IP) and p.haslayer(TCP) and p.haslayer(Raw)]
        result={'custom':custom,'tcp':tcp}; (a.out/'probe.json').write_text(json.dumps(result,indent=2))
        expected=b'TEST1234'.hex()
        if custom!=[(123,expected,1234567890)] or tcp!=[(DST_IP,62,'1234567890.123456')]:
            raise RuntimeError('Probe failed: '+repr(result))
    else:
        sock=conf.L2socket(iface='fhh1')
        try:
            for key in [123,124]:
                sock.send(Ether(src=SRC_MAC,dst=DST_MAC,type=0x1234)/P(field1=key,field2=b"TEST1234",timestamp=1234567890));time.sleep(.2)
            for target in [DST_IP,'10.0.2.3']:
                sock.send(Ether(src=SRC_MAC,dst=DST_MAC)/IP(src=SRC_IP,dst=target,ttl=64)/TCP(dport=12345)/Raw(load=b'1234567890.123456'));time.sleep(.2)
        finally:sock.close()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('role',choices=['send','receive','probe_rx','probe_tx']);p.add_argument('--out',type=Path,required=True);p.add_argument('--protocol',choices=['tcp','custom'],default='tcp');p.add_argument('--duration',type=int,default=60);p.add_argument('--rate',type=int,default=100);p.add_argument('--seed',type=int,default=42);p.add_argument('--socket-mode',choices=['persistent','per-packet'],default='persistent');a=p.parse_args()
    {'send':send,'receive':receive,'probe_rx':probe,'probe_tx':probe}[a.role](a)
