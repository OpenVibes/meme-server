"""Cut out, depth, upscale, erase and find words: one picture in, one answer out."""
from __future__ import annotations

import numpy as np
import torch
from PIL import Image, ImageFilter

from . import config
from .shelf import DEVICE, DTYPE, Busy

HF = config.WEIGHTS / "hf"
FILES = config.WEIGHTS / "files"
CUTOUT, DEPTH = "ZhengPeng7/BiRefNet", "depth-anything/Depth-Anything-V2-Small-hf"
UPSCALE = {
    "art": ("RealESRGAN_x4plus_anime_6B.pth", "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth"),
    "photo": ("RealESRGAN_x4plus.pth", "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"),
}
LAMA = ("big-lama.pt", "https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt")


def _tensor(im: Image.Image) -> torch.Tensor:
    return torch.from_numpy(np.array(im.convert("RGB"))).permute(2, 0, 1)[None].float().to(DEVICE) / 255


def _image(t: torch.Tensor) -> Image.Image:
    return Image.fromarray((t.float().clamp(0, 1) * 255).round().byte().permute(1, 2, 0).cpu().numpy())


def load_cutout():
    from transformers import AutoModelForImageSegmentation
    m = AutoModelForImageSegmentation.from_pretrained(CUTOUT, trust_remote_code=True, cache_dir=HF, local_files_only=True)
    return m.to(DEVICE, DTYPE).eval()


@torch.inference_mode()
def cutout(model, im: Image.Image) -> Image.Image:
    rgb = im.convert("RGB")
    x = _tensor(rgb.resize((1024, 1024), Image.Resampling.BILINEAR))
    mean, std = (torch.tensor(v, device=DEVICE).view(1, 3, 1, 1) for v in ((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)))
    alpha = model(((x - mean) / std).to(DTYPE))[-1].sigmoid()[0, 0].float().cpu().numpy()
    a = Image.fromarray((alpha * 255).astype("uint8")).resize(rgb.size, Image.Resampling.BICUBIC)
    out = Image.fromarray(clean_edges(np.array(rgb), np.array(a)))
    out.putalpha(a)
    return out


def clean_edges(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Pushes the subject's own colours outward under the soft edge, so no halo of the old background shows."""
    solid = alpha > 230
    if not solid.any() or solid.all():
        return rgb
    out, known = rgb.astype("float32") * solid[..., None], solid.astype("float32")
    for _ in range(6):
        grow, weight = np.zeros_like(out), np.zeros_like(known)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            grow += np.roll(out, (dy, dx), (0, 1))
            weight += np.roll(known, (dy, dx), (0, 1))
        edge = (known == 0) & (weight > 0)
        out[edge] = grow[edge] / weight[edge][:, None]
        known[edge] = 1
    return np.where(known[..., None] > 0, out, rgb).astype("uint8")


def load_depth():
    from transformers import pipeline
    return pipeline("depth-estimation", model=DEPTH, device=0 if DEVICE == "cuda" else -1,
                    model_kwargs={"cache_dir": str(HF), "local_files_only": True})


def depth(model, im: Image.Image) -> Image.Image:
    return model(im.convert("RGB"))["depth"].convert("L").resize(im.size, Image.Resampling.BICUBIC)


def load_upscale():
    from spandrel import ModelLoader
    return {k: ModelLoader().load_from_file(FILES / name).to(DEVICE).eval().to(DTYPE) for k, (name, _) in UPSCALE.items()}


@torch.inference_mode()
def upscale(nets: dict, im: Image.Image, scale: int, style: str) -> Image.Image:
    limit = 4096 // scale
    if max(im.size) > limit:
        im = im.copy()
        im.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    big = _tiled(nets[style], _tensor(im).to(DTYPE))
    out = _image(big)
    size = (im.width * scale, im.height * scale)
    if out.size != size:
        out = out.resize(size, Image.Resampling.LANCZOS)
    if "A" in im.getbands():
        out.putalpha(im.getchannel("A").resize(size, Image.Resampling.LANCZOS))
    return out


def _tiled(net, x: torch.Tensor, tile: int = 384, pad: int = 16) -> torch.Tensor:
    _, _, h, w = x.shape
    out = torch.zeros(3, h * 4, w * 4)
    for y in range(0, h, tile):
        for z in range(0, w, tile):
            y0, x0, y1, x1 = max(0, y - pad), max(0, z - pad), min(h, y + tile + pad), min(w, z + tile + pad)
            part = net(x[:, :, y0:y1, x0:x1])[0].float().cpu()
            th, tw = min(tile, h - y) * 4, min(tile, w - z) * 4
            oy, ox = (y - y0) * 4, (z - x0) * 4
            out[:, y * 4:y * 4 + th, z * 4:z * 4 + tw] = part[:, oy:oy + th, ox:ox + tw]
    return out


def load_erase():
    return torch.jit.load(str(FILES / LAMA[0]), map_location=DEVICE).eval()


@torch.inference_mode()
def erase(model, im: Image.Image, boxes: list[dict]) -> Image.Image:
    rgb = im.convert("RGB")
    scale = min(1.0, 1600 / max(rgb.size))
    work = rgb.resize((round(rgb.width * scale), round(rgb.height * scale)), Image.Resampling.LANCZOS) if scale < 1 else rgb
    w, h = work.size
    pw, ph = -w % 8, -h % 8
    mask = np.zeros((h, w), "float32")
    grow = max(4, round(max(w, h) * 0.008))
    for b in boxes:
        x0, y0 = int(b["x"] * w) - grow, int(b["y"] * h) - grow
        x1, y1 = int((b["x"] + b["w"]) * w) + grow, int((b["y"] + b["h"]) * h) + grow
        mask[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = 1
    x = torch.nn.functional.pad(_tensor(work), (0, pw, 0, ph), mode="replicate")
    m = torch.nn.functional.pad(torch.from_numpy(mask)[None, None].to(DEVICE), (0, pw, 0, ph))
    painted = _image(model(x, m)[0][:, :h, :w])
    if scale < 1:
        painted = painted.resize(rgb.size, Image.Resampling.LANCZOS)
    keep = Image.fromarray((mask * 255).astype("uint8")).resize(rgb.size, Image.Resampling.BILINEAR)
    out = Image.composite(painted, rgb, keep)
    if "A" in im.getbands():
        out.putalpha(im.getchannel("A"))
    return out


def paint_away(model, im: Image.Image, cut: Image.Image) -> Image.Image:
    """The scene without its subject. It sits behind the cutout, so 1024 px is plenty."""
    rgb = im.convert("RGB")
    rgb.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    w, h = rgb.width // 8 * 8, rgb.height // 8 * 8
    rgb = rgb.resize((max(64, w), max(64, h)), Image.Resampling.LANCZOS)
    grow = max(9, max(rgb.size) // 26) | 1
    alpha = cut.getchannel("A").resize(rgb.size, Image.Resampling.BILINEAR).filter(ImageFilter.MaxFilter(grow))
    mask = torch.from_numpy((np.array(alpha) > 20).astype("float32"))[None, None].to(DEVICE)
    if mask.mean() > 0.94:  # nothing left to paint from
        return rgb.filter(ImageFilter.GaussianBlur(max(rgb.size) / 12)).resize(im.size, Image.Resampling.BICUBIC)
    with torch.inference_mode():
        painted = _image(model(_tensor(rgb), mask)[0])
    return painted.resize(im.size, Image.Resampling.BICUBIC)


def load_words():
    from rapidocr import RapidOCR
    return RapidOCR(params={"Global.log_level": "error", "Global.model_root_dir": str(config.WEIGHTS / "ocr")})


def words(model, im: Image.Image) -> list[dict]:
    rgb = im.convert("RGB")
    found = model(np.array(rgb)[:, :, ::-1])
    if found.boxes is None:
        return []
    out = []
    for quad, text, score in zip(found.boxes, found.txts, found.scores, strict=True):
        xs, ys = quad[:, 0] / rgb.width, quad[:, 1] / rgb.height
        out.append({"x": round(float(xs.min()), 4), "y": round(float(ys.min()), 4), "w": round(float(np.ptp(xs)), 4),
                    "h": round(float(np.ptp(ys)), 4), "text": text, "score": round(float(score), 3)})
    return out


__all__ = ["Busy", "cutout", "depth", "upscale", "erase", "words"]
