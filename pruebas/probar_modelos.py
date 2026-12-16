#!/usr/bin/env python3
"""Prueba los grafos de Studio contra un ComfyUI real (con o sin GPU) y revisa que las LoRAs carguen.

Uso:  ~/IA/ComfyUI/venv/bin/python pruebas/probar_modelos.py [carpeta_de_ComfyUI]
Con ComfyUI corriendo en 127.0.0.1:8188. Usa resoluciones mínimas: sirve para validar, no para juzgar calidad.
Imprime cuántas claves de cada LoRA no cargaron (0 = perfecta) y el tiempo de cada prueba.
"""
import json, os, re, sys, time
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "config/includes.chroot/opt/studio"))
import clientes, workflows  # noqa: E402

COMFY = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/IA/ComfyUI")
cfg = json.load(open(os.path.join(REPO, "config/includes.chroot/opt/studio/config.json")))
M = cfg["modelos"]
LOG = os.path.expanduser("~/Studio/comfyui.log")
c = clientes.Comfy("http://127.0.0.1:8188", COMFY, print)


def avisos():
    try:
        return len(re.findall("lora key not loaded", open(LOG).read()))
    except OSError:
        return 0


t = time.time()
ficha = c.ejecutar(workflows.imagen(M, "Character reference sheet, a red toaster with arms, full body", 1, 256, 352, 4), "/tmp/prueba-ficha")[0]
print("imagen:", round(time.time() - t), "s")
ref = c.subir(ficha)
t = time.time()
c.ejecutar(workflows.imagen(M, "The character in image 1 runs in a kitchen", 2, 256, 448, 4, [ref]), "/tmp/prueba-escena")
print("imagen con referencia:", round(time.time() - t), "s")
loras_dir = os.path.join(COMFY, "models/loras/studio")
for f in sorted(os.listdir(loras_dir)) if os.path.isdir(loras_dir) else []:
    antes = avisos()
    t = time.time()
    try:
        c.ejecutar(workflows.imagen(M, "a toaster", 1, 64, 64, 1, loras=[(f"studio/{f}", 1.0)]), "/tmp/prueba-lora")
        print(f"LoRA {f}: {avisos() - antes} claves sin cargar, {round(time.time() - t)} s")
    except clientes.ComfyError as e:
        print(f"LoRA {f}: no es de imagen o falló ({str(e)[:120]})")
c.liberar()
v = dict(cfg, resolucion_video=[160, 288], resolucion_final=[320, 576], pasos_video=2, mejorar_detalle="rapido")
t = time.time()
r = c.ejecutar(workflows.video(M, v, "the toaster runs", c.subir(ficha), 9, 5), "/tmp/prueba-video")
print("video:", len(r), "cuadros,", round(time.time() - t), "s")
