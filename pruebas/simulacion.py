#!/usr/bin/env python3
"""Simulación completa de Studio SIN GPU ni modelos: el director y ComfyUI se reemplazan por respuestas
falsas, pero las voces (Kokoro), la edición (ffmpeg), las órdenes, la cancelación y la web son reales.

Uso (con el venv de Studio, que tiene Kokoro):
    ~/Studio/.venv/bin/python pruebas/simulacion.py
Crea todo en /tmp/simulacion-studio y no toca tu ~/Studio.
"""
import sys, os, json, random, shutil, subprocess, threading, time, glob
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUDIO = os.path.join(REPO, "config/includes.chroot/opt/studio")
os.environ["HOME"] = "/tmp/simulacion-studio"; shutil.rmtree(os.environ["HOME"], ignore_errors=True)
os.makedirs(os.environ["HOME"] + "/IA/ComfyUI/models/loras")
ESCENA = "/tmp/simulacion-escena.png"
subprocess.run(["ffmpeg","-loglevel","error","-y","-f","lavfi","-i","testsrc2=s=704x1280","-frames:v","1",ESCENA],check=True)
if os.environ.get("ACTOR_PY"):   # para probar el actor de voz: ruta a un python con chatterbox
    os.makedirs(os.environ["HOME"] + "/Studio/.venv-voz/bin")
    envoltorio = os.environ["HOME"] + "/Studio/.venv-voz/bin/python"
    open(envoltorio, "w").write(f'#!/bin/sh\nexec {os.environ["ACTOR_PY"]} "$@"\n'); os.chmod(envoltorio, 0o755)
sys.path.insert(0, STUDIO)
import studio, clientes, director, loras
random.seed(3)
# LoRAs falsas: un estilo y un efecto de video
open("/tmp/simulacion-falsa.safetensors","wb").write(b"x")
cat=json.load(open(os.path.join(STUDIO, "catalogo_loras.json")))
for lid in ["pixel-art","aplastar"]:
    i=dict(cat[lid]); i["local"]="/tmp/simulacion-falsa.safetensors"; i["archivo"]=i["archivo"]; loras.instalar(lid,i)
llamadas=[]
def fake_json(self, sistema, usuario, esquema, imagenes=(), temperatura=0.9, intentos=3):
    req=esquema["required"]; llamadas.append((req[0], json.dumps(esquema)))
    if "ideas" in req: return {"ideas":[{"titulo":f"Idea {i}","premisa":"p","gancho":"g","puntaje_gancho":i} for i in range(5)]}
    if "personajes" in req: return {"titulo":"La Tostadora Rebelde","sinopsis":"Una tostadora quiere ser chef.","genero":"comedia",
        "prompt_portada":"poster","personajes":[{"id":"tosty","nombre":"Tosty","descripcion_visual":"red toaster","personalidad":"terca","voz_genero":"femenina","voz_edad":"joven","voz_estilo":"chillona"},
        {"id":"licu","nombre":"Licu","descripcion_visual":"blender","personalidad":"celoso","voz_genero":"masculina","voz_edad":"mayor","voz_estilo":"grave"}],
        "capitulos":[{"numero":i,"idea":f"idea {i}"} for i in range(1,4)]}
    if "tomas" in req: return {"titulo":"El gran incendio","descripcion":"Tosty quema la cocina.","resumen":"Tosty quemó todo.","cartel_lugar":"La Cocina Real",
        "tomas":[{"personajes":["tosty","licu"],"lugar":"kitchen","plano":"plano medio","imagen":"a toaster","movimiento":"jumps","intensidad":inten,"efecto":ef,
                  "dialogo":dl} for inten,dl,ef in [(3,[{"personaje":"tosty","texto":"(susurro) Hoy cocino yo, y nadie me lo va a impedir.","emocion":"orgulloso"}],"ninguno"),(5,[{"personaje":"licu","texto":"Licu: ¡Quemaste toda la cocina, otra vez!","emocion":"gritando"}],"aplastar"),(4,[{"personaje":"licu","texto":"¡Fuera de aquí ahora mismo!","emocion":"enojado"}],"inventado")]]}
    if "nota" in req: return {"nota":8,"problemas":""}
clientes.Ollama.json=fake_json; clientes.Ollama.asegurar=lambda self: None
grafos=[]
def fake_ejecutar(self, grafo, destino, timeout=0):
    grafos.append(grafo)
    for k in range(4):
        time.sleep(0.15); self.al_progreso(k+1,4)
        if self.cancelar(): raise clientes.Cancelado()
    os.makedirs(destino,exist_ok=True)
    clase={n["class_type"] for n in grafo.values()}
    if "Wan22ImageToVideoLatent" in clase:
        n=grafo["9"]["inputs"]["length"]
        subprocess.run(["ffmpeg","-loglevel","error","-y","-loop","1","-i",ESCENA,"-vf","scale=704:1280","-frames:v",str(n),os.path.join(destino,"%05d.png")],check=True)
    else:
        subprocess.run(["ffmpeg","-loglevel","error","-y","-f","lavfi","-i","color=c=orange:s=720x1280","-frames:v","1",os.path.join(destino,"00000.png")],check=True)
    return sorted(os.path.join(destino,f) for f in os.listdir(destino))
clientes.Comfy.ejecutar=fake_ejecutar; clientes.Comfy.asegurar=lambda self: None; clientes.Comfy.liberar=lambda self: None
clientes.Comfy.subir=lambda self, r: os.path.basename(r)
cfg=studio.cargar_config(); cfg["estilo_fijo"]="lora:pixel-art"
st=studio.Studio(cfg)
st.ciclo(uno=True)
s=json.load(open(glob_s:=glob.glob("/tmp/simulacion-studio/Studio/series/*/serie.json")[0]))
print("visual:", s["visual"]["nombre"], s["visual"]["imagen"], s["visual"]["prompt"][:50])
img_loras=[n["inputs"]["lora_name"] for g in grafos for n in g.values() if n["class_type"]=="LoraLoaderModelOnly" and "Wan22ImageToVideoLatent" not in {x["class_type"] for x in g.values()}]
vid_loras=[(n["inputs"]["lora_name"], g["6"]["inputs"]["text"][:30]) for g in grafos for n in g.values() if n["class_type"]=="LoraLoaderModelOnly" and "Wan22ImageToVideoLatent" in {x["class_type"] for x in g.values()}]
print("loras imagen:", len(img_loras), set(img_loras)); print("loras video:", vid_loras)
print("esquema capitulo tiene efecto:", any('"efecto"' in e for r,e in llamadas if r=="titulo" and "tomas" in e))
c=json.load(open(os.path.dirname(glob_s)+"/cap01/capitulo.json")); print("efectos:", [t["efecto"] for t in c["tomas"]])
print("progreso:", json.load(open("/tmp/simulacion-studio/Studio/progreso.json")))
# --- órdenes: rehacer tomas y reeditar
carpeta=os.path.basename(os.path.dirname(glob_s))
import web
od="/tmp/simulacion-studio/Studio/ordenes"
json.dump({"tipo":"rehacer_tomas","carpeta":carpeta,"numero":1,"tomas":[1],"imagen":True},open(od+"/1.json","w"))
json.dump({"tipo":"reeditar","carpeta":carpeta,"numero":1},open(od+"/2.json","w"))
n0=len(grafos)
# ejecutar el ciclo en hilo y cancelar el capítulo 2 a mitad
def correr():
    try: st.ciclo()
    except SystemExit: pass
th=threading.Thread(target=correr,daemon=True); th.start()
for _ in range(400):
    p=json.load(open("/tmp/simulacion-studio/Studio/progreso.json"))
    if p.get("numero")==2 and p.get("etapa")=="video": break
    time.sleep(0.2)
print("grafos tras órdenes:", len(grafos)-n0, "| progreso cap2:", p.get("etapa"), p.get("porcentaje"), p.get("detalle"), p.get("paso"))
json.dump({"tipo":"cancelar"},open(od+"/3.json","w"))
time.sleep(4)
print("log:", open("/tmp/simulacion-studio/Studio/studio.log").read().splitlines()[-6:])
print("cap02 existe?", os.path.exists(os.path.dirname(glob_s)+"/cap02"))
c=json.load(open(os.path.dirname(glob_s)+"/cap01/capitulo.json")); print("cap1 version", c["version"], c["estado"])
cat_=web.catalogo("/tmp/simulacion-studio/Studio"); print("web:", cat_["progreso"].get("trabajo"), cat_["series"][0]["estilo"], [ (x["numero"],x["estado"]) for x in cat_["series"][0]["capitulos"]])
print("tomas api:", web.tomas("/tmp/simulacion-studio/Studio", carpeta, 1)[1])
