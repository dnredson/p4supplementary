"""Record Custom fields after the existing receiver callback, without changing it."""
import argparse,csv,sys,struct
from pathlib import Path
import scapy.all as scapy
sys.path.insert(0,'/experiment')
import endpoint
p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args()
original=scapy.AsyncSniffer
with (a.out/'integrity.csv').open('x',newline='') as f:
 w=csv.writer(f);w.writerow(['field1','field2_hex','timestamp_u32','header_hex','frame_bytes','integrity_ok'])
 def observe(*args,**kwargs):
  callback=kwargs['prn']
  def wrapped(packet):
   result=callback(packet)
   if packet.haslayer(scapy.Ether) and packet[scapy.Ether].type==0x1234:
    raw=bytes(packet[scapy.Ether].payload)
    if len(raw)<16:w.writerow(['','','',raw.hex(),len(packet),False])
    else:
     key,field2,stamp=struct.unpack('!I8sI',raw[:16]);w.writerow([key,field2.hex(),stamp,raw[:16].hex(),len(packet),key==123 and field2==b'\0'*8])
    f.flush()
   return result
  kwargs['prn']=wrapped
  return original(*args,**kwargs)
 scapy.AsyncSniffer=observe
 endpoint.receive(argparse.Namespace(out=a.out,protocol='custom'))
