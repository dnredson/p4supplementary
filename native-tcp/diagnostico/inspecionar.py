import inspect, sys, scapy
from scapy.all import conf, send
import scapy.sendrecv as sr
from scapy.supersocket import SuperSocket
print(sys.version, scapy.__version__, conf.iface, conf.use_pcap)
for obj in (send, getattr(sr,'_send',None),sr.__gen_send,conf.L3socket,conf.L2listen,SuperSocket.send,SuperSocket.close,SuperSocket.recv,sr.AsyncSniffer._run):
    if obj:
        print(inspect.getfile(obj),inspect.getsourcelines(obj)[1])
        print(inspect.getsource(obj))
from scapy.sessions import DefaultSession
from scapy.arch.linux import get_last_packet_timestamp
for obj in (conf.L3socket.__base__, SuperSocket._recv_raw, get_last_packet_timestamp, DefaultSession.on_packet_received):
    print(inspect.getsource(obj))
print(conf.iface.l3socket(),conf.iface.l2listen())
