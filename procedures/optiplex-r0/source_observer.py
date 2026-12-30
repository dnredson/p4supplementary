"""Read-only packet observation for a future real-duration collection; no transmission."""
import argparse,csv,struct,time
from decimal import Decimal
from pathlib import Path
from scapy.all import AsyncSniffer,Ether,IP,TCP,Raw
p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['tcp','custom'],required=True);p.add_argument('--iface',required=True);p.add_argument('--prefix',type=Path,required=True);a=p.parse_args()
with a.prefix.with_suffix('.csv').open('x',newline='') as f:
 w=csv.writer(f);w.writerow(['key','wire_tx_ns','tx_ns','header_hex'])
 def callback(packet):
  wire=int(Decimal(str(packet.time))*10**9)
  if a.protocol=='tcp':
   if not packet.haslayer(TCP) or not packet.haslayer(Raw) or packet[TCP].dport!=12345:return
   key=bytes(packet[Raw].load).decode('ascii');tx=int(Decimal(key)*10**9);header=''
  else:
   raw=bytes(packet[Ether].payload)
   if packet[Ether].type!=0x1234 or len(raw)<16:return
   _,_,stamp=struct.unpack('!I8sI',raw[:16]);reference=wire//1000
   tx=(reference+(stamp-(reference&0xffffffff)+2**31)%2**32-2**31)*1000;key=str(tx);header=raw[:16].hex()
  w.writerow([key,wire,tx,header]);f.flush()
 def ready():a.prefix.with_suffix('.ready').touch()
 capture=AsyncSniffer(iface=a.iface,filter='tcp dst port 12345' if a.protocol=='tcp' else 'ether proto 0x1234',prn=callback,store=False,started_callback=ready)
 capture.start()
 try:
  while not a.prefix.with_suffix('.stop').exists():
   if not capture.thread.is_alive():capture.join();raise RuntimeError('Source capture exited')
   time.sleep(.05)
 finally:
  if capture.running:capture.stop()
