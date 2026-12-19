"""all-MiniLM-L6-v2 in numpy: the store's semantic embedder without importing torch.

sentence-transformers needs torch and transformers, which take 3 to 6 seconds to import on a
laptop before the first vector exists, so a question typed as MAYANK opened waited that long
for its search. The model is small (6 layers, 384 wide, 22.7M weights). This module runs the
same forward pass on the same weights, read from the Hugging Face cache sentence-transformers
downloaded them to, with the same tokenizer (the `tokenizers` library that transformers
wraps). The first vector exists about 0.3 s after the process starts.

Same weights, tokenizer, pooling and normalisation, so the same vectors up to float32
rounding: on hard text (accents, CJK, emoji, a 256-token truncation, zero-width characters)
and on 1,500 random sentences, the cosine with sentence-transformers' own output was at
least 0.9999998 and the ten nearest were the same ten (tests/test_minilm.py checks this
wherever both run, and checks the arithmetic against transformers' BertModel everywhere).
Anything this module does not recognise (another architecture, pooling, prompt or dtype, a
missing file, no `tokenizers`) makes `load` return the reason instead of a model, and the
embedder uses sentence-transformers exactly as before.

torch is faster per text in big batches, so `embed.SentenceEmbedder` sends calls of more than
`embed.FAST_MAX` texts to sentence-transformers where it is installed: those are background
work (re-embedding a whole store), where its import keeps nobody waiting.
"""

from __future__ import annotations

import json
import math
import mmap
import os
import threading
from pathlib import Path

import numpy as np

MODULES = ["sentence_transformers.models.Transformer", "sentence_transformers.models.Pooling",
           "sentence_transformers.models.Normalize"]
_OTHER_POOLING = ("pooling_mode_cls_token", "pooling_mode_max_tokens", "pooling_mode_mean_sqrt_len_tokens",
                  "pooling_mode_weightedmean_tokens", "pooling_mode_lasttoken")
BATCH = 32  # texts per forward pass; sorted by length first, so a batch pads little


def hub_cache() -> Path:
    """Where sentence-transformers' downloads are: $SENTENCE_TRANSFORMERS_HOME, $HF_HUB_CACHE, $HF_HOME/hub,
    $XDG_CACHE_HOME/huggingface/hub, else ~/.cache/huggingface/hub (huggingface_hub's own order)."""
    for var in ("SENTENCE_TRANSFORMERS_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        if os.environ.get(var):
            return Path(os.environ[var]).expanduser()
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]).expanduser() / "hub"
    xdg = os.environ.get("XDG_CACHE_HOME")
    return (Path(xdg).expanduser() if xdg else Path.home() / ".cache") / "huggingface" / "hub"


def snapshot(model: str, cache: Path | None = None) -> Path | None:
    """The cached snapshot folder of `model`: the revision refs/main names, else the only one there is."""
    root = (cache or hub_cache()) / ("models--" + model.replace("/", "--"))
    snaps = root / "snapshots"
    try:
        rev = (root / "refs" / "main").read_text().strip()
    except OSError:
        rev = ""
    if rev and (snaps / rev).is_dir():
        return snaps / rev
    try:
        found = [p for p in snaps.iterdir() if p.is_dir()]
    except OSError:
        return None
    return found[0] if len(found) == 1 else None


_DTYPES = {"F32": "<f4", "F64": "<f8", "F16": "<f2", "I64": "<i8", "I32": "<i4", "I16": "<i2", "I8": "i1",
           "U8": "u1", "BOOL": "?"}


def read_safetensors(path: Path) -> dict[str, np.ndarray]:
    """A .safetensors file's tensors as read-only arrays over a memory map, so nothing is read until it is used.
    A tensor in a type numpy has no name for (bfloat16) is left out; the model refuses anything but float32."""
    with open(path, "rb") as f:
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    size = len(mm)
    n = int.from_bytes(mm[:8], "little") if size >= 8 else 0
    if not 2 <= n <= min(size - 8, 100 << 20):
        raise ValueError("not a safetensors file")
    header = json.loads(bytes(mm[8:8 + n]))
    base, out = 8 + n, {}
    for name, info in header.items():
        if name == "__metadata__" or info.get("dtype") not in _DTYPES:
            continue
        dtype = np.dtype(_DTYPES[info["dtype"]])
        shape = tuple(int(d) for d in info["shape"])
        start, end = (int(x) for x in info["data_offsets"])
        count = math.prod(shape)
        if start < 0 or end - start != dtype.itemsize * count or base + end > size:
            raise ValueError(f"{name}'s offsets do not fit the file")
        out[name] = np.frombuffer(mm, dtype=dtype, count=count, offset=base + start).reshape(shape)
    return out


_SQRT_HALF = np.float32(math.sqrt(0.5))
_AS_P = np.float32(0.3275911)
_AS_A = tuple(np.float32(a) for a in (1.061405429, -1.453152027, 1.421413741, -0.284496736, 0.254829592))


def gelu(x: np.ndarray) -> np.ndarray:
    """GELU as BERT defines it: x·Φ(x) with the exact erf, not the tanh approximation. erf is Abramowitz and
    Stegun 7.1.26 (absolute error under 1.5e-7, float32's own resolution near 1), computed in place: this is
    half the arithmetic of a forward pass."""
    z = np.abs(x)
    z *= _SQRT_HALF
    t = z * _AS_P
    t += 1.0
    np.reciprocal(t, out=t)
    poly = t * _AS_A[0]
    for a in _AS_A[1:]:  # Horner: (((a5·t + a4)·t + a3)·t + a2)·t + a1)·t
        poly += a
        poly *= t
    np.square(z, out=z)
    np.negative(z, out=z)
    np.exp(z, out=z)
    poly *= z  # 1 - erf(|x|/√2)
    poly *= x
    poly *= 0.5
    out = x - poly  # x >= 0: x·(1 + erf)/2
    np.copyto(out, poly, where=x < 0)  # erf is odd, so for x < 0 it is x·(1 - erf(|x|/√2))/2
    return out


def _layer_norm(x: np.ndarray, w: np.ndarray, b: np.ndarray, eps: float) -> np.ndarray:
    x = x - x.mean(-1, keepdims=True)
    var = np.square(x).mean(-1, keepdims=True)
    var += eps
    np.sqrt(var, out=var)
    x /= var
    x *= w
    x += b
    return x


class MiniLM:
    """A BERT encoder, mean pooling over the real tokens, then L2 normalisation: sentence-transformers'
    Transformer, Pooling and Normalize modules, in numpy."""

    def __init__(self, weights: dict[str, np.ndarray], config: dict, tokenizer, max_len: int):
        self.dim = int(config["hidden_size"])
        self.heads = int(config["num_attention_heads"])
        if self.dim % self.heads:
            raise ValueError("the hidden size is not a multiple of the heads")
        self.eps = float(config.get("layer_norm_eps", 1e-12))
        self.max_len = int(max_len)
        self.tokenizer = tokenizer
        pre = "bert." if "bert.embeddings.word_embeddings.weight" in weights else ""

        def w(name: str) -> np.ndarray:
            got = weights[pre + name]
            if got.dtype != np.float32:
                raise ValueError(f"{name} is {got.dtype}, not float32")
            return got

        def lin(name: str) -> tuple[np.ndarray, np.ndarray]:
            return np.ascontiguousarray(w(name + ".weight").T), np.array(w(name + ".bias"))

        def norm(name: str) -> tuple[np.ndarray, np.ndarray]:
            return np.array(w(name + ".weight")), np.array(w(name + ".bias"))

        self.word = w("embeddings.word_embeddings.weight")  # stays memory-mapped: only the rows used are read
        self.pos = np.array(w("embeddings.position_embeddings.weight")[:self.max_len])
        if self.pos.shape[0] < self.max_len:
            raise ValueError("fewer positions than the maximum sequence length")
        self.type0 = np.array(w("embeddings.token_type_embeddings.weight")[0])
        self.ln0 = norm("embeddings.LayerNorm")
        self.layers = []
        for i in range(int(config["num_hidden_layers"])):
            p = f"encoder.layer.{i}."
            q, k, v = (lin(p + f"attention.self.{n}") for n in ("query", "key", "value"))
            self.layers.append({
                "qkv": (np.ascontiguousarray(np.concatenate([q[0], k[0], v[0]], 1)), np.concatenate([q[1], k[1], v[1]])),
                "out": lin(p + "attention.output.dense"), "ln1": norm(p + "attention.output.LayerNorm"),
                "up": lin(p + "intermediate.dense"), "down": lin(p + "output.dense"), "ln2": norm(p + "output.LayerNorm"),
            })

    def ids(self, text: str) -> list[int]:
        return self.tokenizer.encode(str(text).strip()).ids  # sentence-transformers strips, then tokenises

    def embed(self, texts) -> np.ndarray:
        texts = list(texts)
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        enc = [self.ids(t) for t in texts]
        order = sorted(range(len(enc)), key=lambda i: len(enc[i]))
        for s in range(0, len(order), BATCH):
            rows = order[s:s + BATCH]
            out[rows] = self.forward([enc[i] for i in rows])
        return out

    def forward(self, batch: list[list[int]]) -> np.ndarray:
        """Token ids, one list per text, to unit vectors. Shorter texts are padded and their padding masked:
        a text's vector does not depend on what it was batched with."""
        n, t = len(batch), max(len(x) for x in batch)
        ids = np.zeros((n, t), dtype=np.int64)
        mask = np.zeros((n, t), dtype=np.float32)
        for r, x in enumerate(batch):
            ids[r, :len(x)] = x
            mask[r, :len(x)] = 1.0
        h = _layer_norm(self.word[ids] + self.pos[:t] + self.type0, *self.ln0, self.eps)
        hide = ((mask - 1.0) * np.float32(1e9))[:, None, None, :]  # padding keys get no attention
        hd = self.dim // self.heads
        scale = np.float32(1.0 / math.sqrt(hd))
        for layer in self.layers:
            qkv = h @ layer["qkv"][0]
            qkv += layer["qkv"][1]
            qkv = qkv.reshape(n, t, 3, self.heads, hd).transpose(2, 0, 3, 1, 4)
            s = qkv[0] @ qkv[1].transpose(0, 1, 3, 2)
            s *= scale
            s += hide
            s -= s.max(-1, keepdims=True)
            np.exp(s, out=s)
            s /= s.sum(-1, keepdims=True)
            a = (s @ qkv[2]).transpose(0, 2, 1, 3).reshape(n, t, self.dim) @ layer["out"][0]
            a += layer["out"][1]
            a += h
            h = _layer_norm(a, *layer["ln1"], self.eps)
            f = h @ layer["up"][0]
            f += layer["up"][1]
            o = gelu(f) @ layer["down"][0]
            o += layer["down"][1]
            o += h
            h = _layer_norm(o, *layer["ln2"], self.eps)
        pooled = (h * mask[..., None]).sum(1) / np.maximum(mask.sum(1, keepdims=True), 1e-9)
        return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)


def _weights(folder: Path) -> Path:
    """The snapshot's one safetensors file, the encoder's weights. Weights split across files are not supported."""
    found = sorted(folder.glob("*.safetensors"))
    if len(found) != 1:
        raise ValueError(f"{len(found)} safetensors files, not one")
    return found[0]


def _json(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def unsupported(folder: Path) -> str | None:
    """Why this snapshot is not the model `MiniLM` runs exactly, or None when it is."""
    cfg = _json(folder / "config.json")
    if cfg.get("model_type") != "bert":
        return f"model type {cfg.get('model_type')!r}, not bert"
    if cfg.get("hidden_act") != "gelu":
        return f"activation {cfg.get('hidden_act')!r}, not gelu"
    if cfg.get("position_embedding_type", "absolute") != "absolute":
        return "positions are not absolute"
    modules = json.loads((folder / "modules.json").read_text())
    if [m.get("type") for m in modules] != MODULES or modules[0].get("path", "") not in ("", "."):
        return "its modules are not Transformer, Pooling and Normalize"
    pool = _json(folder / modules[1].get("path", "") / "config.json")
    if not pool.get("pooling_mode_mean_tokens") or any(pool.get(k) for k in _OTHER_POOLING):
        return "its pooling is not the mean of the tokens"
    if _json(folder / "sentence_bert_config.json").get("do_lower_case"):
        return "it lowercases before tokenising"
    st = _json(folder / "config_sentence_transformers.json")
    if st.get("prompts") or st.get("default_prompt_name"):
        return "it adds a prompt"
    return None


_LOADED: dict[tuple[str, str], "MiniLM | str"] = {}
_LOCK = threading.Lock()


def load(model: str) -> "MiniLM | str":
    """`model` ready to embed, or why it cannot run here (the caller then uses sentence-transformers). Loaded
    once per process: every embedder of the same model shares it."""
    folder = snapshot(model)
    key = (model, str(folder))
    with _LOCK:
        if key not in _LOADED:
            _LOADED[key] = _load(folder) if folder is not None else "not in the Hugging Face cache"
        return _LOADED[key]


def _load(folder: Path) -> "MiniLM | str":
    try:
        from tokenizers import Tokenizer
    except ImportError:
        return "the tokenizers library is not installed"
    try:
        why = unsupported(folder)
        if why:
            return why
        cfg = _json(folder / "config.json")
        max_len = int(_json(folder / "sentence_bert_config.json").get("max_seq_length")
                      or cfg["max_position_embeddings"])
        tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tok.enable_truncation(max_length=max_len)  # the file's own settings (128, padded) are not what is used
        tok.no_padding()
        return MiniLM(read_safetensors(_weights(folder)), cfg, tok, max_len)
    except Exception as e:  # a missing or unexpected file: sentence-transformers handles it as before
        return f"{type(e).__name__}: {e}"
