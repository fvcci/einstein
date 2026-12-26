"""Report the Arc A750 power limit, its allowed range and its temperature limit.

Read-only. Run on Windows: python arc_power.py <output file>
"""
import ctypes as ct,sys,struct,os
from ctypes import byref,c_uint32,c_uint8,c_bool,c_int32,c_double,c_void_p,c_uint64
out=open(sys.argv[1],"w",encoding="utf-8",buffering=1)
def P(*a):print(*a,file=out)
P("elevated",ct.windll.shell32.IsUserAnAdmin())
os.environ["ZES_ENABLE_SYSMAN"]="1"
# --- Level Zero sysman
z=ct.WinDLL(r"C:\Windows\System32\ze_loader.dll")
def lst(fn,*a):
    n=c_uint32();r=fn(*a,byref(n),None)
    if r or not n.value:return []
    v=(c_void_p*n.value)();fn(*a,byref(n),v);return [c_void_p(x) for x in v if x]
def limits(w):
    s,u,k=(ct.create_string_buffer(64) for _ in range(3));r=z.zesPowerGetLimits(w,s,u,k)
    return hex(r&0xffffffff),struct.unpack_from("B3xii",s),struct.unpack_from("B3xi",u),struct.unpack_from("ii",k)
z.zeInit(1);doms=[]
for d in lst(z.zeDriverGet):
    for v in lst(z.zeDeviceGet,d):
        b=ct.create_string_buffer(2048);c_uint32.from_buffer(b).value=3;z.zeDeviceGetProperties(v,b)
        if struct.unpack_from("II",b,20)==(0x8086,0x56A1):doms+=lst(z.zesDeviceEnumPowerDomains,v)
P("sysman domains",len(doms))
for w in doms:
    b=ct.create_string_buffer(2048);c_uint32.from_buffer(b).value=0xd;r=z.zesPowerGetProperties(w,b)
    P(" props",hex(r&0xffffffff),"canControl",b.raw[24],"def/min/max",struct.unpack_from("iii",b,28),"limits",limits(w))
# --- IGCL, read-only
try:
    c=ct.WinDLL(r"C:\Windows\System32\ControlLib.dll")
    class Init(ct.Structure):_fields_=[("Size",c_uint32),("Version",c_uint8),("App",c_uint32),("flags",c_uint32),("Sup",c_uint32),("uid",c_uint8*16)]
    class Ctl(ct.Structure):_fields_=[("ok",c_bool),("rel",c_bool),("ref",c_bool),("units",c_uint32),("min",c_double),("max",c_double),("step",c_double),("default",c_double),("reference",c_double)]
    class OC(ct.Structure):_fields_=[("Size",c_uint32),("Version",c_uint8),("ok",c_bool)]+[(n,Ctl) for n in "gf gv vf vv power temp vs vfv vff".split()]
    class PP(ct.Structure):_fields_=[("Size",c_uint32),("Version",c_uint8),("can",c_bool),("d",c_int32),("lo",c_int32),("hi",c_int32)]
    i=Init(ct.sizeof(Init),0,0x10001,1,0);api=c_void_p();P("ctlInit",hex(c.ctlInit(byref(i),byref(api))&0xffffffff),hex(i.Sup))
    for a in lst(c.ctlEnumerateDevices,api):
        o=OC();o.Size=ct.sizeof(OC);r=c.ctlOverclockGetProperties(a,byref(o))
        cur=c_double(-1);r2=c.ctlOverclockPowerLimitGet(a,byref(cur));t=c_double(-1);c.ctlOverclockTemperatureLimitGet(a,byref(t))
        P("adapter oc",hex(r&0xffffffff),"supported",o.ok)
        for n in("power","temp"):
            q=getattr(o,n);P("  ",n,"ok",q.ok,"units",q.units,"min",q.min,"max",q.max,"step",q.step,"default",q.default)
        P("   current power",hex(r2&0xffffffff),cur.value,"temp",t.value)
        for w in lst(c.ctlEnumPowerDomains,a):
            p=PP();p.Size=ct.sizeof(PP);r=c.ctlPowerGetProperties(w,byref(p));P("   domain",hex(r&0xffffffff),"can",p.can,"def/min/max",p.d,p.lo,p.hi)
except Exception as e:P("igcl error",repr(e))
P("done")
