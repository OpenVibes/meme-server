"""A small, fast decoder for the video model: turns its latents into frames in about a second, a few frames at a time.

The network and its weights (taew2_2) are from TAEHV, https://github.com/madebyollin/taehv,
Copyright (c) 2025 Ollin Boer Bohan, MIT License.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F


def _conv(a: int, b: int, bias: bool = True) -> nn.Conv2d:
    return nn.Conv2d(a, b, 3, padding=1, bias=bias)


class _Clamp(nn.Module):
    def forward(self, x):
        return torch.tanh(x / 3) * 3


class _Remember(nn.Module):
    """Looks at each frame together with the one before it."""

    def __init__(self, n: int):
        super().__init__()
        self.conv = nn.Sequential(_conv(n * 2, n), nn.ReLU(), _conv(n, n), nn.ReLU(), _conv(n, n))
        self.last = None

    def forward(self, x):
        before = torch.cat([torch.zeros_like(x[:1]) if self.last is None else self.last, x[:-1]])
        self.last = x[-1:].clone()
        return F.relu(self.conv(torch.cat([x, before], 1)) + x)


class _MoreFrames(nn.Module):
    def __init__(self, n: int, times: int):
        super().__init__()
        self.conv = nn.Conv2d(n, n * times, 1, bias=False)

    def forward(self, x):
        return self.conv(x).reshape(-1, *x.shape[1:])


class TinyDecoder(nn.Module):
    CHANNELS = 48

    def __init__(self) -> None:
        super().__init__()
        parts: list[nn.Module] = [_Clamp(), _conv(self.CHANNELS, 256), nn.ReLU()]
        for a, b, times in ((256, 128, 1), (128, 64, 2), (64, 64, 2)):
            parts += [_Remember(a), _Remember(a), _Remember(a), nn.Upsample(scale_factor=2), _MoreFrames(a, times), _conv(a, b, bias=False)]
        self.decoder = nn.Sequential(*parts, nn.ReLU(), _conv(64, 3 * 4))

    @classmethod
    def load(cls, path: Path) -> TinyDecoder:
        net = cls()
        want = net.state_dict()
        have = {k: v for k, v in torch.load(path, map_location="cpu", weights_only=True).items() if k in want}
        for k, v in have.items():  # the first stage can make two frames of one; only the later one is used here
            have[k] = v[-want[k].shape[0]:]
        net.load_state_dict(have)
        return net.eval()

    @torch.inference_mode()
    def frames(self, latents: torch.Tensor, at_once: int = 3) -> Iterator[torch.Tensor]:
        """1 x 48 x T x H x W latents in; batches of uint8 H x W x 3 frames out, 4 T - 3 in all."""
        for m in self.decoder:
            if isinstance(m, _Remember):
                m.last = None
        extra = 3  # the first latent stands for one frame, not four
        for part in latents[0].transpose(0, 1).split(at_once):
            out = F.pixel_shuffle(self.decoder(part), 2)[extra:].float().clamp(0, 1)
            extra = 0
            yield (out * 255).round().byte().permute(0, 2, 3, 1).cpu()
        for m in self.decoder:
            if isinstance(m, _Remember):
                m.last = None
