"""Parche para ComfyUI-GGUF: descomprime la tabla de palabras del codificador de texto (umt5, ~1000 M
de valores) por partes. Sin esto, al cargarla se ocupan ~9 GB de RAM de golpe y con 8 GB el sistema
mata a ComfyUI. Se puede aplicar varias veces sin problema.  Uso: python parche_gguf.py <ComfyUI-GGUF>"""
import os, sys

MARCA = "# parche-liteai"
FUNCION = f'''
{MARCA}
def _deq_por_partes(t, filas=8192):
    import torch
    from .dequant import dequantize, TORCH_COMPATIBLE_QTYPES
    qtype = getattr(t, "tensor_type", None)
    forma = tuple(getattr(t, "tensor_shape", t.shape))
    if qtype is None or qtype in TORCH_COMPATIBLE_QTYPES or len(forma) != 2:
        return dequantize_tensor(t, dtype=torch.float16)
    crudo = t.data.reshape((forma[0], -1))
    salida = torch.empty(forma, dtype=torch.float16)
    for i in range(0, forma[0], filas):
        trozo = crudo[i:i + filas]
        salida[i:i + trozo.shape[0]] = dequantize(trozo, qtype, (trozo.shape[0], forma[1])).to(torch.float16)
    return salida
'''

ruta = os.path.join(sys.argv[1], "loader.py")
codigo = open(ruta, encoding="utf-8").read()
if MARCA in codigo:
    print("Parche GGUF: ya aplicado")
    sys.exit(0)
viejo = "sd[temb_key] = dequantize_tensor(sd[temb_key], dtype=torch.float16)"
if viejo not in codigo:
    print("Parche GGUF: el código cambió, no se aplica (probablemente ya no hace falta)")
    sys.exit(0)
codigo = codigo.replace(viejo, "sd[temb_key] = _deq_por_partes(sd[temb_key])") + FUNCION
open(ruta, "w", encoding="utf-8").write(codigo)
print("Parche GGUF: aplicado")
