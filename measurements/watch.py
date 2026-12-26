"""Print Arc A750 power, limit, temperatures and fan speed every 10 seconds.

Read-only. Run on Windows: python watch.py <samples>
"""
import ctypes as ct,os,struct,time,sys
from pathlib import Path
mon=Path(__file__).resolve().parents[1]/"monitor"/"Amicable cooldown.py"
# Load the monitor's functions without starting it.
ns={"__file__":str(mon),"__name__":"x"}
exec(compile(mon.read_text(encoding="utf-8"),"cooldown","exec"),ns)
arc=ns["Arc"]();a=arc.api;h=ns["handles"]
dev=[v for d in h(a.zeDriverGet) for v in h(a.zeDeviceGet,d) if struct.unpack_from("II",ns["properties"](a.zeDeviceGetProperties,v,3),20)==(0x8086,0x56A1)][0]
w=h(a.zesDeviceEnumPowerDomains,dev)[0];f=h(a.zesDeviceEnumFans,dev)[0]
def e():
    x=(ct.c_uint64*2)();a.zesPowerGetEnergyCounter(w,x);return tuple(x)
p=e()
for i in range(int(sys.argv[1])):
    time.sleep(10);q=e();r=ct.c_int32();a.zesFanGetState(f,0,ct.byref(r));b=ct.create_string_buffer(64);a.zesPowerGetLimits(w,b,None,None)
    print(time.strftime("%H:%M:%S"),"W %.0f"%((q[0]-p[0])/max(1,q[1]-p[1])),"limit",struct.unpack_from("i",b,4)[0]//1000,"core/mem",arc.read(),"fan",r.value,flush=True);p=q
