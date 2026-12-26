"""3D Analysis review API. Only serve bundled assets and bounded parametric models."""
import argparse
import json
import math
import threading
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from vtk_view import render
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from analyze import solve

ROOT = Path(__file__).resolve().parent
ASSETS = {"/example": ("example.html","text/html"), "/example.js": ("example.js","text/javascript"), "/example.json": ("example.json","application/json"), "/tools.js": ("tools.js", "text/javascript"), "/viewer.js": ("viewer.js", "text/javascript"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
for asset in ("three.min.js","realtime.js","plotly.min.js","charts.js","three.LICENSE","plotly.LICENSE"):
    ASSETS["/"+asset]=(asset,"text/javascript" if asset.endswith(".js") else "text/plain")
LOCK = threading.Lock()
BOUNDS = dict(X=(1, 12), Z=(1, 12), height=(.001, 10), thickness=(.006, 3),
              ks=(100, 1e7), mesh=(.2, 2), FY=(-100000, 100000),
              FX=(-10000, 10000), MZ=(-10000, 10000), allowable=(.01, 10000))


RENDER = ThreadPoolExecutor(max_workers=1)


@lru_cache(maxsize=4)
def analyze(payload):
    data = model(json.loads(payload))
    return data, solve(data, "Service")


def model(params):
    if not isinstance(params, dict):
        raise ValueError("Invalid parameters")
    params=params.copy()
    lower=params.pop("minMesh",.2)
    if (type(lower) not in (float,int) or type(params.get("mesh")) not in (float,int)
            or not .2 <= lower <= params["mesh"]):
        raise ValueError("최소 목표 크기는 0.2 m 이상, 목표 요소 크기 이하여야 합니다.")
    if params.get("layout")=="mixed":
        from mixed import build_example
        return build_example(params)
    params = params.copy()
    settings={k:params.pop(k) for k in ("ties","links","tieWidth","tieDepth","tieOffset") if k in params}
    levels={k:params.pop(k) for k in ("ground","tog","soilHeight","water","grout","gammaC","gammaS","gammaG","weight","showLevels","showWater") if k in params}
    opts={k:params.pop(k) for k in ("footprint","inner","boundary","pedestal","pw","pd","profile") if k in params}
    material = params.pop("material","default")
    if material not in ("default","steel","concrete"):
        raise ValueError("Invalid material")
    spring = params.pop("spring", "compression")
    anchor = params.pop("anchor", 0)
    connection = params.pop("connection", "point")
    if spring not in ("both","compression","tension") or connection not in ("point","H"):
        raise ValueError("Invalid support or connection")
    if type(anchor) not in (float,int) or not 0 <= anchor <= 1e8:
        raise ValueError("앵커 강성 범위 0 ~ 1e8 kN/m")
    if not isinstance(params, dict) or set(params) != set(BOUNDS) | {"layout"}:
        raise ValueError("입력 필드를 확인하세요.")
    for key, (lo, hi) in BOUNDS.items():
        value = params[key]
        if type(value) not in (float, int) or not lo <= value <= hi:
            raise ValueError(f"{key} 허용 범위 {lo} ~ {hi}")
    if params["layout"] not in ("single", "frame"):
        raise ValueError("기둥 배치 오류")
    single = params["layout"] == "single"
    step = 2 if single else 4
    if math.prod(step * math.ceil(params[k] / params["mesh"] / step)
                 for k in ("X", "Z")) > 576:
        raise ValueError("검증판은 최대 576개 판을 지원합니다. 요소 크기를 늘리세요.")
    path = "references/02_uplift.json" if single else "example.json"
    data = json.loads((ROOT / path).read_text(encoding="utf8"))
    data["mat"].update({k: params[k] for k in ("X", "Z", "thickness", "mesh", "ks")})
    if material=="steel":
        data["mat"].update(E=200000000,nu=.3)
    elif params["thickness"]<.1:
        raise ValueError("기본 판 두께는 0.1 m 이상입니다.")
    elif material=="concrete":
        data["mat"].update(E=30000000,nu=.2)
    loads = []
    for name, (x, y, z) in data["nodes"].items():
        data["nodes"][name] = [x * params["X"]/4, params["height"] if y else 0, z * params["Z"]/4]
        if y:
            loads.extend([name, k, params[k]] for k in ("FY", "FX", "MZ") if params[k])
    data.update(loads={"D": loads}, combinations={"Service": {"D": 1}},
                limits={"Service": {"bearing_kPa": params["allowable"]}})
    data["foundation_options"] = dict(spring=spring,anchor=anchor)
    if connection=="H":
        if not single:
            raise ValueError("H 연결 검증은 단일 기둥 모델에서 선택하세요.")
        # I column with 300 x 420 mm envelope, 20 mm flanges and 12 mm web.
        b,h,tf,tw=.3,.42,.02,.012
        hw=h-2*tf
        data["frame"].update(A=2*b*tf+tw*hw,
            Iy=(b*h**3-(b-tw)*hw**3)/12,
            Iz=(2*tf*b**3+hw*tw**3)/12,
            J=(2*b*tf**3+hw*tw**3)/3)
        # Explicit beam grillage on mesh lines, dimensions in m.
        x,z = params["X"]/2, params["Z"]/2
        for end,dz in (("a",-.2),("b",.2)):
            names = []
            for j,dx in enumerate((-.15,0,.15)):
                key = end+str(j)
                data["nodes"][key] = [x+dx,0,z+dz]
                names.append(key)
            for j in (0,1):
                data["members"][f"Flange{end}{j}"] = names[j:j+2]
            data["members"]["Web"+end] = ["i",names[1]]
    from shapes import configure
    configure(data,opts,connection)
    from shapes import elevations
    elevations(data,levels)
    from shapes import tie_girders
    tie_girders(data,settings)
    return data


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        asset = ASSETS.get(self.path.split("?")[0])
        if not asset:
            return self.send_error(404)
        name, mime = asset
        self.send(200, (ROOT / "web" / name).read_bytes(), mime)

    def do_POST(self):
        if self.path not in ("/api/v1/analyze","/api/v1/view"):
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 24576:
                return self.send_error(413)
            body = json.loads(self.rfile.read(size))
            if self.path.endswith("/view"):
                mode = body["mode"]
                if mode=="scene":
                    from shapes import drawing
                    data=model(body["params"])
                    scene=drawing(data,{})
                    nodes=data["nodes"]
                    if data["foundation_options"]["anchor"]:
                        x,z=data["mat"]["X"],data["mat"]["Z"]
                        dx,dz=x,z
                        if data["shape"]["type"]=="ring":
                            dx=dz=(x+data["shape"]["inner"])/math.sqrt(2)
                        scene["anchors"]=[[x/2+i*dx,z/2+j*dz] for i in (-.25,.25) for j in (-.25,.25)]
                    scene["frame"]=[[nodes[a],nodes[b]] for key,(a,b) in data["members"].items()
                                    if nodes[a][1]==nodes[b][1]>0 and not key.startswith("TG")]
                    return self.send(200,scene)
                if mode in ("plan","section"):
                    from shapes import drawing
                    return self.send(200,drawing(model(body["params"]),body))
                if mode=="layout":
                    data=model(body["params"])
                    opts=data["foundation_options"]
                    from mesh import outline
                    return self.send(200,dict(posts=opts["posts"],girders=opts["girders"],levels=opts["levels"],
                        loop=list(outline(data["mat"],data["shape"]).exterior.coords)))
                if mode=="geometry":
                    data, result = model(body["params"]), None
                elif mode=="pm":
                    data, result = None,None
                elif mode=="pressure":
                    with LOCK:
                        data,result = analyze(json.dumps(body["params"],sort_keys=True))
                else:
                    raise ValueError("Unknown view")
                image = RENDER.submit(render,data,result,body).result()
                return self.send(200,image)
            with LOCK:
                data,result = analyze(json.dumps(body,sort_keys=True))
            self.send(200, {"model": data, "result": result})
        except Exception as exc:
            self.send(422, {"error": str(exc)[:240]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    if args.open:
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{args.port}/")
    server.serve_forever()
