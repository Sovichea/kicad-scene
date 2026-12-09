"""Generate a control SES by replaying existing DSN wiring. NOT an autorouter."""
import collections,json,re,sys
from decimal import Decimal
from pathlib import Path
from kicad_scene.sexpr import parse,child,child_all,values,value,tag

def ser(x):
    if isinstance(x,list): return '('+' '.join(map(ser,x))+')'
    return x if re.fullmatch(r'[A-Za-z0-9_.:+/\-]+',x) else json.dumps(x,ensure_ascii=False)

def scale(x): return str(int(Decimal(x)*10))

def replay(src,dest,base):
    d=parse(src.read_text().replace('(string_quote ")','(string_quote "\\\"")'))
    assert values(d,'resolution')==['um','10'] and value(d,'unit')=='um'
    nets=collections.defaultdict(list); used=set()
    for n in child(d,'wiring')[1:]:
        net=value(n,'net')
        if tag(n)=='wire':
            p=child(n,'path'); assert p and len(p)>=7
            nets[net].append(['wire',['path',p[1],*map(scale,p[2:])]])
        elif tag(n)=='via':
            used.add(n[1]); nets[net].append(['via',n[1],scale(n[2]),scale(n[3])])
        else: raise ValueError(tag(n))
    stacks=[]
    for n in child_all(child(d,'library'),'padstack'):
        if n[1] not in used: continue
        ps=['padstack',n[1]]
        for s in child_all(n,'shape'):
            c=s[1]; assert c[0]=='circle'
            ps.append(['shape',['circle',c[1],scale(c[2]),*map(scale,c[3:])]])
        ps.append(['attach','off']); stacks.append(ps)
    out=['session',dest.name,['base_design',base],['routes',['resolution','um','10'],['library_out',*stacks],['network_out',*(['net',n,*v] for n,v in nets.items())]]]
    dest.write_text(ser(out)+'\n')
    print('replay nets:',len(nets),'wires/vias:',sum(map(len,nets.values())))
if __name__=='__main__': replay(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
