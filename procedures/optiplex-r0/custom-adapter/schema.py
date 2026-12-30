import json,re
from pathlib import Path

def load(path):
    d=json.loads(Path(path).read_text()); fs=d['campos']
    if [f['nome'] for f in fs]!=['field1','field2','timestamp']:
        raise ValueError('This adapter supports the recovered three-field schema only')
    if [f['tipo'] for f in fs]!=['IntField','StrField','IntField'] or fs[1].get('length')!=8:
        raise ValueError('Expected IntField / fixed 8-byte StrField / IntField')
    if fs[0]['default']!=123: raise ValueError('bad key')
    if len(fs[1]['default'].encode('ascii'))>8: raise ValueError('field2 too long')
    return d

def widths(d):
    return [(f['nome'], {'IntField':32,'LongField':64,'StrField':8*f.get('length',0)}[f['tipo']]) for f in d['campos']]

def scapy_field(f):
    from scapy.fields import IntField, LongField, StrFixedLenField
    name=f['nome']; default=f['default']; kind=f['tipo']
    if kind=='StrField': return StrFixedLenField(name,default.encode('ascii'),length=f['length'])
    return {'IntField':IntField,'LongField':LongField}[kind](name,default)

def packet_class(d):
    from scapy.packet import Packet
    return type('CustomPacket',(Packet,),{'name':d['nome'],'fields_desc':[scapy_field(f) for f in d['campos']]})
