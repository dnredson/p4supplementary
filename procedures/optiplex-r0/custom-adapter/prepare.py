"""Prepare explicit adapter from pinned P4FlowForge. Never claim original native generator."""
import ast,hashlib,json,re,difflib
from pathlib import Path
from schema import load,widths
R=Path(__file__).resolve().parent
U=R/'upstream'; B=R/'build'
B.mkdir(exist_ok=True)
EXPECTED={'generator.py': 'bdb8f4c1475c7de0c2419d082907c6b5e09ae73178d2f73875d68016e11aa0c1', 'receiver.py': '97c68c21c2ce7a3ef8e02744f8cdeef8d19d96ec95f0fa4cafe5ba86481b4d77', 'custom.json': 'fee03350d67e6feea157a60a6cb7e1d3e0e4324deeb18963d392dfa6895a7580', 'codigo_p4.p4': '4c61506cbe3581baa92cc072f9a4cd872d22ec079e7c04706ea2be9e94bbdce3', 'codigo_p4_atualizado.p4': '78e414892af61558906c59e7ced6d6ae8d5d970a1ccfbc94a12624db00ef7f61', 'codigo_p4_candidate.p4': '8d2b45badb5e36818efcdb89fdd05fc626ccc7e71bc0fafa234c5adf60ed3ea0'}
def replace_once(s,a,b):
    if s.count(a)!=1: raise ValueError('unexpected upstream text: '+a)
    return s.replace(a,b,1)
def function_patch(s,name,fn):
    node=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name==name)
    ls=s.splitlines(True); a=node.lineno-1; b=node.end_lineno
    return ''.join(ls[:a])+fn(''.join(ls[a:b]))+''.join(ls[b:])
def prepare():
    for f,h in EXPECTED.items():
        if hashlib.sha256((U/f).read_bytes()).hexdigest()!=h: raise ValueError('source mismatch: '+f)
    d=json.loads((U/'custom.json').read_text())
    d['campos'][1]['length']=8
    (B/'custom.json').write_text(json.dumps(d,indent=2)+'\n'); d=load(B/'custom.json')
    p=(U/'codigo_p4_candidate.p4').read_text()
    header='header meuProtocolo_t {\n'+''.join('    bit<%d> %s;\n'%(w,n) for n,w in widths(d))+'}'
    p,n=re.subn(r'header meuProtocolo_t\s*\{[^}]*\}',header,p); assert n==1
    # Default drops and destination guard: avoid forwarding unknown packets.
    p=p.replace('default_action = NoAction();','default_action = drop();')
    p=replace_once(p,'            ipv4_lpm.apply();\n            if (hdr.tcp.isValid()) {\n                tcp_table.apply();\n            } else if (hdr.udp.isValid()) {\n                udp_table.apply();\n            }','            if (ipv4_lpm.apply().hit) {\n                if (hdr.tcp.isValid()) { tcp_table.apply(); }\n                else if (hdr.udp.isValid()) { udp_table.apply(); }\n            }')
    # BMv2 deparser only accepts unconditional emit calls. Invalid headers are skipped.
    old_deparser = '''        packet.emit(hdr.ethernet);
        packet.emit(hdr.ipv4);
        packet.emit(hdr.meuProtocolo);
        if (hdr.tcp.isValid()) {
            packet.emit(hdr.tcp);
        } else if (hdr.udp.isValid()) {
            packet.emit(hdr.udp);
        }'''
    new_deparser = '''        packet.emit(hdr.ethernet);
        packet.emit(hdr.ipv4);
        packet.emit(hdr.tcp);
        packet.emit(hdr.udp);
        packet.emit(hdr.meuProtocolo);'''
    p=replace_once(p,old_deparser,new_deparser)
    (B/'generated.p4').write_text(p)
    g=(U/'generator.py').read_text()
    def tcp(s):
        s=replace_once(s,'IP(dst=destination_ip) / TCP(dport=port) / timestamp','Ether(src=SRC_MAC,dst=DST_MAC) / IP(src=SRC_IP,dst=destination_ip) / TCP(dport=port) / timestamp')
        s=replace_once(s,'send(packet, iface=interface, verbose=0)','emit(packet, timestamp)')
        return replace_once(s,'start_time = time.time()','start_time = time.time()\n    record_start(start_time)')
    def custom(s):
        s=replace_once(s,'start_time = time.time()','start_time = time.time()\n    record_start(start_time)')
        s=replace_once(s,"packet_fields['timestamp'] = int(current_time)","packet_fields['timestamp'] = now_us32()")
        s=replace_once(s,'print("Sending "+str(int(current_time)))','print("Sending "+str(packet_fields[\'timestamp\']))')
        s=replace_once(s,'IP(dst=destination_ip) / MeuProtocoloDinamico(**packet_fields)','Ether(src=SRC_MAC,dst=DST_MAC,type=0x1234) / MeuProtocoloDinamico(**packet_fields)')
        s=replace_once(s,'send(packet, iface=interface, verbose=1)',"emit(packet, packet_fields['timestamp'])")
        s=replace_once(s,'time.sleep(interval - (time.time() - current_time))','time.sleep(max(0, interval - (time.time() - current_time)))')
        return s
    g=function_patch(g,'generate_tcp_traffic',tcp);g=function_patch(g,'generate_custom_traffic',custom)
    (B/'generator.py').write_text(g); ast.parse(g)
    r=(U/'receiver.py').read_text()
    def rc(s):
        s=replace_once(s,'bind_layers(IP, MyProtocol)','bind_layers(Ether, MyProtocol, type=0x1234)')
        s=replace_once(s,'delay = calculate_delay(time.time() - timestamp)','delay = calculate_delay(packet[MyProtocol].timestamp)')
        s=replace_once(s,'sniff(prn=custom_handler, store=0)','sniff(filter="ether proto 0x1234", prn=custom_handler, store=0)')
        return s
    r=function_patch(r,'listen_custom',rc); (B/'receiver.py').write_text(r);ast.parse(r)
    for orig,new in [('generator.py','generator.py'),('receiver.py','receiver.py'),('codigo_p4.p4','generated.p4'),('custom.json','custom.json')]:
        (B/(orig+'.diff')).write_text(''.join(difflib.unified_diff((U/orig).read_text().splitlines(True),(B/new).read_text().splitlines(True),fromfile='upstream/'+orig,tofile='build/'+new)))
    (B/'prepared_sha256.json').write_text(json.dumps({n:hashlib.sha256((B/n).read_bytes()).hexdigest() for n in ['generator.py','receiver.py','generated.p4','custom.json']},indent=2))
    print('Prepared explicit adapter; historical SHA256 verified. See build/*.diff')
if __name__=='__main__': prepare()
