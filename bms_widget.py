"""Read-only local BMS bridge. No browser credentials; one cached request per TX3."""
import asyncio
import json
import math
import os
from pathlib import Path
import re
import time
from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar

VERSION="1.0.0"
TOKEN_RE=re.compile(r"^[A-Za-z0-9._~-]{32,256}$")
ENV_RE=re.compile(r"^NVT_BMS_WIDGET_TOKEN\s*=\s*([\"']?)([A-Za-z0-9._~-]{32,256})\1\s*$")
LIMIT=65536
ENDPOINT="http://127.0.0.1:8765/api/widget/solar"
ROOT=Path(__file__).resolve().parent
MARKER="/*nvt-bms-widget-1*/"
NUMS=("soc_percent","voltage_v","current_a","power_w","capacity_ah","remaining_ah","remaining_kwh_estimate","nominal_kwh_estimate")
PACK_NUMS=("soc_percent","voltage_v","current_a","power_w","capacity_ah","remaining_ah","temperature_c","cell_delta_mv","bms_uptime_s","age_seconds")

def token_from(text):
    lines=[s.strip() for s in text.splitlines() if s.strip() and not s.lstrip().startswith("#")]
    if len(lines)!=1 or not ENV_RE.fullmatch(lines[0]):raise ValueError("Token BMS không đúng định dạng")
    return ENV_RE.fullmatch(lines[0])[2]

def credential():
    return token_from((Path(os.environ["CREDENTIALS_DIRECTORY"])/"nvt-bms-widget").read_text(encoding="utf-8"))

def number(v):
    return v if type(v) in (int,float) and math.isfinite(v) and abs(v)<=1e10 else None

def state_error(message):
    return {"status":"unavailable","warning":message,"packs":[],"expected_packs":0,"online_packs":0,"partial":True}

def sanitize(data):
    # Reconstruct only the allowlisted fields; don't forward credentials/headers.
    if not isinstance(data,dict) or data.get("schema_version")!=1:raise ValueError("BMS schema")
    status=data.get("status")
    if status not in ("online","offline","partial","unconfigured"):raise ValueError("BMS status")
    packs=data.get("packs")
    if not isinstance(packs,list) or len(packs)>64:raise ValueError("BMS packs")
    out={"status":status,"warning":str(data.get("warning") or "")[:180],"packs":[],"partial":bool(data.get("partial"))}
    seen=set()
    for p in packs:
        if not isinstance(p,dict) or not isinstance(p.get("id"),str) or not p["id"] or len(p["id"])>64 or p["id"] in seen:raise ValueError("BMS pack")
        seen.add(p["id"])
        row={"id":p["id"],"name":str(p.get("name") or "Pack")[:64],"online":p.get("online") is True}
        row.update({k:number(p.get(k)) if row["online"] else None for k in PACK_NUMS})
        if row["online"] and (row["soc_percent"] is None or not 0<=row["soc_percent"]<=100 or row["age_seconds"] is None or not 0<=row["age_seconds"]<15):
            row.update(online=False,**{k:None for k in PACK_NUMS})
        out["packs"].append(row)
    out["online_packs"]=sum(p["online"] for p in out["packs"])
    out["expected_packs"]=len(out["packs"])
    complete=bool(packs) and out["online_packs"]==len(packs) and not out["partial"] and status=="online"
    out.update({k:number(data.get(k)) if complete else None for k in NUMS})
    if not complete:
        out["status"]="offline" if not out["online_packs"] else "partial" if out["online_packs"]<len(packs) else "unconfigured"
        if not out["warning"]:out["warning"]="Chưa đủ dữ liệu tổng hợp" if out["status"]!="offline" else "BMS chưa có dữ liệu"
    if out["soc_percent"] is not None and not 0<=out["soc_percent"]<=100:out["soc_percent"]=None
    return out

class Bridge:
    def __init__(self):
        self.lock=asyncio.Lock()
        self.state=state_error("Chờ dữ liệu BMS")
        self.next_at=0
    async def read(self):
        try:token=credential()
        except (OSError,KeyError,ValueError):return state_error("Chưa cấu hình kết nối BMS")
        try:
            async with ClientSession(timeout=ClientTimeout(total=2.5),cookie_jar=DummyCookieJar(),trust_env=False) as client:
                async with client.get(ENDPOINT,headers={"Authorization":"Bearer "+token},allow_redirects=False) as r:
                    if r.status!=200:return state_error("BMS Monitor chưa sẵn sàng")
                    raw=bytearray()
                    async for chunk in r.content.iter_chunked(4096):
                        raw.extend(chunk)
                        if len(raw)>LIMIT:raise ValueError("BMS response too large")
                    return sanitize(json.loads(raw))
        except (ClientError,asyncio.TimeoutError,OSError,ValueError,TypeError):return state_error("Mất kết nối BMS Monitor")
    async def snapshot(self):
        async with self.lock:
            if time.monotonic()>=self.next_at:
                self.state=await self.read()
                self.next_at=time.monotonic()+(2 if self.state["status"]=="unavailable" else .9)
            return self.state

def decorate(html):
    if MARKER in html:return html
    if html.count("var names21={")!=1 or html.count("function update21(){")!=1 or "</style>" not in html:raise ValueError("Không tìm thấy thư viện widget NVT")
    start_names=html.index("var names21={")
    end_names=html.index("};",start_names)
    html=html[:end_names]+("" if html[:end_names].rstrip().endswith(",") else ",")+"bms:'BMS · Pin lưu trữ'"+html[end_names:]
    start=html.index("function update21(){")
    key="var e=widget21(t,i),k=t.kind;if(!e)return;"
    pos=html.find(key,start)
    if pos<0 or pos-start>500:raise ValueError("Không tìm thấy điểm cập nhật widget NVT")
    html=html[:pos]+html[pos:].replace(key,key+"\n  if(k==='bms')bmsDraw(e);",1)
    style=(ROOT/"bms_widget.css").read_text(encoding="utf-8")
    script=(ROOT/"bms_widget.js").read_text(encoding="utf-8")
    html=html.replace("</style>",style+"\n</style>",1)
    return html.replace("function update21(){",MARKER+"\n"+script+"\nfunction update21(){",1)
