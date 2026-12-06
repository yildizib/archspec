"""Generate local/authorized environment performance tests; never execute them."""
import json
from ...core import SpecError, canonical

def generate(m,c):
    workloads=c.get("targets",{})
    out={}; report={}
    for key,q in sorted(m["quality"].items()):
        metric=q["metric"]; t=workloads.get(q["target"])
        if metric not in {"P95_LATENCY_MS","ERROR_RATE_PCT"} or not t:
            report[key]={"status":"NOT_RUN","reason":"unsupported metric or missing target configuration"}; continue
        if not isinstance(t,dict): raise SpecError("target config must be a table")
        base=t.get("base_url",c.get("base_url","http://localhost:8080"))
        path=t.get("path"); method=t.get("method","GET")
        if not isinstance(base,str) or not base.startswith(("http://","https://")) or not isinstance(path,str) or not path.startswith("/") or path.startswith("//") or method not in {"GET","POST","PUT","PATCH","DELETE","HEAD"}:
            raise SpecError(f"{key}: invalid HTTP target config")
        vus=t.get("vus"); duration=t.get("duration_seconds"); statuses=t.get("expected_statuses",[200])
        if type(vus)!=int or vus<1 or type(duration)!=int or duration<1 or not isinstance(statuses,list) or not statuses or any(type(s)!=int or not 100<=s<=599 for s in statuses):
            raise SpecError(f"{key}: specify positive vus/duration_seconds and HTTP expected_statuses")
        if method not in {"GET","HEAD"} and "body" not in t: raise SpecError(f"{key}: specify explicit body for non-GET/HEAD")
        op="==" if q["op"]=="=" else q["op"]
        threshold=q["threshold"] if metric=="P95_LATENCY_MS" else q["threshold"]/100
        expr=f'{"p(95)" if metric=="P95_LATENCY_MS" else "rate"}{op}{threshold:g}'
        opts={"vus":vus,"duration":f"{duration}s","thresholds":{("http_req_duration" if metric=="P95_LATENCY_MS" else "http_req_failed"):[expr]}}
        body=json.dumps(t.get("body"),ensure_ascii=False,allow_nan=False) if "body" in t else None
        # body is serialized once here; the JS literal contains the resulting JSON string.
        code='import http from "k6/http";\n'
        code+=f'export const options = {json.dumps(opts,indent=2)};\n'
        code+=f'http.setResponseCallback(http.expectedStatuses(...{json.dumps(statuses)}));\n'
        code+=f'const base = __ENV.BASE_URL || {json.dumps(base)};\n'
        code+='export default function () {\n'
        code+=f'  http.request({json.dumps(method)}, base.replace(/\\/$/, "") + {json.dumps(path)}, {json.dumps(body)}, {{headers: {{"Content-Type": "application/json"}}}});\n'
        code+='}\n'
        out[f"{key}.js"]=code
        report[key]={"status":"NOT_RUN","artifact":f"{key}.js","reason":"generated only; execute in authorized test environment"}
    out["generation-report.json"]=canonical(report)
    return out
