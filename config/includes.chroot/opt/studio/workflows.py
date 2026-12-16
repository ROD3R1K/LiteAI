"""Grafos de ComfyUI (formato API) pensados para 6 GB de VRAM y 8 GB de RAM."""

ESTILO_NEG = ("blurry, low quality, deformed, extra limbs, extra fingers, bad anatomy, "
              "text, watermark, subtitles, logo, static, jpeg artifacts, ugly")


def _unet(archivo):
    if archivo.endswith(".gguf"):
        return {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": archivo}}
    return {"class_type": "UNETLoader", "inputs": {"unet_name": archivo, "weight_dtype": "default"}}


def _clip(archivo, tipo):
    if archivo.endswith(".gguf"):
        return {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": archivo, "type": tipo}}
    return {"class_type": "CLIPLoader", "inputs": {"clip_name": archivo, "type": tipo}}


def _con_loras(g, modelo, loras, base=200):
    """Encadena LoRAs [(archivo, peso), ...] sobre el modelo. Devuelve la salida final."""
    for i, (archivo, peso) in enumerate(loras or []):
        nid = str(base + i)
        g[nid] = {"class_type": "LoraLoaderModelOnly",
                  "inputs": {"model": modelo, "lora_name": archivo, "strength_model": float(peso)}}
        modelo = [nid, 0]
    return modelo


def _flux2_base(m, prompt, seed, w, h, pasos):
    """Nodos comunes de FLUX.2 Klein 4B (destilado, 4 pasos)."""
    return {
        "1": _unet(m["imagen"]),
        "2": _clip(m["imagen_texto"], "flux2"),
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": m["imagen_vae"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "7": {"class_type": "Flux2Scheduler", "inputs": {"steps": pasos, "width": w, "height": h}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "9": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
    }


def imagen(m, prompt, seed, w, h, pasos=4, referencias=(), prefijo="studio/img", loras=()):
    """Texto a imagen. Con `referencias` (nombres de archivos ya subidos a ComfyUI)
    hace edición multi-referencia: mantiene a los personajes iguales en cada escena."""
    g = _flux2_base(m, prompt, seed, w, h, pasos)
    pos, neg = ["4", 0], ["5", 0]
    for i, ref in enumerate(referencias):
        b = 100 + i * 10
        g[str(b)] = {"class_type": "LoadImage", "inputs": {"image": ref}}
        g[str(b + 1)] = {"class_type": "ImageScaleToTotalPixels",
                         "inputs": {"image": [str(b), 0], "upscale_method": "lanczos",
                                    "megapixels": 0.5, "resolution_steps": 16}}
        g[str(b + 2)] = {"class_type": "VAEEncode", "inputs": {"pixels": [str(b + 1), 0], "vae": ["3", 0]}}
        g[str(b + 3)] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": pos, "latent": [str(b + 2), 0]}}
        g[str(b + 4)] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": neg, "latent": [str(b + 2), 0]}}
        pos, neg = [str(b + 3), 0], [str(b + 4), 0]
    modelo = _con_loras(g, ["1", 0], loras)
    g["10"] = {"class_type": "CFGGuider", "inputs": {"model": modelo, "positive": pos, "negative": neg, "cfg": 1.0}}
    g["11"] = {"class_type": "SamplerCustomAdvanced",
               "inputs": {"noise": ["9", 0], "guider": ["10", 0], "sampler": ["8", 0],
                          "sigmas": ["7", 0], "latent_image": ["6", 0]}}
    g["12"] = {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}}
    g["13"] = {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": prefijo}}
    return g


def video(m, cfg, prompt, imagen_inicio, cuadros, seed, prefijo="studio/vid", loras=()):
    """Imagen a video con Wan 2.2 5B (GGUF) + LoRA turbo, en baja resolución,
    y reescalado en el mismo grafo (rápido con Real-ESRGAN o lento con SeedVR2)."""
    w, h = cfg["resolucion_video"]
    W, H = cfg["resolucion_final"]
    modelo = ["1", 0]
    g = {
        "1": _unet(m["video"]),
        "4": _clip(m["video_texto"], "wan"),
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": m["video_vae"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": ESTILO_NEG, "clip": ["4", 0]}},
        "8": {"class_type": "LoadImage", "inputs": {"image": imagen_inicio}},
        "9": {"class_type": "Wan22ImageToVideoLatent",
              "inputs": {"vae": ["5", 0], "width": w, "height": h, "length": cuadros,
                         "batch_size": 1, "start_image": ["8", 0]}},
    }
    if cfg.get("usar_turbo") and m.get("video_turbo"):
        g["2"] = {"class_type": "LoraLoaderModelOnly",
                  "inputs": {"model": modelo, "lora_name": m["video_turbo"], "strength_model": 1.0}}
        modelo = ["2", 0]
    modelo = _con_loras(g, modelo, loras)
    g["3"] = {"class_type": "ModelSamplingSD3", "inputs": {"model": modelo, "shift": 8.0}}
    g["10"] = {"class_type": "KSampler",
               "inputs": {"model": ["3", 0], "seed": seed, "steps": cfg["pasos_video"],
                          "cfg": cfg["cfg_video"], "sampler_name": cfg.get("sampler_video", "euler"),
                          "scheduler": "simple", "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["9", 0],
                          "denoise": 1.0}}
    g["11"] = {"class_type": "VAEDecodeTiled",
               "inputs": {"samples": ["10", 0], "vae": ["5", 0], "tile_size": 256, "overlap": 64,
                          "temporal_size": 32, "temporal_overlap": 8}}
    salida = ["11", 0]

    modo = cfg.get("mejorar_detalle", "rapido")
    if modo == "seedvr2" and m.get("seedvr2"):
        g["20"] = {"class_type": "ImageScale", "inputs": {"image": salida, "upscale_method": "lanczos",
                                                          "width": W, "height": H, "crop": "disabled"}}
        g["21"] = {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["20", 0]}}
        g["22"] = {"class_type": "VAELoader", "inputs": {"vae_name": m["seedvr2_vae"]}}
        g["23"] = {"class_type": "UNETLoader", "inputs": {"unet_name": m["seedvr2"], "weight_dtype": "default"}}
        g["24"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["21", 0], "vae": ["22", 0]}}
        g["25"] = {"class_type": "SeedVR2TemporalChunk",
                   "inputs": {"latent": ["24", 0], "temporal_overlap": 1, "chunking_mode": "auto"}}
        g["26"] = {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["23", 0], "vae_conditioning": ["25", 0]}}
        g["27"] = {"class_type": "KSampler",
                   "inputs": {"model": ["23", 0], "seed": seed, "steps": 1, "cfg": 1.0,
                              "sampler_name": "euler", "scheduler": "simple",
                              "positive": ["26", 0], "negative": ["26", 1], "latent_image": ["25", 0],
                              "denoise": 1.0}}
        g["28"] = {"class_type": "SeedVR2TemporalMerge", "inputs": {"latents": ["27", 0], "temporal_overlap": ["25", 1]}}
        g["29"] = {"class_type": "VAEDecode", "inputs": {"samples": ["28", 0], "vae": ["22", 0]}}
        g["30"] = {"class_type": "SeedVR2PostProcessing",
                   "inputs": {"images": ["29", 0], "original_resized_images": ["20", 0],
                              "color_correction_method": "lab"}}
        salida = ["30", 0]
    elif modo != "ninguno" and m.get("reescalador"):
        g["20"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": m["reescalador"]}}
        g["21"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["20", 0], "image": salida}}
        g["22"] = {"class_type": "ImageScale", "inputs": {"image": ["21", 0], "upscale_method": "lanczos",
                                                          "width": W, "height": H, "crop": "disabled"}}
        salida = ["22", 0]

    g["40"] = {"class_type": "SaveImage", "inputs": {"images": salida, "filename_prefix": prefijo}}
    return g
