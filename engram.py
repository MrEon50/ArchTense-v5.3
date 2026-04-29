"""
Engram Memory System
====================
Asocjacyjna pamięć wzorców zaimplementowana jako RAG zbliżony do Engram.

Architektura:
    ┌─────────────────────────────────────────────────┐
    │  Input tokens                                   │
    │      ↓                                         │
    │  N-gram builder (n=1,2,3)                      │
    │      ↓                                         │
    │  Hash lookup  [O(1) per n-gram]                │
    │      ↓                                         │
    │  ┌─────────────────────────────────────┐       │
    │  │  LTM: Long-Term Memory (persistent) │       │
    │  │  hash_key → embedding vector        │       │
    │  │  running average update             │       │
    │  └──────────────────┬──────────────────┘       │
    │                     │                          │
    │  ┌──────────────────▼──────────────────┐       │
    │  │  STM: Short-Term Memory (deque)     │       │
    │  │  recent interactions + cos-sim      │       │
    │  └──────────────────┬──────────────────┘       │
    │                     ↓                          │
    │  Fusion: m_t = mean(LTM_vecs + STM_vecs)       │
    │      ↓                                         │
    │  Gate: α = σ(w_h·h + w_m·m + b)               │
    │      ↓                                         │
    │  h̃ = h + α·m_t   (fused representation)       │
    └─────────────────────────────────────────────────┘

Embeddingi:
    Bez zewnętrznych zależności: character n-gram hash projection
    (deterministyczne, wymiar 128, spójne między sesjami).
    Opcjonalnie: podłącz sentence-transformers przez EngramMemory.set_encoder().
"""

from __future__ import annotations
import hashlib
import json
import time
import numpy as np
from pathlib import Path
from collections import deque
from typing import List, Dict, Optional, Callable, Tuple
import urllib.request

NGRAM_SIZES: Tuple[int, ...] = (1, 2, 3)
DIM_DEFAULT: int = 128
OLLAMA_EMBED_URL: str = "http://localhost:11434/api/embeddings"


def ollama_embed(text: str, model: str = "mxbai-embed-large:latest") -> np.ndarray:
    """Używa lokalnego modelu Ollama do generowania wysokiej jakości semantycznych wektorów (np. 1024 wymiarów)."""
    payload = {"model": model, "prompt": text}
    req = urllib.request.Request(
        OLLAMA_EMBED_URL,
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.loads(response.read().decode('utf-8'))
            vec = np.array(result.get("embedding", []), dtype=np.float64)
            if vec.size == 0:
                return np.zeros(1024)
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 1e-9 else vec
    except Exception as e:
        print(f"[Engram] Błąd pobierania wektorów: {e}")
        return np.zeros(1024)


def char_ngram_embed(text: str, dim: int = DIM_DEFAULT) -> np.ndarray:
    """
    Deterministyczny embedding oparty na character n-gramach + hash projection.

    Algorytm:
        1. Tokenizuj i split na słowa.
        2. Dla każdego słowa wyciągnij char-gramy n=2,3,4.
        3. Każdy char-gram → SHA-256 → 2 indeksy (idx, sign).
        4. Akumuluj do wektora o rozmiarze dim.
        5. L2-normalizacja.

    Własności:
        - Identyczne teksty → identyczne wektory (deterministyczne).
        - Bliskie semantycznie teksty → bliskie wektory (częściowo).
        - Zero zewnętrznych zależności (pure Python + numpy).
        - Wymiar skalowalny (zalecane: 64–512).
    """
    vec = np.zeros(dim, dtype=np.float64)
    words = text.lower().split()
    if not words:
        return vec

    for word in words:
        for n in (2, 3, 4):
            for j in range(max(1, len(word) - n + 1)):
                gram = word[j: j + n]
                h = int(hashlib.sha256(gram.encode()).hexdigest(), 16)
                idx  = h % dim
                sign = 1 if (h >> 32) % 2 == 0 else -1
                vec[idx] += sign / (len(word) + 1)

    norm = np.linalg.norm(vec)
    return vec / norm if norm > 1e-9 else vec

from utils import cosine_sim


class EngramMemory:
    """
    Dwuwarstwowa pamięć asocjacyjna: STM (deque) + LTM (persistent hash store).

    Parametry:
        dim              — wymiar wektora embeddingu
        short_term_size  — maksymalna pojemność STM
        long_term_path   — ścieżka do pliku JSON z LTM
        encoder          — opcjonalna zewnętrzna funkcja embeddingu
    """

    def __init__(
        self,
        dim:             int           = DIM_DEFAULT,
        short_term_size: int           = 16,
        long_term_path:  Optional[Path]= None,
        encoder:         Optional[Callable[[str], np.ndarray]] = None,
    ):
        self.dim             = dim
        self.long_term_path  = long_term_path or Path("engram_ltm.json")
        self._encoder        = encoder or (lambda t: char_ngram_embed(t, dim))

        # ── Short-Term Memory ──────────────────
        self.stm: deque = deque(maxlen=short_term_size)

        self._ltm_store: Dict[str, List[float]] = {}
        self._ltm_meta:  Dict[str, dict]         = {}
        self._load_ltm()

        # ── Gate Configuration (Phase-Aware) ───
        self.config_path = Path("engram_config.json")
        self.phase_profiles = {
            "HARMONIA":  {"breadth": 0.7, "depth": 0.3},
            "PARADOKS":  {"breadth": 0.4, "depth": 0.6},
            "INKUBACJA": {"breadth": 0.2, "depth": 0.8},
            "KATHARSIS": {"breadth": 0.0, "depth": 1.0}
        }
        self._load_config()

        # ── Gate weights ───────────────────────
        # α = σ(w_h · h_norm + w_m · m_norm + b)
        rng = np.random.default_rng(42)
        self._gate_w_h: np.ndarray = rng.normal(0, 0.01, dim)
        self._gate_w_m: np.ndarray = rng.normal(0, 0.01, dim)
        self._gate_b:   float      = 0.0

        # ── Statystyki ─────────────────────────
        self.total_lookups:  int = 0
        self.total_stm_hits: int = 0
        self.total_ltm_hits: int = 0

    def _load_config(self):
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    self.phase_profiles = cfg.get("PHASE_GATE_PROFILE", self.phase_profiles)
            except Exception as e:
                print(f"[Engram] Błąd ładowania configu: {e}")

    # ── Encoder ───────────────────────────────────────────────
    def set_encoder(self, fn: Callable[[str], np.ndarray]) -> None:
        """Podłącz zewnętrzny model (np. sentence-transformers)."""
        self._encoder = fn

    def embed(self, text: str) -> np.ndarray:
        vec = self._encoder(text)
        vec = np.asarray(vec, dtype=np.float64)
        if vec.shape[0] != self.dim:
            # Jeśli podłączyliśmy Ollamę z np. wymiarem 1024 a dim jest inne, nadpisujemy wymiar
            if self.total_lookups == 0 and len(self.stm) == 0:
                self.dim = vec.shape[0]
                rng = np.random.default_rng(42)  # Deterministyczny seed
                self._gate_w_h = rng.normal(0, 0.01, self.dim)
                self._gate_w_m = rng.normal(0, 0.01, self.dim)
            out = np.zeros(self.dim, dtype=np.float64)
            n = min(vec.shape[0], self.dim)
            out[:n] = vec[:n]
            vec = out
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 1e-9 else vec

    # ── N-gram utils ──────────────────────────────────────────
    def _tokenize(self, text: str) -> List[str]:
        import re
        tokens = re.findall(r"\b\w+\b", text.lower())
        return tokens

    def _build_ngrams(self, tokens: List[str]) -> List[Tuple[str, ...]]:
        ngrams: List[Tuple] = []
        for n in NGRAM_SIZES:
            for i in range(max(0, len(tokens) - n + 1)):
                ngrams.append(tuple(tokens[i: i + n]))
        return ngrams

    def _hash_ngram(self, ngram: Tuple[str, ...]) -> str:
        key = "_".join(ngram)
        return hashlib.md5(key.encode()).hexdigest()[:14]

    # ── Zapis do pamięci ──────────────────────────────────────
    def encode_to_stm(self, text: str, metadata: Optional[dict] = None) -> None:
        """Dodaj interakcję do pamięci krótkoterminowej + aktualizuj LTM."""
        vec = self.embed(text)
        entry = {
            "text":      text[:600],
            "vector":    vec,
            "timestamp": time.time(),
            "meta":      metadata or {},
        }
        self.stm.append(entry)
        # Propaguj wzorce n-gramowe do LTM
        tokens = self._tokenize(text)
        self._update_ltm(tokens, vec)

    def _update_ltm(self, tokens: List[str], text_vec: np.ndarray) -> None:
        """
        Aktualizacja LTM: running average embeddingów całego kontekstu (zdania).
        Wzorzec częstszy → bardziej ugruntowany wektor kontekstowy.
        Zamiast generować embedding dla każdego n-gramu z Ollama (co zawiesza serwer),
        n-gram dziedziczy wektor swojego pełnego kontekstu.
        """
        for ng in self._build_ngrams(tokens):
            key     = self._hash_ngram(ng)
            ng_text = " ".join(ng)
            ng_vec  = text_vec  # Zoptymalizowane: używamy wektora całego tekstu jako kontekstu n-gramu

            if key in self._ltm_store:
                old_vec = np.asarray(self._ltm_store[key])
                count   = self._ltm_meta[key]["count"]
                # Running average: μ_n = (μ_{n-1}·(n-1) + x) / n
                new_vec = (old_vec * count + ng_vec) / (count + 1)
                nn = np.linalg.norm(new_vec)
                new_vec = new_vec / nn if nn > 1e-9 else new_vec
                self._ltm_store[key] = new_vec.tolist()
                self._ltm_meta[key]["count"]     += 1
                self._ltm_meta[key]["last_seen"]  = time.time()
            else:
                self._ltm_store[key] = ng_vec.tolist()
                self._ltm_meta[key]  = {
                    "text":      ng_text,
                    "count":     1,
                    "created":   time.time(),
                    "last_seen": time.time(),
                }

    # ── Główny lookup ────────────────────────────────────────
    def lookup(
        self,
        query:       str,
        phase:       str   = "HARMONIA",
        top_k_stm:   int   = 4,
        top_k_ltm:   int   = 8,
        stm_thresh:  float = 0.10,
    ) -> dict:
        """
        Engram lookup dla zapytania tekstowego.

        Kroki:
            1. Embeduj zapytanie → h.
            2. LTM: n-gram hashing → O(1) trafienia.
            3. STM: cosine similarity → top-k najnowszych.
            4. Fuzja: m_t = mean(wszystkie wektory).
            5. Gate: α = σ(dot products + bias).
            6. Fused: h̃ = h + α·m_t.

        Zwraca dict z:
            m_t         — surowy wektor pamięci
            gate        — wartość bramki [0,1]
            fused       — h̃ (do systemu)
            ltm_hits    — teksty n-gramów z LTM
            stm_hits    — teksty z STM
            query_vec   — embedding zapytania
            n_ltm, n_stm— liczba trafionych wpisów
        """
        self.total_lookups += 1
        h = self.embed(query)
        tokens = self._tokenize(query)

        # ── Dynamiczne dostosowanie parametrów fazowych ──
        profile = self.phase_profiles.get(phase, self.phase_profiles["HARMONIA"])
        breadth = profile["breadth"]
        depth   = profile["depth"]
        
        # W fazie KATHARSIS lub INKUBACJA zawężamy top_k (selekcja esencji)
        adj_ltm = max(1, int(top_k_ltm * breadth + 2 * depth))
        adj_stm = max(1, int(top_k_stm * breadth + 1 * depth))

        # ── LTM lookup ────────────────────────
        ltm_vecs: List[np.ndarray] = []
        ltm_hits: List[str]        = []
        for ng in self._build_ngrams(tokens):
            key = self._hash_ngram(ng)
            if key in self._ltm_store:
                vec = np.asarray(self._ltm_store[key])
                ltm_vecs.append(vec)
                ltm_hits.append(self._ltm_meta[key]["text"])
        # Ogranicz do adj_ltm
        ltm_vecs = ltm_vecs[:adj_ltm]
        ltm_hits = ltm_hits[:adj_ltm]
        self.total_ltm_hits += len(ltm_vecs)

        # ── STM lookup ────────────────────────
        stm_vecs:  List[np.ndarray] = []
        stm_texts: List[str]        = []
        if self.stm:
            scored = [
                (cosine_sim(h, e["vector"]), e)
                for e in self.stm
            ]
            scored.sort(key=lambda x: -x[0])
            for sim, entry in scored[:adj_stm]:
                if sim >= stm_thresh:
                    stm_vecs.append(entry["vector"])
                    stm_texts.append(entry["text"][:200])
        self.total_stm_hits += len(stm_vecs)

        # ── Fuzja ────────────────────────────
        all_vecs = ltm_vecs + stm_vecs
        if not all_vecs:
            return {
                "m_t":       np.zeros(self.dim),
                "gate":      0.0,
                "fused":     h,
                "ltm_hits":  ltm_hits,
                "stm_hits":  stm_texts,
                "stm_vecs":  [],
                "query_vec": h,
                "n_ltm":     0,
                "n_stm":     0,
                "memory_active": False,
            }

        m_t = np.mean(all_vecs, axis=0)
        nn  = np.linalg.norm(m_t)
        m_t = m_t / nn if nn > 1e-9 else m_t

        # ── Gate α ───────────────────────────
        # α = σ(w_h·h + w_m·m + b)
        score = (
            float(np.dot(self._gate_w_h, h))
            + float(np.dot(self._gate_w_m, m_t))
            + self._gate_b
        )
        gate = float(1.0 / (1.0 + np.exp(-np.clip(score, -20, 20))))

        # Boost gate gdy znaleziono dużo trafień
        gate = float(np.clip(gate + 0.3 * len(all_vecs) / (top_k_ltm + top_k_stm), 0, 1))

        # ── Fused representation ─────────────
        # h̃ = h + α·m_t
        fused = h + gate * m_t
        fn    = np.linalg.norm(fused)
        fused = fused / fn if fn > 1e-9 else fused

        return {
            "m_t":           m_t,
            "gate":          round(gate, 4),
            "fused":         fused,
            "ltm_hits":      ltm_hits,
            "stm_hits":      stm_texts,
            "stm_vecs":      stm_vecs,
            "query_vec":     h,
            "n_ltm":         len(ltm_vecs),
            "n_stm":         len(stm_vecs),
            "memory_active": True,
        }

    # ── Konsolidacja episodyczna ──────────────────────────────
    def consolidate(self, summary: str, kind: str = "summary") -> None:
        """
        Zapisz skondensowaną pamięć episodyczną.
        Emuluje biologiczną konsolidację: surowe epizody → streszczenia.
        """
        self.encode_to_stm(summary, metadata={"kind": kind, "consolidated": True})

    # ── Persystencja ─────────────────────────────────────────
    def save_ltm(self) -> None:
        data = {
            "version":    "1.0",
            "dim":        self.dim,
            "created":    time.time(),
            "store":      self._ltm_store,
            "meta":       self._ltm_meta,
            "stats": {
                "lookups":   self.total_lookups,
                "ltm_hits":  self.total_ltm_hits,
                "stm_hits":  self.total_stm_hits,
            },
        }
        with open(self.long_term_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def _load_ltm(self) -> None:
        if not self.long_term_path.exists():
            return
        try:
            with open(self.long_term_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Sprawdź zgodność wymiaru
            if isinstance(data, dict) and data.get("dim", self.dim) == self.dim:
                self._ltm_store = data.get("store", {})
                self._ltm_meta  = data.get("meta", {})
        except (json.JSONDecodeError, IOError):
            pass  # Zacznij od pustej pamięci

    def clear_stm(self) -> None:
        """Wyczyść pamięć krótkoterminową (reset sesji)."""
        self.stm.clear()

    def clear_all(self) -> None:
        """Usuń całą pamięć (factory reset)."""
        self.stm.clear()
        self._ltm_store.clear()
        self._ltm_meta.clear()
        if self.long_term_path.exists():
            self.long_term_path.unlink()

    @property
    def stats(self) -> Dict:
        top_patterns = sorted(
            self._ltm_meta.items(),
            key=lambda x: x[1].get("count", 0),
            reverse=True
        )[:5]
        return {
            "ltm_entries":    len(self._ltm_store),
            "stm_size":       len(self.stm),
            "stm_capacity":   self.stm.maxlen,
            "total_lookups":  self.total_lookups,
            "total_ltm_hits": self.total_ltm_hits,
            "total_stm_hits": self.total_stm_hits,
            "top_patterns": [
                {"text": v["text"], "count": v["count"]}
                for _, v in top_patterns
            ],
        }
