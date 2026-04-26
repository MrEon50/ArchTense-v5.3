import sys
import os
from pathlib import Path
import numpy as np

project_dir = str(Path(__file__).resolve().parent)
sys.path.append(project_dir)
os.chdir(project_dir)

from consciousness import ConsciousnessCenter
from anchor_memory import AnchorMemory

def test_contradiction():
    print("--- TEST DETEKCJI SPRZECZNOŚCI ---")
    center = ConsciousnessCenter()
    anchor = AnchorMemory()
    
    # 1. Test leksykalny
    text = "Zawsze to robię, chociaż nigdy tego nie robiłem."
    print(f"\nTekst leksykalny: '{text}'")
    contra = center.contradiction_detector.detect(text, anchor, [], None)
    print(f"Wynik contra: {contra}")
    
    if contra["lexical"] > 0:
        print("[SUKCES]: Wykryto sprzeczność leksykalną (zawsze/nigdy).")
    else:
        print("[BŁĄD]: Nie wykryto sprzeczności leksykalnej.")

    # 2. Test semantyczny (z STM)
    print("\n--- Test semantyczny ---")
    vec1 = np.array([1.0, 0.0, 0.0]) # Temat A
    vec2 = np.array([-1.0, 0.0, 0.0]) # Temat anty-A (przeciwieństwo)
    
    # Symulujemy STM w engram_result
    engram_res = {
        "stm_vecs": [vec1],
        "stm_hits": ["Kocham technologię."],
        "gate": 0.5
    }
    
    # Nowe zapytanie o przeciwnym wektorze
    text2 = "Nienawidzę technologii."
    print(f"Tekst 1 w STM: '{engram_res['stm_hits'][0]}'")
    print(f"Tekst 2 (nowy): '{text2}'")
    
    contra2 = center.contradiction_detector.detect(text2, anchor, engram_res["stm_vecs"], vec2)
    print(f"Wynik contra semantyczny: {contra2}")
    
    if contra2["semantic"] > 0:
        print("[SUKCES]: Wykryto sprzeczność semantyczną (opozycja wektorów).")
    else:
        print("[BŁĄD]: Nie wykryto sprzeczności semantycznej.")

if __name__ == "__main__":
    test_contradiction()
