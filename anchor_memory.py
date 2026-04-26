import json
import os
from typing import List, Dict, Optional

class AnchorMemory:
    """
    Zarządza trwałym rdzeniem tożsamości użytkownika i agenta.
    Przechowuje fakty, które nie podlegają zapominaniu asocjacyjnemu.
    """
    def __init__(self, path: str = "user_identity.json"):
        self.path = path
        self.data = {
            "version": "1.0",
            "hard_rules": [],
            "user_facts": {},
            "discovered_truths": [],
            "behavioral_contracts": []
        }
        self.load()

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except Exception as e:
                print(f"[AnchorMemory] Błąd ładowania: {e}")

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[AnchorMemory] Błąd zapisu: {e}")

    def get_injection(self) -> str:
        """Generuje tekst do wstrzyknięcia do System Promptu."""
        lines = ["[RDZEŃ TOŻSAMOŚCI - BEZWZGLĘDNE REGUŁY]"]
        for rule_obj in self.data.get("hard_rules", []):
            lines.append(f"- {rule_obj['rule']}")
        
        lines.append("\n[FAKTY O UŻYTKOWNIKU]")
        for key, val in self.data.get("user_facts", {}).items():
            if val:
                lines.append(f"- {key}: {val}")
        
        truths = self.data.get("discovered_truths", [])
        if truths:
            lines.append("\n[ZINTEGROWANE PRAWDY]")
            for truth in truths[-5:]: # Ostatnie 5 prawd
                lines.append(f"- {truth}")
                
        return "\n".join(lines)

    def update_fact(self, key: str, value: any):
        if "user_facts" not in self.data:
            self.data["user_facts"] = {}
        self.data["user_facts"][key] = value
        self.save()

    def add_truth(self, truth: str):
        if truth not in self.data["discovered_truths"]:
            self.data["discovered_truths"].append(truth)
            self.save()

    def add_behavioral_contract(self, contract: str):
        if contract not in self.data["behavioral_contracts"]:
            self.data["behavioral_contracts"].append(contract)
            self.save()
            
    def increment_session(self):
        facts = self.data.get("user_facts", {})
        count = facts.get("session_count", 0)
        self.update_fact("session_count", count + 1)
