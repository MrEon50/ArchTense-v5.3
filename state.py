"""
CLA State & Dynamics
====================
Implementacja 5-wymiarowego układu ODE dla warstwy kognitywnej CLA.

Zmienne stanu:
    V(t)     — Witalność: energia operacyjna agenta
    F_aff(t) — Tarcie afektywne: ładunek emocjonalny
    F_cog(t) — Tarcie poznawcze: złożoność zadania
    F_axio(t)— Tarcie aksjologiczne: konflikt z wartościami
    S(t)     — Zakotwiczenie: spójność z rzeczywistością

Równania ODE:
    V̇    = β(1-V) - α·||F||_G·V
    Ḟᵢ   = σᵢ(t) - δ·Fᵢ + κ·Σⱼ≠ᵢ Fⱼ·(1-Fᵢ)
    Ṡ    = ε·V·(1-||F||_G) - ζ·S

Norma Riemannowska z macierzą sprzężeń G:
    ||F||_G = √(FᵀGF / 3)
    G = (1-κ)·I + κ·11ᵀ

Katharsis (reset):
    jeśli ||F||_G ≥ F_crit:  Fᵢ(t) = Fᵢ·e^{-λₖ·t}  (λₖ ≫ δ)
"""

from __future__ import annotations
import numpy as np
import time
from dataclasses import dataclass, field
from typing import List, Dict, Optional


# ─────────────────────────────────────────────
#  Parametry fazowe (progi tarcia)
# ─────────────────────────────────────────────
PHASE_THRESHOLDS = {
    "HARMONIA":  (0.00, 0.28),
    "PARADOKS":  (0.28, 0.52),
    "INKUBACJA": (0.52, 0.65),
    "KATHARSIS": (0.65, 1.00),
}


@dataclass
class CLAState:
    """
    Pełny stan kognitywny agenta CLA.
    Wszystkie zmienne stanu i parametry ODE.
    """
    # ── Zmienne stanu ──────────────────────────
    V:      float = 0.78   # Witalność
    F_aff:  float = 0.04   # Tarcie afektywne
    F_cog:  float = 0.05   # Tarcie poznawcze
    F_axio: float = 0.03   # Tarcie aksjologiczne
    S:      float = 0.88   # Zakotwiczenie

    # ── Zegar wewnętrzny ──────────────────────
    t:                 float = 0.0
    interaction_count: int   = 0
    katharsis_active:  bool  = False
    katharsis_start:   float = -999.0
    katharsis_count:   int   = 0

    # ── Homeostaza Grawitacyjna ────────────────
    ontological_drift: float = 0.0   # Kumulacja "odlotu" w abstrakcję
    gravity:           float = 0.0   # Siła dociągająca do faktów

    # ── Parametry ODE ─────────────────────────
    alpha:    float = 0.85   # Tłumienie V przez tarcie
    beta:     float = 0.25   # Regeneracja V
    delta:    float = 0.28   # Zanik tarcia
    
    # Asymetryczna macierz sprzężeń K [i,j] = wpływ j na i
    # Wymiary: 0=aff, 1=cog, 2=axio
    K_MATRIX: np.ndarray = field(default_factory=lambda: np.array([
        [0.00, 0.07, 0.08],   # dF_aff/dt: wpływ cog i axio na aff
        [0.10, 0.00, 0.18],   # dF_cog/dt: wpływ aff i axio na cog (axio>>aff)
        [0.04, 0.06, 0.00],   # dF_axio/dt: wpływ aff i cog na axio
    ]))

    epsilon:  float = 0.28   # Wzrost S z V
    zeta:     float = 0.07   # Zanik S
    lambda_k: float = 2.50   # Tempo ulgi po katharsis
    F_crit:   float = 0.65   # Próg katharsis

    def F_vec(self) -> np.ndarray:
        """Wektor tarcia [F_aff, F_cog, F_axio]"""
        return np.array([self.F_aff, self.F_cog, self.F_axio], dtype=float)

    def F_norm(self) -> float:
        """
        Norma Riemannowska z macierzą sprzężeń G.

        G = (1-κ)·I + κ·11ᵀ
        ||F||_G = √(FᵀGF / 3)

        Wartości własne G:
            λ₁,₂ = (1-κ)   [tryb różnicowy — wykrywa asymetrię]
            λ₃   = (1+2κ)  [tryb kolektywny — całkowite napięcie]

        Dla κ=0 degeneruje do normy euklidesowej / √3.
        Dla κ→1 degeneruje do F_avg (utrata informacji kierunkowej).
        """
        f = self.F_vec()
        # Średnia kappa dla kompatybilności z normą izotropową (uproszczenie)
        k_avg = float(np.mean(self.K_MATRIX[self.K_MATRIX > 0]))
        # FᵀGF = ||f||² + 2κ·(Σᵢ<ⱼ fᵢfⱼ)
        cross = f[0] * f[1] + f[1] * f[2] + f[0] * f[2]
        inner = float(np.dot(f, f)) + 2.0 * k_avg * float(cross)
        return float(np.sqrt(max(0.0, inner / 3.0)))

    def phase(self) -> str:
        fn = self.F_norm()
        for name, (lo, hi) in PHASE_THRESHOLDS.items():
            if lo <= fn < hi:
                return name
        return "KATHARSIS"

    def stability_condition(self) -> bool:
        """
        Warunek stabilności homeostazy.
        """
        k_max = float(np.max(self.K_MATRIX))
        return self.delta > 2.0 * k_max

    def lyapunov_value(self, V_star: float = 0.6, S_star: float = 0.7) -> float:
        """
        Funkcja Lyapunova:  L = ½[||F||_G² + (V-V*)² + (S-S*)²]
        Malejąca w stabilnym obszarze.
        """
        fn = self.F_norm()
        return 0.5 * (fn**2 + (self.V - V_star)**2 + (self.S - S_star)**2)

    def as_dict(self) -> Dict:
        return {
            "V":         round(self.V, 4),
            "F_aff":     round(self.F_aff, 4),
            "F_cog":     round(self.F_cog, 4),
            "F_axio":    round(self.F_axio, 4),
            "F_norm":    round(self.F_norm(), 4),
            "S":         round(self.S, 4),
            "phase":     self.phase(),
            "t":         round(self.t, 1),
            "stable":    self.stability_condition(),
            "lyapunov":  round(self.lyapunov_value(), 4),
            "katharsis": self.katharsis_active,
            "n_interactions": self.interaction_count,
            "n_katharsis":    self.katharsis_count,
            "ontological_drift": round(self.ontological_drift, 4),
            "gravity":           round(self.gravity, 4),
        }

    def clone(self) -> "CLAState":
        import copy
        return copy.deepcopy(self)


class CLADynamics:
    """
    Integrator układu ODE.

    Używa schematu Eulera (dt=1 per interakcja) z detekcją katharsis.
    Historia stanów przechowywana do analizy trajektorii.
    """

    def __init__(self, state: Optional[CLAState] = None):
        self.state = state if state is not None else CLAState()
        self.history: List[Dict] = []

    # ── Główny krok integracji ─────────────────
    def step(self,
             sigma_aff:  float,
             sigma_cog:  float,
             sigma_axio: float,
             dt:         float = 1.0) -> CLAState:
        """
        Jeden krok całkowania ODE.

        Parametry:
            sigma_i  — sygnał bodźca (z FrictionEstimator)
            dt       — krok czasowy (domyślnie 1 per interakcja)

        Zwraca:
            Zaktualizowany CLAState
        """
        s = self.state
        fn = s.F_norm()

        # ── Detekcja i wejście w katharsis ──────
        if not s.katharsis_active and fn >= s.F_crit:
            s.katharsis_active = True
            s.katharsis_start  = s.t
            s.katharsis_count += 1

        # ── Dynamika F ──────────────────────────
        if s.katharsis_active:
            # Wykładniczy zanik — "ulga po katharsis"
            # Fᵢ(t) = Fᵢ·e^{-λₖ·dt}
            decay = float(np.exp(-s.lambda_k * dt))
            s.F_aff  = max(0.0, s.F_aff  * decay)
            s.F_cog  = max(0.0, s.F_cog  * decay)
            s.F_axio = max(0.0, s.F_axio * decay)
            # Wyjście z katharsis po dostatecznej uldze
            relief_done = (s.t - s.katharsis_start) > 3.0 or s.F_norm() < 0.08
            if relief_done:
                s.katharsis_active = False
        else:
            # Normalne ODE:  Ḟᵢ = σᵢ - δ·Fᵢ + Σⱼ Kᵢⱼ · Fⱼ · (1-Fᵢ)
            K = s.K_MATRIX
            d = s.delta
            
            # aff: wpływ cog i axio
            dFa = sigma_aff  - d * s.F_aff  + (K[0,1] * s.F_cog + K[0,2] * s.F_axio) * (1 - s.F_aff)
            # cog: wpływ aff i axio (Aksjologia dominuje)
            dFc = sigma_cog  - d * s.F_cog  + (K[1,0] * s.F_aff + K[1,2] * s.F_axio) * (1 - s.F_cog)
            # axio: wpływ aff i cog
            dFx = sigma_axio - d * s.F_axio + (K[2,0] * s.F_aff + K[2,1] * s.F_cog ) * (1 - s.F_axio)
            
            s.F_aff  = float(np.clip(s.F_aff  + dFa * dt, 0.0, 1.0))
            s.F_cog  = float(np.clip(s.F_cog  + dFc * dt, 0.0, 1.0))
            s.F_axio = float(np.clip(s.F_axio + dFx * dt, 0.0, 1.0))

        fn_new = s.F_norm()

        # ── Dynamika V ──────────────────────────
        # V̇ = β(1-V) - α·||F||_G·V
        dV = s.beta * (1.0 - s.V) - s.alpha * fn_new * s.V
        s.V = float(np.clip(s.V + dV * dt, 0.0, 1.0))

        # ── Dynamika S (Zakotwiczenie) ────────────
        # Ṡ = ε·V·(1-||F||_G) - ζ·S
        dS = s.epsilon * s.V * (1.0 - fn_new) - s.zeta * s.S
        s.S = float(np.clip(s.S + dS * dt, 0.0, 1.0))

        # ── Homeostaza Grawitacyjna (Lina z Ziemią) ──────
        # Zwiększ dryf jeśli jesteśmy w fazie KATHARSIS lub mamy silne napięcie aksjologiczne
        if s.phase() == "KATHARSIS" or s.F_axio > 0.6:
            s.ontological_drift += 0.05 * dt
        else:
            # Powolny zanik dryfu przy stabilnej rozmowie
            s.ontological_drift = max(0.0, s.ontological_drift - 0.02 * dt)
        
        # Wylicz siłę grawitacji (nieliniowa zależność od dryfu)
        # G rośnie gwałtownie po przekroczeniu progu 1.0
        if s.ontological_drift > 0.5:
            s.gravity = float(np.power(s.ontological_drift, 2) * 0.1)
        else:
            s.gravity = 0.0
            
        # Zastosuj grawitację do Zakotwiczenia (S)
        # Grawitacja "dociąża" S, wymuszając powrót do rzeczywistości
        if s.gravity > 0:
            dS_grav = s.gravity * (1.0 - s.S)
            s.S = float(np.clip(s.S + dS_grav * dt, 0.0, 1.0))

        # ── Zegar i historia ────────────────────
        s.t += dt
        s.interaction_count += 1
        self.history.append(s.as_dict())

        # Limit historii (pamięć robocza)
        if len(self.history) > 200:
            self.history = self.history[-180:]

        return s

    def phase_trajectory(self) -> List[str]:
        """Sekwencja faz z historii interakcji"""
        return [h["phase"] for h in self.history]

    def katharsis_events(self) -> List[Dict]:
        """Wyciąga momenty wejścia w katharsis z historii"""
        events = []
        prev_k = False
        for h in self.history:
            if h["katharsis"] and not prev_k:
                events.append({"t": h["t"], "F_norm": h["F_norm"]})
            prev_k = h["katharsis"]
        return events
