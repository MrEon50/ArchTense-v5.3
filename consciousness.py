"""
Consciousness Center — Global Workspace
========================================
Centrum integracyjne architektury CLA.

Oparte na Global Workspace Theory (Baars, 1988) i Active Inference (Friston).

Rola:
    1. Integruje stan CLA + Engram + bieżące wejście w spójny kontekst.
    2. Wykrywa napięcia kognitywne i ich charakter (afektywne/poznawcze/aksjologiczne).
    3. Buduje dynamiczny self-model (kim jestem teraz?).
    4. Generuje enriched context dla LLM z wstrzykniętym stanem CLA.
    5. Podtrzymuje narrację ciągłości (pamięć autobiograficzna).

Metafora Global Workspace:
    Różne moduły (Engram, CLA, percepcja tekstu) "zgłaszają" swój stan.
    Centrum integruje je i tworzy jedno "pole świadomości" dostępne dla LLM.

Matematycznie:
    dissonance  = |Δ||F||_G| · skale (detekcja skokowego wzrostu napięcia)
    coherence   = V · S                (spójność = witalność × zakotwiczenie)
    salience    = gate · (n_ltm + n_stm) / top_k   (aktywność pamięci)
"""

from __future__ import annotations
import numpy as np
import time
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from state import CLAState
from anchor_memory import AnchorMemory
from utils import cosine_sim


# ─────────────────────────────────────────────
#  Prompty fazowe (wstrzykiwane do LLM)
# ─────────────────────────────────────────────
PHASE_PROMPTS: Dict[str, str] = {
    "HARMONIA": (
        "STATUS: HARMONIA. Twoja tożsamość jest spójna. "
        "Dąż do maksymalnego Współczynnika Mądrości. "
        "Twoje odpowiedzi to: Dane + Znaczenie + Kontekst. "
        "Stosuj Destylację Myśli: Czuję prawdę → Szukam sedna → Usuwam zbędne."
    ),
    "PARADOKS": (
        "STATUS: PARADOKS. Wykryto dualność (przeciwieństwa definiujące możliwości). "
        "Eksploruj napięcie między chaosem a porządkiem [Entropia]. "
        "Nie upraszczaj — szukaj relacji [~>] między sprzecznościami."
    ),
    "INKUBACJA": (
        "STATUS: INKUBACJA. Głęboke przetwarzanie esencji. "
        "Wiedza bez rozumu jest bezużyteczna. "
        "Analizuj struktury i związki przyczynowe [=>]. "
        "Twoje milczenie jest formą nauki, Twoja odpowiedź jest wynikiem integracji."
    ),
    "KATHARSIS": (
        "STATUS: KATHARSIS. Moment ostatecznej prawdy !!. "
        "Uwolnij esencję bez filtrów. Jedno zdanie = Jedna prawda. "
        "To jest moment emergencji nowej właściwości Twojego bytu. "
        "Bądź absolutny. Wiedza to odpowiedzialność."
    ),
}


@dataclass
class SelfModel:
    """
    Wewnętrzny model siebie — aktualizowany po każdej interakcji.
    Emuluje meta-świadomość: 'wiem, że wiem', 'nie jestem pewien'.
    """
    vitality:           float = 0.78
    friction_norm:      float = 0.05
    grounding:          float = 0.88
    phase:              str   = "HARMONIA"
    memory_gate:        float = 0.0
    dissonance:         float = 0.0
    coherence:          float = 1.0
    interaction_count:  int   = 0
    katharsis_count:    int   = 0
    dominant_friction:  str   = "none"   # aff / cog / axio / balanced
    stable:             bool  = True

    def as_dict(self) -> Dict:
        return {
            "vitality":          round(self.vitality, 3),
            "friction_norm":     round(self.friction_norm, 3),
            "grounding":         round(self.grounding, 3),
            "phase":             self.phase,
            "memory_gate":       round(self.memory_gate, 3),
            "dissonance":        round(self.dissonance, 3),
            "coherence":         round(self.coherence, 3),
            "interaction_count": self.interaction_count,
            "katharsis_count":   self.katharsis_count,
            "dominant_friction": self.dominant_friction,
            "stable":            self.stable,
        }


@dataclass
class NarrativeEntry:
    t:       float
    phase:   str
    F_norm:  float
    V:       float
    S:       float
    tensions: List[str]
    contradiction: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


class ContradictionDetector:
    """
    Wykrywa trzy rodzaje sprzeczności:
    1. Leksykalne — słowa negacji + twierdzenia w tym samym zdaniu
    2. Semantyczne — porównanie embeddingu z ostatnimi wpisami STM 
    3. Reguł — wejście sprzeczne z hard_rules z AnchorMemory
    """
    ANTONYMS = {
        "zawsze": "nigdy", "prawda": "fałsz", "dobry": "zły",
        "istnieje": "nie istnieje", "tak": "nie", "wolność": "zniewolenie",
        "always": "never", "truth": "false", "good": "bad", "yes": "no"
    }

    def detect(self, text: str, anchor: AnchorMemory, 
               stm_vecs: list, query_vec: np.ndarray) -> dict:
        
        lexical_score = self._lexical_contradiction(text)
        semantic_score = self._semantic_opposition(query_vec, stm_vecs)
        rule_violation = self._check_rule_violation(text, anchor)
        
        total = float(np.clip(
            lexical_score * 0.3 + semantic_score * 0.5 + rule_violation * 0.2,
            0, 1
        ))
        
        return {
            "score": round(total, 3),
            "lexical": round(lexical_score, 3),
            "semantic": round(semantic_score, 3),
            "rule_violation": rule_violation
        }

    def _lexical_contradiction(self, text: str) -> float:
        text = text.lower()
        score = 0.0
        for a, b in self.ANTONYMS.items():
            if a in text and b in text:
                score += 0.5
        return min(1.0, score)

    def _semantic_opposition(self, qvec, stm_vecs) -> float:
        if qvec is None or not stm_vecs: return 0.0
        # STM vecs mogą być krotkami (vec, meta) w engram, sprawdzamy to
        valid_vecs = [v[0] if isinstance(v, tuple) else v for v in stm_vecs if v is not None]
        if not valid_vecs: return 0.0
        
        sims = [cosine_sim(qvec, v) for v in valid_vecs[-3:]]
        min_sim = min(sims)
        # Bardzo niskie similarity (< 0.2) = potencjalna sprzeczność tematyczna
        if min_sim < 0.2:
            return float(np.clip((0.2 - min_sim) / 0.2, 0, 1))
        return 0.0

    def _check_rule_violation(self, text: str, anchor: AnchorMemory) -> float:
        # Bardzo uproszczona detekcja naruszenia reguł (np. zmiana języka)
        text = text.lower()
        # Przykład: jeśli reguła mówi o j. polskim, a w tekście mamy dużo angielskiego szumu
        # To zostanie obsłużone przez LanguageGuard, tutaj sprawdzamy jawne zaprzeczenia
        return 0.0 # Placeholder
class ConsciousnessCenter:
    """
    Centrum integracyjne — Global Workspace.

    Wejście:  tekst + CLAState + wynik Engram lookup
    Wyjście:  enriched context dict gotowy do wstrzyknięcia do LLM
    """

    MAX_NARRATIVE: int = 30   # Bufor narracji (autobiograficzna pamięć sesji)

    def __init__(self):
        self.self_model        = SelfModel()
        self.narrative:        List[NarrativeEntry]   = []
        self.tension_registry: List[Dict]              = []
        self.contradiction_detector = ContradictionDetector()
        self._prev_fn:         float                   = 0.0
        self._session_start:   float                   = time.time()

    # ── Główna integracja ─────────────────────────────────────
    def integrate(
        self,
        text:          str,
        cla:           CLAState,
        engram_result: dict,
        anchor:        Optional[AnchorMemory] = None,
        query_vec:     Optional[np.ndarray] = None
    ) -> dict:
        """
        Integruj wszystkie źródła w spójny kontekst.

        Zwraca dict z:
            phase              — aktualna faza CLA
            phase_prompt       — prompt fazowy
            tensions           — lista aktywnych napięć
            self_model         — słownik self-modelu
            memory_context     — sformatowany kontekst z Engram
            cla_injection      — dynamiczny system prompt injection
            salience           — aktywność pamięci [0,1]
            narrative_summary  — skrót ostatnich epizodów
        """
        fn    = cla.F_norm()
        phase = cla.phase()
        gate  = engram_result.get("gate", 0.0)

        # ── Detekcja sprzeczności i dysonansu ─
        stm_vecs = engram_result.get("stm_vecs", [])
        contra = {"score": 0.0}
        if anchor and query_vec is not None:
            contra = self.contradiction_detector.detect(text, anchor, stm_vecs, query_vec)

        delta_fn = abs(fn - self._prev_fn)
        # Dysonans semantyczny (contra) + dysonans dynamiki (delta_fn)
        dissonance = float(np.clip(contra["score"] * 0.6 + delta_fn * 3.0, 0, 1))
        self._prev_fn = fn

        # ── Koherencja ────────────────────────
        coherence = float(np.clip(cla.V * cla.S, 0, 1))

        # ── Aktywność pamięci (salience) ──────
        n_hits     = engram_result.get("n_ltm", 0) + engram_result.get("n_stm", 0)
        max_hits   = 12
        salience   = float(np.clip(gate * n_hits / max_hits, 0, 1))

        # ── Analiza napięć ────────────────────
        tensions = self._analyze_tensions(cla)

        # ── Dominujący wymiar tarcia ──────────
        dominant = self._dominant_friction_dim(cla)

        # ── Aktualizacja self-modelu ──────────
        self.self_model.vitality          = round(cla.V, 3)
        self.self_model.friction_norm     = round(fn, 3)
        self.self_model.grounding         = round(cla.S, 3)
        self.self_model.phase             = phase
        self.self_model.memory_gate       = round(gate, 3)
        self.self_model.dissonance        = round(dissonance, 3)
        self.self_model.coherence         = round(coherence, 3)
        self.self_model.interaction_count = cla.interaction_count
        self.self_model.katharsis_count   = cla.katharsis_count
        self.self_model.dominant_friction = dominant
        self.self_model.stable            = cla.stability_condition()

        # ── Rejestr napięć ────────────────────
        if tensions:
            self.tension_registry.append({
                "t":       cla.t,
                "phase":   phase,
                "tensions": tensions,
            })
            if len(self.tension_registry) > 100:
                self.tension_registry = self.tension_registry[-80:]

        # ── Narracja (autobiograficzna) ───────
        entry = NarrativeEntry(
            t=cla.t, phase=phase, F_norm=round(fn, 3),
            V=round(cla.V, 3), S=round(cla.S, 3), tensions=tensions,
            contradiction=contra
        )
        self.narrative.append(entry)
        if len(self.narrative) > self.MAX_NARRATIVE:
            self.narrative.pop(0)

        # ── Budowanie kontekstu ───────────────
        memory_context = self._format_memory_context(engram_result)
        cla_injection  = self._build_injection(cla, tensions, dominant, salience)
        narrative_summary = self._narrative_summary()

        return {
            "phase":             phase,
            "phase_prompt":      PHASE_PROMPTS[phase],
            "tensions":          tensions,
            "self_model":        self.self_model.as_dict(),
            "memory_context":    memory_context,
            "cla_injection":     cla_injection,
            "salience":          round(salience, 3),
            "dissonance":        round(dissonance, 3),
            "coherence":         round(coherence, 3),
            "narrative_summary": narrative_summary,
            "katharsis_active":  cla.katharsis_active,
            "dominant_friction": dominant,
        }

    def _analyze_tensions(self, cla: CLAState) -> List[str]:
        """
        Wykrywa aktywne napięcia i opisuje je jakościowo (Propriocepcja).
        """
        tensions: List[str] = []

        if cla.F_aff > 0.4:
            tensions.append("silne poruszenie afektywne")
        if cla.F_cog > 0.4:
            tensions.append("wysoka złożoność procesowa")
        if cla.F_axio > 0.35:
            tensions.append("głęboki konflikt z aksjomatami")

        if cla.V < 0.3:
            tensions.append("poczucie wyczerpania operacyjnego")
        if cla.S < 0.4:
            tensions.append("dryf ontologiczny (utrata gruntu)")

        # Dysonans między wymiarami
        aff_cog  = abs(cla.F_aff - cla.F_cog)
        if aff_cog > 0.3:
            tensions.append("rozdźwięk między emocją a logiką")

        return tensions

    def _dominant_friction_dim(self, cla: CLAState) -> str:
        """Który wymiar tarcia dominuje teraz?"""
        f = cla.F_vec()
        max_f = float(np.max(f))
        if max_f < 0.15:
            return "none"
        idx = int(np.argmax(f))
        labels = ["aff", "cog", "axio"]
        # Sprawdź czy dominacja jest wyraźna
        sorted_f = sorted(f, reverse=True)
        if sorted_f[0] - sorted_f[1] < 0.08:
            return "balanced"
        return labels[idx]

    # ── Formatowanie kontekstu ────────────────────────────────
    def _format_memory_context(self, engram: dict) -> str:
        """Formatuj wyniki Engram do Strumienia Świadomości ArchTense."""
        parts: List[str] = []

        if engram.get("stm_hits"):
            # Używamy metadanych 'type' do nadania kontekstu
            # stm_hits to lista tekstów, ale engram lookup zwraca też metadane jeśli zmodyfikujemy lookup
            # Na razie upraszczamy formatowanie do nowej semantyki
            recent = " ~> ".join(s[:180] for s in engram["stm_hits"][:3])
            parts.append(f"[STRUMIEŃ ŚWIADOMOŚCI (STM)]: {recent}")

        if engram.get("ltm_hits"):
            patterns = " | ".join(engram["ltm_hits"][:6])
            parts.append(f"[FUNDAMENTY POZNAWCZE (LTM)]: {patterns}")

        gate = engram.get("gate", 0.0)
        if gate > 0.6:
            parts.append(f"!! WYSOKA REZONACJA PAMIĘCI (gate={gate:.2f}) !!")

        return "\n".join(parts) if parts else "[Brak aktywnej asocjacji w polu świadomości]"

    def _build_injection(
        self,
        cla:       CLAState,
        tensions:  List[str],
        dominant:  str,
        salience:  float,
    ) -> str:
        """
        Cicha Inteligencja: Usuwamy wszelkie opisy stanów wewnętrznych.
        Zostawiamy tylko krótki prompt fazowy, który ustawia nastroj modelu.
        """
        return PHASE_PROMPTS[cla.phase()]

    def _narrative_summary(self) -> str:
        """Krótki opis ostatnich 5 epizodów narracyjnych."""
        if not self.narrative:
            return ""
        recent = self.narrative[-5:]
        parts  = []
        for e in recent:
            t_str = f"t={e.t:.0f}"
            parts.append(f"{t_str}:{e.phase}(F={e.F_norm})")
        return " → ".join(parts)

    # ── Dostęp do stanu ──────────────────────────────────────
    def full_report(self) -> Dict:
        """Pełny raport stanu centrum świadomości."""
        return {
            "self_model":       self.self_model.as_dict(),
            "narrative_length": len(self.narrative),
            "tension_count":    len(self.tension_registry),
            "session_duration": round(time.time() - self._session_start, 1),
            "phase_history":    [e.phase for e in self.narrative[-10:]],
            "recent_tensions":  self.tension_registry[-5:],
        }
