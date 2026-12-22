"""Moving pictures and backgrounds from words, with FastWan 2.2 TI2V 5B (three steps instead of fifty).

Everything is kept in 4 bits so it fits a laptop GPU: the text encoder is loaded, used and dropped before the
video model comes in, and texts already encoded are remembered on disk.
"""
from __future__ import annotations

import gc
import hashlib
import os
import secrets
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from PIL import Image
from safetensors import safe_open

from . import config
from .shelf import free_mb
from .tiny import TinyDecoder

REPO = "FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers"
HOME = config.WEIGHTS / "fastwan"
TEXTS = config.WEIGHTS / "texts"
NEEDS_MB = 5000
PREPARE_MB = 3500
TINY = ("taew2_2.pth", "https://github.com/madebyollin/taehv/raw/main/taew2_2.pth")
FINE = ["proj_out", "condition_embedder", "patch_embedding"]  # the ways in and out stay in 16 bits: 4 leave a grid in the picture
STEPS = (1000, 757, 522)
FPS = 24
SETTLE = 4  # the first frames jump from the picture to the model's own drawing of it; they are cut
DT = torch.bfloat16
STYLE = " The camera does not move. The drawing keeps its style, colours and outlines."


def is_ready() -> bool:
    return (HOME / ".ready").is_file()


def fetch(download) -> None:
    """Downloads the full weights once, keeps small copies (about 9 GB) and deletes the rest."""
    from diffusers import AutoencoderKLWan, BitsAndBytesConfig, WanTransformer3DModel
    from huggingface_hub import snapshot_download
    from safetensors.torch import save_file
    from transformers import BitsAndBytesConfig as TextConfig
    from transformers import UMT5EncoderModel

    raw = config.WEIGHTS / "tmp" / "fastwan"
    HOME.mkdir(parents=True, exist_ok=True)
    src = Path(os.environ.get("MEMESERVER_FASTWAN_DIR") or snapshot_download(REPO, local_dir=raw, ignore_patterns=["assets/*", "examples/*"]))
    four = {"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_compute_dtype": DT}
    if not (HOME / "text_encoder").is_dir():
        _all_layers_small(UMT5EncoderModel)
        enc = UMT5EncoderModel.from_pretrained(src / "text_encoder", quantization_config=TextConfig(**four), dtype=DT, device_map={"": "cpu"})
        # The word table is 2 GB and a sentence needs a few rows of it, so it stays in a file.
        save_file({"table": enc.shared.weight.data.clone()}, HOME / "words.safetensors")
        enc.set_input_embeddings(torch.nn.Embedding(1, enc.config.d_model, dtype=DT))
        enc.config.vocab_size = 1
        _save(enc, "text_encoder")
        del enc
        gc.collect()
    if not (HOME / "transformer").is_dir():
        while (free_mb() or 0) < PREPARE_MB:  # another program has the GPU, and this can wait
            time.sleep(15)
        net = WanTransformer3DModel.from_pretrained(src / "transformer", quantization_config=BitsAndBytesConfig(**four, llm_int8_skip_modules=FINE), torch_dtype=DT)
        _save(net, "transformer")
        del net
        _free()
    if not (HOME / "vae").is_dir():
        _save(AutoencoderKLWan.from_pretrained(src / "vae", torch_dtype=DT), "vae")
    shutil.copytree(src / "tokenizer", HOME / "tokenizer", dirs_exist_ok=True)
    download(HOME, *TINY)
    (HOME / ".ready").touch()
    shutil.rmtree(raw, ignore_errors=True)


def _all_layers_small(encoder) -> None:
    """Lets the last layer of each block be 4-bit too. The library keeps it large, and otherwise casts what goes into it
    to the weight's own type, which for a 4-bit weight means whole numbers: the text loses its meaning."""
    from transformers.models.umt5.modeling_umt5 import UMT5DenseGatedActDense

    encoder._keep_in_fp32_modules = []
    UMT5DenseGatedActDense.forward = lambda self, x: self.wo(self.dropout(self.act(self.wi_0(x)) * self.wi_1(x)))


def _save(model, name: str) -> None:
    part = HOME / (name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    model.save_pretrained(part, max_shard_size="10GB")  # one file: the 4-bit tables must sit beside their layers
    part.rename(HOME / name)


def _free() -> None:
    gc.collect()
    torch.cuda.empty_cache()


def load() -> SimpleNamespace:
    """The transformer and the VAE come in on first use, after the text encoder has gone."""
    return SimpleNamespace(net=None, vae=None)


def _need_net(m: SimpleNamespace) -> None:
    if m.net is not None:
        return
    from diffusers import AutoencoderKLWan, WanTransformer3DModel
    m.net = WanTransformer3DModel.from_pretrained(HOME / "transformer", torch_dtype=DT).to("cuda")
    m.vae = AutoencoderKLWan.from_pretrained(HOME / "vae", torch_dtype=DT)
    m.vae.decoder = None  # the tiny one draws, twenty times faster
    m.draw = TinyDecoder.load(HOME / TINY[0]).to("cuda", torch.float16)
    m.mean, m.std = (torch.tensor(v, device="cuda", dtype=DT).view(1, -1, 1, 1, 1) for v in (m.vae.config.latents_mean, m.vae.config.latents_std))


@contextmanager
def _on_gpu(vae):
    """The picture half visits the GPU only while it works, so the moving half has the room."""
    try:
        yield vae.to("cuda")
    finally:
        vae.to("cpu")
        torch.cuda.empty_cache()


@torch.inference_mode()
def _encode(m: SimpleNamespace, text: str) -> torch.Tensor:
    TEXTS.mkdir(parents=True, exist_ok=True)
    kept = TEXTS / (hashlib.sha256(text.encode()).hexdigest()[:32] + ".pt")
    if kept.is_file():
        kept.touch()
        return _padded(torch.load(kept, map_location="cuda", weights_only=True))
    from transformers import AutoTokenizer, UMT5EncoderModel
    m.net = m.vae = None
    _free()
    _all_layers_small(UMT5EncoderModel)
    tok = AutoTokenizer.from_pretrained(HOME / "tokenizer")
    enc = UMT5EncoderModel.from_pretrained(HOME / "text_encoder", dtype=DT, device_map={"": 0})
    ids = tok(text, max_length=512, truncation=True, return_tensors="pt")
    with safe_open(HOME / "words.safetensors", "pt") as f:
        rows = f.get_slice("table")
        words = torch.cat([rows[i : i + 1] for i in ids.input_ids[0].tolist()])[None].to("cuda", DT)
    out = enc(inputs_embeds=words, attention_mask=ids.attention_mask.to("cuda")).last_hidden_state.to(DT)
    del enc
    _free()
    torch.save(out.cpu(), kept)
    for old in sorted(TEXTS.glob("*.pt"), key=lambda p: p.stat().st_mtime)[:-300]:
        old.unlink(missing_ok=True)
    return _padded(out)


def _padded(e: torch.Tensor) -> torch.Tensor:
    return torch.nn.functional.pad(e.to(DT), (0, 0, 0, 512 - e.shape[1]))


def _grid(w: int, h: int, area: int) -> tuple[int, int]:
    k = (area / (w * h)) ** 0.5
    return max(256, round(w * k / 32) * 32), max(256, round(h * k / 32) * 32)


@torch.inference_mode()
def _dream(m: SimpleNamespace, text: torch.Tensor, w: int, h: int, frames: int, first: torch.Tensor | None, seed: int, say) -> torch.Tensor:
    """The three-step sampler: guess the clean clip, put part of the noise back, guess again. The first frame is given."""
    g = torch.Generator("cuda").manual_seed(seed)
    shape = (1, m.vae.config.z_dim, (frames - 1) // 4 + 1, h // 16, w // 16)
    lat = torch.randn(shape, generator=g, device="cuda")
    mask = torch.ones((1, 1, *shape[2:]), device="cuda")
    if first is not None:
        mask[:, :, 0] = 0
        first = first.float()
    for i, t in enumerate(STEPS):
        say(0.35 + 0.15 * i, f"Moving things, step {i + 1} of {len(STEPS)}")
        x = lat if first is None else (1 - mask) * first + mask * lat
        when = (mask[0, 0][:, ::2, ::2] * t).flatten()[None]
        with torch.autocast("cuda", DT):
            v = m.net(hidden_states=x.to(DT), timestep=when, encoder_hidden_states=text, return_dict=False)[0].float()
        clean = x - t / 1000 * v
        if i + 1 < len(STEPS):
            s = STEPS[i + 1] / 1000
            lat = (1 - s) * clean + s * torch.randn(shape, generator=g, device="cuda")
        else:
            lat = clean
    if first is not None:
        lat = (1 - mask) * first + mask * lat
    say(0.8, "Drawing the frames")
    return torch.cat(list(m.draw.frames(lat.half())))


def like_the_first(frames: np.ndarray) -> np.ndarray:
    """The model repaints the picture a little darker or louder from its second frame on. This finds the colour change
    that takes the early frames back to the first one, and applies it to them all. Things move in those frames, so a
    colour counts for as much as it is still found where it was."""
    if len(frames) < 9:
        return frames
    first = frames[0, ::4, ::4].reshape(-1, 3).astype(np.float32) / 255
    early = np.median(frames[2:8, ::4, ::4], 0).reshape(-1, 3).astype(np.float32) / 255
    # Every colour of the drawing has a say, however little of the picture it covers.
    _, which, count = np.unique((first * 11.99).astype(np.int32) @ [144, 12, 1], return_inverse=True, return_counts=True)
    want, have, weight = [], [], []
    for i in np.flatnonzero(count > len(first) * 0.004):
        there = early[which == i]
        now = np.median(there, 0)
        want.append(np.median(first[which == i], 0))
        have.append(now)
        weight.append((count[i] / len(first)) ** 0.25 * (np.abs(there - now).max(1) < 0.08).mean() ** 2)
    want, have, weight = np.array(want), np.c_[np.array(have), np.ones(len(have))], np.array(weight)[:, None]
    # Pulled towards "no change", so a picture with two colours can't send the others anywhere odd.
    pull, target = 0.15 * np.eye(4), 0.15 * np.eye(4)[:, :3]
    trust = np.ones_like(weight)
    for _ in range(7):  # colours that disagree with the rest were covered by something else: they count less each round
        w = weight * trust
        fix = np.linalg.lstsq(np.r_[have * w, pull], np.r_[want * w, target], rcond=None)[0]
        off = np.abs(have @ fix - want).max(1, keepdims=True)
        trust = 1 / np.sqrt(1 + (off / 0.06) ** 2)
    fix = fix.astype(np.float32)
    table = frames[1:].astype(np.float32) / 255 @ fix[:3] + fix[3]
    return np.concatenate([frames[:1], (table.clip(0, 1) * 255).round().astype(np.uint8)])


def clip(m: SimpleNamespace, im: Image.Image, prompt: str, frames: int, motion: float, seed: int | None, loop: bool, say, path: Path) -> None:
    if "A" in im.getbands():
        flat = Image.new("RGB", im.size, "white")
        flat.paste(im, mask=im.getchannel("A"))
        im = flat
    frames = (frames - 1) // 4 * 4 + 1 + SETTLE
    w, h = _grid(*im.size, 640 * 640)
    how = "Small, gentle movements." if motion < 0.34 else "Lively, clear movements." if motion < 0.67 else "Big, exaggerated, energetic movements."
    say(0.08, "Reading your words")
    text = _encode(m, f"{prompt.strip().rstrip('.')}. {how}{STYLE}")
    say(0.25, "Loading the video model")
    _need_net(m)
    x = torch.from_numpy(np.array(im.convert("RGB").resize((w, h), Image.Resampling.LANCZOS))).permute(2, 0, 1)[None, :, None].to("cuda", DT) / 127.5 - 1
    with torch.inference_mode(), _on_gpu(m.vae) as vae:
        first = (vae.encode(x).latent_dist.mode() - m.mean) / m.std
    out = _dream(m, text, w, h, frames, first, seed if seed is not None else secrets.randbelow(2**31), say).numpy()
    out = like_the_first(out)[SETTLE:]
    if loop:  # there and back, without showing either end twice
        out = np.concatenate([out, out[-2:0:-1]])
    say(0.95, "Packing it up")
    write_mp4(out, path)


def background(m: SimpleNamespace, prompt: str, width: int, height: int, seed: int | None, say, path: Path) -> None:
    w, h = _grid(width, height, 896 * 896)
    say(0.08, "Reading your words")
    text = _encode(m, f"{prompt.strip().rstrip('.')}. Wide empty view, nobody in it. Crisp, vivid colours, rich detail, the camera does not move.")
    say(0.25, "Loading the video model")
    _need_net(m)
    # The last of nine frames: a video model's lone frame comes out pale and soft.
    out = _dream(m, text, w, h, 9, None, seed if seed is not None else secrets.randbelow(2**31), say).numpy()
    Image.fromarray(out[-1]).resize((width, height), Image.Resampling.LANCZOS).save(path)


def write_mp4(frames: np.ndarray, path: Path) -> None:
    _, h, w, _ = frames.shape
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                    "-c:v", "libx264", "-crf", "14", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)],
                   input=frames.tobytes(), check=True, timeout=180)
