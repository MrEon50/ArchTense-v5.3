"""
CLA System — Główny Orkiestrator
==================================
Łączy wszystkie komponenty w jeden pipeline.

Przepływ przetwarzania:
    ┌─────────────────────────────────────────────────────────────┐
    │                    PIPELINE CLA                             │
    │                                                             │
    │  Input Text                                                 │
    │      ↓                                                      │
    │  [1] FrictionEstimator → (σ_aff, σ_cog, σ_axio)           │
    │      ↓                                                      │
    │  [2] CLADynamics.step() → nowy CLAState                    │
    │      ↓                                                      │
    │  [3] EngramMemory.lookup() → m_t, gate, hits               │
    │      ↓                                                      │
    │  [4] ConsciousnessCenter.integrate() → enriched context    │
    │      ↓                                                      │
    │  [5] CLABridge.chat() → odpowiedź LLM                      │
    │      ↓                                                      │
    │  [6] EngramMemory.encode_to_stm() → update STM+LTM         │
    │      ↓                                                      │
    │  [7] EngramMemory.save_ltm() → persystencja                │
    └─────────────────────────────────────────────────────────────┘

Użycie:
    python main.py                    # interaktywny czat
    python main.py --demo             # demo z predefiniowanymi pytaniami
    python main.py --status           # raport stanu (bez czatu)
"""

import sys
import json
import argparse
from pathlib import Path

from state import CLAState, CLADynamics
from engram import EngramMemory, ollama_embed
from consciousness import ConsciousnessCenter
from bridge import FrictionEstimator, CLABridge
from anchor_memory import AnchorMemory
from language_guard import LanguageGuard
from active_reflection import ActiveReflection


if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


BANNER = r"""
╔══════════════════════════════════════════════════════════════╗
║   ArchTense v5.3 - The Anchored Subject (CLI Core)           ║
║                                                              ║
║   Triple Friction ODE  ║  Associative Memory  ║  GWT         ║
║   F(aff/cog/axio)  ——  Engram(STM+LTM)  ——  Center         ║
╚══════════════════════════════════════════════════════════════╝
"""

PHASE_COLORS = {
    "HARMONIA":  "\033[92m",   # zielony
    "PARADOKS":  "\033[93m",   # żółty
    "INKUBACJA": "\033[94m",   # niebieski
    "KATHARSIS": "\033[91m",   # czerwony
    "RESET":     "\033[0m",
}

DEMO_INPUTS = [
    "Cześć! Jak działa architektura Attention + MoE + Engram w nowoczesnych LLM?",
    "Ale czy to naprawdę ma sens? Przecież pamięć w RAG to nie to samo co Engram wewnątrz modelu...",
    "Okay, ale powiedz mi szczerze — czy to w ogóle zbliża do świadomości? Czy to tylko symulacja?",
    "To napięcie między dynamicznym przetwarzaniem a statyczną pamięcią — jak to właściwie rozwiązać?",
    "Chcę żebyś podsumował całą tę rozmowę i powiedział co sądzisz o tym projekcie CLA.",
]


class CLASystem:
    """
    Główna klasa systemu — pełny pipeline CLA.

    Inicjalizuje i koordynuje wszystkie komponenty.
    """

    def __init__(
        self,
        memory_path:    Path = Path("engram_ltm.json"),
        stm_size:       int  = 16,
        engram_dim:     int  = 128,
        model:          str  = "ArchTense:latest",
        use_ollama:     bool = True,
        verbose:        bool = True,
    ):
        self.verbose = verbose

        # ── Inicjalizacja komponentów ──────────
        self.dynamics    = CLADynamics()
        self.engram      = EngramMemory(
            dim=1024,
            short_term_size=stm_size,
            long_term_path=memory_path,
        )
        self.engram.set_encoder(lambda t: ollama_embed(t, model="mxbai-embed-large:latest"))
        self.consciousness = ConsciousnessCenter()
        self.friction_est  = FrictionEstimator()
        self.bridge        = CLABridge(model=model, max_tokens=1200)
        self.anchor        = AnchorMemory()
        self.lang_guard    = LanguageGuard(self.anchor)
        self.reflection    = ActiveReflection(self.anchor)

        if verbose:
            print(BANNER)
            ltm_size = self.engram.stats["ltm_entries"]
            if ltm_size > 0:
                print(f"  Załadowano LTM: {ltm_size} wzorców asocjacyjnych.\n")

    # ── Główna metoda przetwarzania ───────────────────────────
    def process(self, user_input: str) -> str:
        """
        Pełny pipeline dla jednej interakcji.

        Zwraca odpowiedź tekstową.
        """
        # [1] Estymacja tarcia + język
        self.lang_guard.detect_and_update(user_input)
        sigma = self.friction_est.estimate(user_input)

        # [2] Krok ODE — aktualizuj stan CLA
        cla_state = self.dynamics.step(*sigma, dt=1.0)

        # [3] Engram lookup
        engram_result = self.engram.lookup(user_input, phase=cla_state.phase())
        q_vec = engram_result.get("query_vec")

        # [4] Integracja centrum świadomości (z pełną detekcją sprzeczności)
        ctx = self.consciousness.integrate(user_input, cla_state, engram_result,
                                           anchor=self.anchor, query_vec=q_vec)

        # [5] LLM — odpowiedź z wstrzykniętym kontekstem
        identity_inj = self.anchor.get_injection()
        lang_inj = self.lang_guard.get_constraint_prompt(
            self.anchor.data["user_facts"].get("preferred_language", "pl"))
        extra_ctx = f"{identity_inj}\n{lang_inj}"
        response = self.bridge.chat(user_input, ctx, extra_ctx=extra_ctx)

        # [6] Aktualizuj pamięć
        self.engram.encode_to_stm(user_input,  {"role": "user",
                                                  "phase": cla_state.phase(),
                                                  "F_norm": round(cla_state.F_norm(), 3)})
        self.engram.encode_to_stm(response[:600], {"role": "assistant",
                                                    "phase": cla_state.phase()})

        # Co 5 interakcji: konsolidacja episodyczna
        if cla_state.interaction_count % 5 == 0 and cla_state.interaction_count > 0:
            summary = f"Rozmowa na t={cla_state.t:.0f}: {user_input[:80]} → {response[:80]}"
            self.engram.consolidate(summary, kind="episode")

        # [6.5] Refleksja i Brama Hipokampa
        if self.reflection.should_distill(cla_state, engram_result):
            self.reflection.process_response(response)

        # [7] Persystencja LTM
        self.engram.save_ltm()

        return response

    # ── Wyświetlanie stanu ────────────────────────────────────
    def print_cla_status(self) -> None:
        """Drukuje aktualny stan CLA w konsoli."""
        s     = self.dynamics.state
        phase = s.phase()
        col   = PHASE_COLORS.get(phase, "")
        rst   = PHASE_COLORS["RESET"]
        fn    = s.F_norm()

        bar_len = 20
        fn_bar  = "█" * int(fn * bar_len) + "░" * (bar_len - int(fn * bar_len))
        v_bar   = "█" * int(s.V * bar_len) + "░" * (bar_len - int(s.V * bar_len))

        katharsis_str = " ⚡ KATHARSIS" if s.katharsis_active else ""
        stable_str    = " [stabilny]" if s.stability_condition() else " [niestabilny]"

        print(f"\n{col}┌─ CLA t={s.t:.0f} | Faza: {phase}{katharsis_str}{stable_str} ─┐{rst}")
        print(f"  F_norm  [{fn_bar}] {fn:.3f}")
        print(f"  Vitalit [{v_bar}] {s.V:.3f}  S={s.S:.3f}")
        print(f"  aff={s.F_aff:.3f}  cog={s.F_cog:.3f}  axio={s.F_axio:.3f}")

        ctx_tensions = self.consciousness.self_model.as_dict()
        if ctx_tensions.get("dissonance", 0) > 0.2:
            print(f"  dysonans={ctx_tensions['dissonance']:.3f}")

        mem_stats = self.engram.stats
        print(f"  Engram LTM={mem_stats['ltm_entries']}  STM={mem_stats['stm_size']}/{mem_stats['stm_capacity']}")
        print()

    # ── Status JSON ──────────────────────────────────────────
    def status(self) -> dict:
        return {
            "cla":         self.dynamics.state.as_dict(),
            "engram":      self.engram.stats,
            "consciousness": self.consciousness.full_report(),
            "bridge_turns": self.bridge.turn_count,
        }

    # ── Interaktywny czat ────────────────────────────────────
    def run_interactive(self) -> None:
        """
        Interaktywna pętla konwersacji.

        Komendy:
            status  — pełny raport JSON
            clear   — wyczyść STM (zachowaj LTM)
            reset   — pełny reset pamięci
            history — historia faz CLA
            quit    — zakończ i zapisz
        """
        print("System CLA online. Komendy: status | clear | reset | history | quit\n")

        while True:
            try:
                user_in = input("Ty: ").strip()
            except (EOFError, KeyboardInterrupt):
                self._shutdown()
                break

            if not user_in:
                continue

            # ── Komendy systemowe ──────────────
            if user_in.lower() == "quit":
                self._shutdown()
                break

            if user_in.lower() == "status":
                print(json.dumps(self.status(), indent=2, ensure_ascii=False))
                continue

            if user_in.lower() == "clear":
                self.engram.clear_stm()
                print("  STM wyczyszczona.\n")
                continue

            if user_in.lower() == "reset":
                self.engram.clear_all()
                self.dynamics = CLADynamics()
                self.consciousness = ConsciousnessCenter()
                self.bridge.reset_history()
                print("  Pełny reset. Nowa sesja.\n")
                continue

            if user_in.lower() == "history":
                phases = self.dynamics.phase_trajectory()[-15:]
                events = self.dynamics.katharsis_events()
                print(f"  Fazy: {' → '.join(phases)}")
                print(f"  Katharsis events: {events}\n")
                continue

            # ── Normalny pipeline ──────────────
            if self.verbose:
                self.print_cla_status()

            try:
                response = self.process(user_in)
                print(f"System: {response}\n")
            except Exception as e:
                print(f"  [Błąd]: {e}\n")
                if "ANTHROPIC_API_KEY" in str(e) or "api_key" in str(e).lower():
                    print("  Ustaw zmienną środowiskową ANTHROPIC_API_KEY.\n")

    def _shutdown(self) -> None:
        self.engram.save_ltm()
        ltm = self.engram.stats["ltm_entries"]
        print(f"\n  Pamięć LTM zapisana ({ltm} wzorców). Do zobaczenia.\n")

    # ── Demo ─────────────────────────────────────────────────
    def run_demo(self) -> None:
        """Demo z predefiniowanymi pytaniami pokazującymi dynamikę CLA."""
        print("=== DEMO TRYB ===")
        print("Predefiniowane pytania pokazują fazową dynamikę CLA.\n")

        for i, q in enumerate(DEMO_INPUTS, 1):
            print(f"[{i}/{len(DEMO_INPUTS)}] Ty: {q}")
            if self.verbose:
                self.print_cla_status()
            try:
                response = self.process(q)
                print(f"System: {response[:400]}{'...' if len(response) > 400 else ''}\n")
            except Exception as e:
                print(f"  [Błąd demo]: {e}\n")

        print("\n=== KOŃCOWY RAPORT ===")
        print(json.dumps(self.status(), indent=2, ensure_ascii=False))


# ═══════════════════════════════════════════════════════════════
#  Entry point
# ═══════════════════════════════════════════════════════════════

def main() -> None:
    parser = argparse.ArgumentParser(
        description="CLA + Engram + Consciousness Architecture"
    )
    parser.add_argument("--demo",   action="store_true", help="Tryb demo")
    parser.add_argument("--status", action="store_true", help="Raport stanu (bez czatu)")
    parser.add_argument("--quiet",  action="store_true", help="Bez statusu CLA w konsoli")
    parser.add_argument("--memory", default="engram_ltm.json", help="Ścieżka pliku LTM")
    parser.add_argument("--model",  default="ArchTense:latest", help="Nazwa modelu (domyślnie ArchTense:latest)")
    args = parser.parse_args()

    system = CLASystem(
        memory_path=Path(args.memory),
        model=args.model,
        verbose=not args.quiet,
    )

    if args.status:
        print(json.dumps(system.status(), indent=2, ensure_ascii=False))
    elif args.demo:
        system.run_demo()
    else:
        system.run_interactive()


if __name__ == "__main__":
    main()
