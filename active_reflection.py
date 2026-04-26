import re
import json
import os
from typing import Optional
from anchor_memory import AnchorMemory

class ActiveReflection:
    """
    Moduł aktywnej refleksji — analizuje odpowiedzi LLM pod kątem 
    markerów prawdy, aksjomatów i klasyfikacji.
    Umożliwia autogeniczną ewolucję bazy wiedzy i klasyfikatora.
    """
    def __init__(self, anchor: AnchorMemory, classifier_path: str = "classifier_config.json"):
        self.anchor = anchor
        self.classifier_path = classifier_path

    def should_distill(self, cla_state, engram_result: dict) -> bool:
        """
        Brama Hipokampa: Decyduje czy interakcja zasługuje na konsolidację.
        Zgodnie z Konsolidacja.txt: znaczenie wynika ze stanu emocjonalnego/kognitywnego.
        """
        phase = cla_state.phase()
        gate = engram_result.get("gate", 0.0)

        # KATHARSIS = maksymalne znaczenie, zawsze destyluj
        if phase == "KATHARSIS":
            return True

        # HARMONIA + silna rezonacja pamięci = spokojne wgłębienie (konsolidacja wzorca)
        if phase == "HARMONIA" and gate > 0.6:
            return True

        return False

    def process_response(self, response_text: str, auto_essence: Optional[str] = None):
        """
        Wyciąga markery z tekstu i aktualizuje odpowiednie bazy.
        Jeśli auto_essence jest podane, zapisuje je jako odkrytą prawdę.
        """
        if auto_essence:
            self.anchor.add_truth(f"DESTYLACJA: {auto_essence}")
            print(f"[REFLEKSJA/HIPOKAMP]: Zdestylowano esencję: {auto_essence}")

        # 1. Wykrywanie Prawd
        truths = re.findall(r"\[PRAWDA:\s*(.*?)\]", response_text)
        for t in truths:
            self.anchor.add_truth(t.strip())
            print(f"[REFLEKSJA]: Zakotwiczono nową prawdę: {t}")

        # 2. Wykrywanie Aksjomatów
        axioms = re.findall(r"\[AKSJOMAT:\s*(.*?)\]", response_text)
        for a in axioms:
            # ArchTense może używać axioms.json lub AnchorMemory, tutaj konsolidujemy
            self.anchor.add_truth(f"AKSJOMAT: {a}")
            print(f"[REFLEKSJA]: Ogłoszono nowy aksjomat: {a}")

        # 3. Wykrywanie Klasyfikacji [KLASYFIKACJA: fraza → typ]
        classifications = re.findall(r"\[KLASYFIKACJA:\s*(.*?)\s*→\s*(.*?)\]", response_text)
        if classifications:
            self._update_classifier(classifications)

    def _update_classifier(self, pairs: list):
        if not os.path.exists(self.classifier_path):
            return

        try:
            with open(self.classifier_path, "r", encoding="utf-8") as f:
                config = json.load(f)

            updated = False
            for phrase, info_type in pairs:
                phrase = phrase.strip().lower()
                info_type = info_type.strip().lower()

                if info_type in config.get("info_types", {}):
                    if phrase not in config["info_types"][info_type]["markers"]:
                        config["info_types"][info_type]["markers"].append(phrase)
                        print(f"[REFLEKSJA]: Rozszerzono klasyfikator: '{phrase}' → {info_type}")
                        updated = True

            if updated:
                config["evolution_log"].append(f"Autogeniczna aktualizacja przez ArchTense.")
                with open(self.classifier_path, "w", encoding="utf-8") as f:
                    json.dump(config, f, ensure_ascii=False, indent=2)
                    
        except Exception as e:
            print(f"[REFLEKSJA] Błąd aktualizacji klasyfikatora: {e}")
