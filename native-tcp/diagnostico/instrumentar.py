"""Generate separate probes. No modification to installed modules or pilot files."""
from pathlib import Path
import ast

def replace_once(s, old, new):
    assert s.count(old) == 1, old
    return s.replace(old, new)

hooks = """
    from time import perf_counter_ns as clock
    timings = []
    parts = {}
    cls = conf.iface.l3socket()
    def wrap(method):
        original = getattr(cls, method)
        def timed(self, *a, **kw):
            active = method != 'close' or not self.closed
            before = clock()
            result = original(self, *a, **kw)
            if active:
                parts.setdefault(method, []).append(clock()-before)
            return result
        setattr(cls, method, timed)
    for method in ('__init__','send','close'):
        wrap(method)
    run_start = clock()
"""
s = Path('../original/generator.py').read_text()
a = s.index('def generate_tcp_traffic(')
b = s.index('    print("Finalizado',a)
body = s[a:b]
body = replace_once(body,'    messages_per_second_array =',hooks+'    messages_per_second_array =')
body = replace_once(body,'            timestamp = str(time.time())','''            parts.clear()
            t0 = clock()
            timestamp = str(time.time())''')
body = replace_once(body,'            packet =','            t1 = clock()\n            packet =')
line = '            send(packet, iface=interface, verbose=0)'
body = replace_once(body,line,'''            t2 = clock()
'''+line+'''
            t3 = clock()
            assert [len(parts[k]) for k in ('__init__','send','close')] == [1,1,1], parts
            timings.append((timestamp, t1-t0, t2-t1, t3-t2, parts['__init__'][0], parts['send'][0], parts['close'][0]))''')
body += '''
    elapsed = clock()-run_start
    import csv
    with open('/tmp/ntcp-probe.csv','x') as f:
        w = csv.writer(f)
        w.writerow(('tx_s','pre_ns','build_ns','send_ns','init_ns','l3send_ns','close_ns'))
        w.writerows(timings)
    with open('/tmp/ntcp-elapsed.ns','x') as f:
        print(elapsed,file=f)
'''
gen = s[:a]+body+s[b:]
rx = Path('../receiver_tcp.py').read_text()
rx = replace_once(rx,'def handle_packet(packet):','''def handle_packet(packet):
    global callback, capture
    callback = time.time()
    capture = packet.time''')
rx = replace_once(rx,'print(f"{tx_timestamp},{rx_timestamp},{delay_ms}")','print(f"{tx_timestamp},{rx_timestamp},{delay_ms},{capture},{callback}")')
for name,src in [('probe_tx.py',gen),('probe_rx.py',rx)]:
    ast.parse(src)
    with open(name,'x') as f:
        f.write(src)
