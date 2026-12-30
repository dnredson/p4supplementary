"""Validation only: no persistent transmit socket."""
import csv,sys,time
from pathlib import Path
from scapy.all import Ether,IP,TCP,Raw,sendp
sys.path.insert(0,'/experiment')
from schema import load,packet_class
from endpoint import SRC_MAC,DST_MAC,SRC_IP,DST_IP
out=Path(sys.argv[1]);P=packet_class(load('/experiment/build/custom.json'))
with (out/'probe-transmitted.csv').open('x',newline='') as f:
 w=csv.writer(f);w.writerow(['case','frame_hex','started_ns','finished_ns']);cases=[]
 for key in [123,124]:cases.append(('custom_'+str(key),Ether(src=SRC_MAC,dst=DST_MAC,type=0x1234)/P(field1=key,field2=b'TEST1234',timestamp=1234567890)))
 for target in [DST_IP,'10.0.2.3']:cases.append(('tcp_'+target,Ether(src=SRC_MAC,dst=DST_MAC)/IP(src=SRC_IP,dst=target,ttl=64)/TCP(dport=12345)/Raw(load=b'1234567890.123456')))
 for case,packet in cases:
  start=time.time_ns();sendp(packet,iface='fhh1',verbose=False);end=time.time_ns();w.writerow([case,bytes(packet).hex(),start,end]);f.flush();time.sleep(.2)
