import re
from anchor_memory import AnchorMemory

class LanguageGuard:
    """
    Monitoruje język wejścia i zapewnia spójność odpowiedzi 
    poprzez aktualizację preferencji w AnchorMemory.
    """
    LANG_PATTERNS = {
        "pl": r'\b(jest|się|że|nie|jak|ale|czy|tego|przez|jako|dzień|dobry|cześć)\b',
        "en": r'\b(the|is|are|was|were|this|that|with|from|have|hello|hi)\b',
        "de": r'\b(ist|die|der|das|nicht|mit|und|für|auf|von|hallo|tag)\b',
    }

    def __init__(self, anchor: AnchorMemory):
        self.anchor = anchor

    def detect_and_update(self, text: str) -> str:
        """
        Wykrywa język i jeśli pewność jest wysoka, aktualizuje AnchorMemory.
        Zwraca kod wykrytego języka.
        """
        scores = {lang: len(re.findall(p, text.lower())) 
                  for lang, p in self.LANG_PATTERNS.items()}
        
        max_score = max(scores.values())
        if max_score > 0:
            detected_lang = max(scores, key=scores.get)
            # Aktualizujemy tylko jeśli wykryto konkretny wzorzec
            current_pref = self.anchor.data["user_facts"].get("preferred_language", "pl")
            if detected_lang != current_pref:
                self.anchor.update_fact("preferred_language", detected_lang)
            return detected_lang
        
        return self.anchor.data["user_facts"].get("preferred_language", "pl")

    def get_constraint_prompt(self, lang_code: str) -> str:
        """Generuje twardą instrukcję językową."""
        names = {
            "pl": "polskim (Język domyślny i nadrzędny)", 
            "en": "angielskim", 
            "de": "niemieckim"
        }
        target = names.get(lang_code, "polskim")
        return (f"\n[LIMITACJA JĘZYKOWA]\n"
                f"Odpowiedz WYŁĄCZNIE w języku {target}. "
                f"Nigdy nie zmieniaj języka bez wyraźnego polecenia użytkownika.")
