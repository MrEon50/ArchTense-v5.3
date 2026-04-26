import sys
import os
from pathlib import Path

project_dir = "c:/Users/Endorfinka/Desktop/ZBIERACZ KODU/ArchTense"
sys.path.append(project_dir)
os.chdir(project_dir)

from api_server import archtense_system
import json

def test_language_guard():
    print("--- TEST STRAŻNIKA JĘZYKA ---")
    
    # 1. Reset stanu i preferencji
    archtense_system.anchor.update_fact("preferred_language", "pl")
    print(f"Początkowy język: {archtense_system.anchor.data['user_facts']['preferred_language']}")
    
    # 2. Symulacja wejścia po angielsku
    english_input = "Hello, can you tell me who you are?"
    print(f"\nWejście: '{english_input}'")
    
    # Przetwarzamy przez system (symulacja częściowa process())
    archtense_system.lang_guard.detect_and_update(english_input)
    
    detected = archtense_system.anchor.data["user_facts"]["preferred_language"]
    print(f"Wykryty/Ustawiony język: {detected}")
    
    if detected == "en":
        print("[SUKCES]: Wykryto zmianę na angielski.")
    else:
        print("[BŁĄD]: Nie wykryto zmiany języka.")

    # 3. Sprawdzenie iniekcji promptu
    inj = archtense_system.lang_guard.get_constraint_prompt(detected)
    print(f"\nIniekcja do promptu:\n{inj}")
    
    if "angielskim" in inj:
        print("\n[SUKCES]: Prompt wymusza język angielski.")
    else:
        print("\n[BŁĄD]: Prompt nie zgadza się z wykrytym językiem.")

if __name__ == "__main__":
    test_language_guard()
