"""minilm.py: the store's MiniLM embedder in numpy, so a question never waits for torch to import.

The arithmetic is checked everywhere against numbers transformers' own BertModel gave for a small random BERT
(GOLDEN; recomputed and compared wherever torch is installed). Where the real model is cached, its vectors are
checked against sentence-transformers' own, and a question is checked to embed without importing torch."""

from __future__ import annotations

import importlib.util
import json
import math
import os
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from pcim import embed, minilm
from pcim.horizon import tui

REPO = Path(__file__).resolve().parents[1]

TINY = {"model_type": "bert", "hidden_act": "gelu", "vocab_size": 30, "hidden_size": 8, "num_hidden_layers": 2,
        "num_attention_heads": 2, "intermediate_size": 16, "max_position_embeddings": 16, "layer_norm_eps": 1e-12}
IDS = [[2, 5, 7, 11, 3], [2, 9, 3], [2, 13, 17, 19, 23, 29, 3]]  # three lengths, so two of them are padded


def tiny_weights(seed: int = 20261218) -> dict[str, np.ndarray]:
    """A random BERT in transformers' parameter names. Weights are large enough that GELU sees both signs."""
    h, i, v, p = TINY["hidden_size"], TINY["intermediate_size"], TINY["vocab_size"], TINY["max_position_embeddings"]
    shapes = {"embeddings.word_embeddings.weight": (v, h), "embeddings.position_embeddings.weight": (p, h),
              "embeddings.token_type_embeddings.weight": (2, h), "embeddings.LayerNorm.weight": (h,),
              "embeddings.LayerNorm.bias": (h,)}
    for n in range(TINY["num_hidden_layers"]):
        pre = f"encoder.layer.{n}."
        for part in ("attention.self.query", "attention.self.key", "attention.self.value", "attention.output.dense"):
            shapes[pre + part + ".weight"], shapes[pre + part + ".bias"] = (h, h), (h,)
        shapes[pre + "intermediate.dense.weight"], shapes[pre + "intermediate.dense.bias"] = (i, h), (i,)
        shapes[pre + "output.dense.weight"], shapes[pre + "output.dense.bias"] = (h, i), (h,)
        for ln in ("attention.output.LayerNorm", "output.LayerNorm"):
            shapes[pre + ln + ".weight"], shapes[pre + ln + ".bias"] = (h,), (h,)
    rng = np.random.default_rng(seed)
    out = {}
    for name, shape in shapes.items():
        x = rng.standard_normal(shape)
        if name.endswith("LayerNorm.weight"):
            x = 1.0 + 0.1 * x
        elif name.endswith("LayerNorm.bias"):
            x = 0.1 * x
        else:
            x = 0.6 * x
        out[name] = x.astype(np.float32)
    return out


# transformers 5.21 BertModel (eager attention) on tiny_weights() and IDS, mean-pooled over the real tokens and
# normalised as sentence-transformers does. test_the_golden_numbers_are_what_bert_model_gives_today recomputes them.
GOLDEN = [
    [-0.06643429, -0.28441167, 0.68000293, -0.37722373, 0.41565356, 0.12636143, -0.34693125, 0.02997128],
    [0.03707026, -0.37249100, 0.11549921, -0.04833836, 0.04234131, 0.80777532, 0.06861349, -0.43034637],
    [-0.02789099, -0.31849441, 0.07816334, -0.04843725, 0.05127383, 0.82725269, 0.10676580, -0.43698126],
]


class _WordTokens:
    """A stand-in for the `tokenizers` Tokenizer: one id per word, with [CLS] 2 and [SEP] 3 around them."""

    def encode(self, text):
        return types.SimpleNamespace(ids=[2] + [4 + (sum(map(ord, w)) % 26) for w in text.split()] + [3])


def _tiny(tokenizer=None) -> minilm.MiniLM:
    return minilm.MiniLM(tiny_weights(), TINY, tokenizer or _WordTokens(), max_len=16)


def test_the_forward_pass_gives_what_transformers_bert_gives():
    got = _tiny().forward(IDS)
    assert np.abs(got - np.array(GOLDEN, dtype=np.float32)).max() < 2e-6
    assert np.allclose(np.linalg.norm(got, axis=1), 1.0, atol=1e-6)


@pytest.mark.skipif(importlib.util.find_spec("torch") is None or importlib.util.find_spec("transformers") is None,
                    reason="needs torch and transformers to recompute the golden numbers")
def test_the_golden_numbers_are_what_bert_model_gives_today():
    import torch
    from transformers import BertConfig, BertModel
    cfg = BertConfig(**{k: v for k, v in TINY.items() if k != "model_type"}, type_vocab_size=2,
                     attn_implementation="eager")
    model = BertModel(cfg, add_pooling_layer=False).eval()
    w = tiny_weights()
    model.load_state_dict({k: torch.from_numpy(np.array(v)) for k, v in w.items()}, strict=False)
    width = max(len(x) for x in IDS)
    ids = torch.tensor([x + [0] * (width - len(x)) for x in IDS])
    mask = torch.tensor([[1] * len(x) + [0] * (width - len(x)) for x in IDS])
    with torch.no_grad():
        h = model(input_ids=ids, attention_mask=mask, token_type_ids=torch.zeros_like(ids)).last_hidden_state
    pooled = (h * mask[..., None]).sum(1) / mask.sum(1, keepdim=True)
    ref = torch.nn.functional.normalize(pooled, p=2, dim=1).numpy()
    assert np.abs(ref - np.array(GOLDEN, dtype=np.float32)).max() < 2e-6


def test_a_texts_vector_does_not_depend_on_what_it_was_batched_with():
    m = _tiny()
    alone = m.forward([IDS[1]])
    padded = m.forward(IDS)[1:2]
    assert np.abs(alone - padded).max() < 1e-6
    texts = ["a b", "c d e f g h", "i"]
    assert np.abs(m.embed(texts) - np.vstack([m.embed([t]) for t in texts])).max() < 1e-6
    assert m.embed([]).shape == (0, 8)


def test_gelu_is_the_exact_erf_form_to_float32_resolution():
    x = np.linspace(-12, 12, 20001, dtype=np.float32)
    exact = np.array([0.5 * v * (1 + math.erf(v / math.sqrt(2))) for v in x.astype(np.float64)])
    assert np.abs(minilm.gelu(x) - exact).max() < 1e-6
    tanh_form = 0.5 * x * (1 + np.tanh(math.sqrt(2 / math.pi) * (x + 0.044715 * x ** 3)))
    assert np.abs(tanh_form - exact).max() > 1e-4  # the approximation BERT does not use is measurably different


def _write_safetensors(path: Path, tensors: dict[str, np.ndarray], extra: dict | None = None) -> None:
    names = {"float32": "F32", "int64": "I64"}
    header, blobs, at = {"__metadata__": {"format": "pt"}}, [], 0
    for name, arr in tensors.items():
        raw = np.ascontiguousarray(arr).tobytes()
        header[name] = {"dtype": names[str(arr.dtype)], "shape": list(arr.shape), "data_offsets": [at, at + len(raw)]}
        blobs.append(raw)
        at += len(raw)
    header.update(extra or {})
    head = json.dumps(header).encode()
    head += b" " * (-len(head) % 8)
    path.write_bytes(len(head).to_bytes(8, "little") + head + b"".join(blobs))


def test_safetensors_are_read_as_memory_mapped_arrays(tmp_path):
    f = tmp_path / "m.safetensors"
    a = np.arange(12, dtype=np.float32).reshape(3, 4)
    _write_safetensors(f, {"a": a, "ids": np.arange(5, dtype=np.int64)},
                       extra={"half": {"dtype": "BF16", "shape": [1], "data_offsets": [0, 2]}})
    got = minilm.read_safetensors(f)
    assert np.array_equal(got["a"], a) and got["ids"].dtype == np.int64 and "half" not in got
    assert not got["a"].flags.writeable
    bad = tmp_path / "bad.safetensors"
    bad.write_bytes((10 ** 9).to_bytes(8, "little") + b"{}")
    with pytest.raises(ValueError):
        minilm.read_safetensors(bad)
    short = tmp_path / "short.safetensors"
    _write_safetensors(short, {"a": a}, extra={"b": {"dtype": "F32", "shape": [100], "data_offsets": [0, 400]}})
    with pytest.raises(ValueError):
        minilm.read_safetensors(short)


def test_a_weight_that_is_not_float32_is_refused():
    w = tiny_weights()
    w["embeddings.LayerNorm.weight"] = w["embeddings.LayerNorm.weight"].astype(np.float16)
    with pytest.raises(ValueError):
        minilm.MiniLM(w, TINY, _WordTokens(), max_len=16)


def _snapshot(tmp_path: Path, **override) -> Path:
    folder = tmp_path / "hub" / "models--org--tiny" / "snapshots" / "abc"
    (folder / "1_Pooling").mkdir(parents=True)
    (folder.parents[1] / "refs").mkdir()
    (folder.parents[1] / "refs" / "main").write_text("abc")
    files = {"config.json": TINY, "sentence_bert_config.json": {"max_seq_length": 16, "do_lower_case": False},
             "modules.json": [{"idx": 0, "name": "0", "path": "", "type": minilm.MODULES[0]},
                              {"idx": 1, "name": "1", "path": "1_Pooling", "type": minilm.MODULES[1]},
                              {"idx": 2, "name": "2", "path": "2_Normalize", "type": minilm.MODULES[2]}],
             "1_Pooling/config.json": {"word_embedding_dimension": 8, "pooling_mode_mean_tokens": True},
             "config_sentence_transformers.json": {"prompts": {}, "default_prompt_name": None}}
    files.update(override)
    for name, content in files.items():
        (folder / name).write_text(json.dumps(content))
    _write_safetensors(folder / "model.safetensors", tiny_weights())
    return folder


def test_the_snapshot_is_found_where_huggingface_hub_puts_it(tmp_path, monkeypatch):
    folder = _snapshot(tmp_path)
    for var in ("SENTENCE_TRANSFORMERS_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "HF_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))
    assert minilm.snapshot("org/tiny") == folder
    monkeypatch.delenv("HF_HUB_CACHE")
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    assert minilm.snapshot("org/tiny") == folder
    assert minilm.snapshot("org/other") is None


@pytest.mark.parametrize("override, why", [
    ({"1_Pooling/config.json": {"pooling_mode_cls_token": True}}, "pooling"),
    ({"1_Pooling/config.json": {"pooling_mode_mean_tokens": True, "pooling_mode_max_tokens": True}}, "pooling"),
    ({"config.json": dict(TINY, hidden_act="gelu_new")}, "activation"),
    ({"config.json": dict(TINY, model_type="roberta")}, "model type"),
    ({"config.json": dict(TINY, position_embedding_type="relative_key")}, "positions"),
    ({"sentence_bert_config.json": {"max_seq_length": 16, "do_lower_case": True}}, "lowercases"),
    ({"config_sentence_transformers.json": {"prompts": {"query": "query: "}, "default_prompt_name": "query"}}, "prompt"),
    ({"modules.json": [{"path": "", "type": minilm.MODULES[0]}, {"path": "1_Pooling", "type": minilm.MODULES[1]}]},
     "modules"),
])
def test_a_model_it_would_not_run_exactly_is_left_to_sentence_transformers(tmp_path, override, why):
    assert why in minilm.unsupported(_snapshot(tmp_path, **override))


def test_the_model_this_module_runs_is_accepted(tmp_path):
    assert minilm.unsupported(_snapshot(tmp_path)) is None


class _Fast:
    dim = 384

    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(len(texts))
        return np.ones((len(texts), 384), dtype=np.float32) / math.sqrt(384)


class _Torch:
    loads = 0

    def __init__(self, name, device="cpu"):
        type(self).loads += 1

    def get_embedding_dimension(self):
        return 384

    def encode(self, texts, **kw):
        return np.zeros((len(texts), 384), dtype=np.float32)


def _embedder(monkeypatch, fast, *, torch_installed: bool):
    monkeypatch.setattr(minilm, "load", lambda model: fast)
    if torch_installed:
        _Torch.loads = 0
        monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=_Torch))
    else:
        monkeypatch.setitem(sys.modules, "sentence_transformers", None)  # import fails, as without the extra
        monkeypatch.setattr(embed, "_st_installed", lambda: False)
    return embed.SentenceEmbedder()


def test_a_question_runs_in_numpy_and_never_loads_sentence_transformers(monkeypatch):
    fast = _Fast()
    e = _embedder(monkeypatch, fast, torch_installed=True)
    assert e.embed(["what did I decide about the lease?"]).shape == (1, 384)
    assert e.runtime == "numpy" and fast.calls == [1] and _Torch.loads == 0
    e.embed(["x"] * embed.FAST_MAX)
    assert e.runtime == "numpy" and _Torch.loads == 0


def test_a_big_batch_goes_to_sentence_transformers_where_it_is_installed(monkeypatch):
    fast = _Fast()
    e = _embedder(monkeypatch, fast, torch_installed=True)
    e.embed(["x"] * (embed.FAST_MAX + 1))
    assert e.runtime == "sentence-transformers" and _Torch.loads == 1 and fast.calls == []


def test_a_big_batch_stays_in_numpy_without_sentence_transformers(monkeypatch):
    fast = _Fast()
    e = _embedder(monkeypatch, fast, torch_installed=False)
    assert e.embed(["x"] * 200).shape == (200, 384)
    assert e.runtime == "numpy" and fast.calls == [200]


def test_without_either_runtime_the_error_names_the_extra(monkeypatch):
    e = _embedder(monkeypatch, "the tokenizers library is not installed", torch_installed=False)
    monkeypatch.setattr(embed, "_model_cached", lambda model: True)
    with pytest.raises(embed.EmbedderUnavailable, match="semantic"):
        e.embed(["q"])
    assert e.fast_unavailable == "the tokenizers library is not installed"


def test_the_view_loads_the_embedder_before_meaning_space_and_survives_one_that_fails():
    import queue
    order = []

    class Emb:
        def __init__(self, fail):
            self.fail = fail

        def embed(self, texts):
            order.append("embed")
            if self.fail:
                raise embed.EmbedderUnavailable("no")

    for fail in (False, True):
        order.clear()
        rt = types.SimpleNamespace(ci=types.SimpleNamespace(embedder=Emb(fail)),
                                   field=lambda: order.append("field") or {"entities": []})
        events = queue.Queue()
        tui._warm(rt, events)
        assert order == ["embed", "field"] and events.get_nowait()[0] == "field"


_SNAP = minilm.snapshot(embed.DEFAULT_SEMANTIC_MODEL)
_REAL = _SNAP is not None and importlib.util.find_spec("tokenizers") is not None
HARD = ["", "a", "Hello, world!", "Café crème brûlée naïve façade résumé", "東京で寿司を食べた 我喜欢喝茶",
        "emoji 🚀🔥 test ✅", "def f(x):\n    return x**2  # code\tand\ttabs", "The quick brown fox jumps. " * 120,
        "Dr. O'Neil's appointment is at 3:45pm on 12/18/2026: bring $120.50 & ID #A-77.", "x" * 2000,
        "​ zero width   nbsp ﻿ bom", "  multiple   spaces\n\n\nand newlines  ", "Привет мир"]


@pytest.mark.skipif(not _REAL or importlib.util.find_spec("sentence_transformers") is None,
                    reason="needs the cached model, tokenizers and sentence-transformers")
def test_the_real_model_gives_sentence_transformers_vectors(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    fast = minilm.load(embed.DEFAULT_SEMANTIC_MODEL)
    assert not isinstance(fast, str), fast
    from sentence_transformers import SentenceTransformer
    st = SentenceTransformer(embed.DEFAULT_SEMANTIC_MODEL, device="cpu")
    mine = fast.embed(HARD)
    ref = st.encode(HARD, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    assert float((mine * ref).sum(1).min()) > 0.99999
    rng = np.random.default_rng(3)
    words = "the a of my lease car rent doctor paper claim Austin model routing memory budget invoice".split()
    corpus = [" ".join(rng.choice(words, size=int(rng.integers(3, 40)))) for _ in range(200)]
    mc, rc = fast.embed(corpus), st.encode(corpus, normalize_embeddings=True, show_progress_bar=False)
    for q in ("the doctor and the rent invoice", "Austin lease", "memory routing budget"):
        a = np.argsort(-(mc @ fast.embed([q])[0]))[:10]
        b = np.argsort(-(rc @ st.encode([q], normalize_embeddings=True, show_progress_bar=False)[0]))[:10]
        assert list(a) == list(b)


@pytest.mark.skipif(not _REAL, reason="needs the cached model and tokenizers")
def test_a_question_embeds_without_importing_torch():
    env = {k: v for k, v in os.environ.items() if k != "PCIM_EMBEDDER"}
    env["PYTHONPATH"] = str(REPO / "src")
    code = ("import sys, time; t = time.perf_counter(); from pcim.embed import SentenceEmbedder; e = SentenceEmbedder(); "
            "v = e.embed(['what did I decide about the lease renewal?']); "
            "print(e.runtime, v.shape[1], 'torch' in sys.modules, 'sentence_transformers' in sys.modules, "
            "round(time.perf_counter() - t, 2))")
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    runtime, dim, torch_loaded, st_loaded, seconds = r.stdout.split()
    assert (runtime, dim, torch_loaded, st_loaded) == ("numpy", "384", "False", "False")
    assert float(seconds) < 2.0 and r.stderr == ""
