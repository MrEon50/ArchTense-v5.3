import sys
import os
from pathlib import Path

project_dir = "c:/Users/Endorfinka/Desktop/ZBIERACZ KODU/ArchTense"
sys.path.append(project_dir)
os.chdir(project_dir)

from bridge import FrictionEstimator
import json

def test_factual_tension():
    print("--- TEST NAPIĘCIA FAKTUALNEGO ---")
    estimator = FrictionEstimator()
    
    factual_text = "Nazywam się Jan i mam 30 lat."
    sigma = estimator.estimate(factual_text)
    
    print(f"Tekst: '{factual_text}'")
    print(f"Typ informacji: {estimator.classify_information(factual_text)}")
    print(f"Wektory Sigma (aff, cog, axio): {sigma}")
    
    if sigma[1] < 0.1:
        print("\n[SUKCES]: Napięcie poznawcze dla faktu jest niskie.")
    else:
        print("\n[BŁĄD]: Napięcie poznawcze dla faktu jest zbyt wysokie!")

    philo_text = "Jaka jest natura świadomości i sens istnienia w kontekście paradoksu bytu?"
    sigma_p = estimator.estimate(philo_text)
    print(f"\nTekst filozoficzny: '{philo_text[:50]}...'")
    print(f"Typ informacji: {estimator.classify_information(philo_text)}")
    print(f"Wektory Sigma: {sigma_p}")

    if sigma_p[1] > sigma[1]:
        print("\n[SUKCES]: Napięcie filozoficzne jest wyższe od faktualnego.")
    else:
        print("\n[BŁĄD]: Brak rozróżnienia między faktem a filozofią!")

if __name__ == "__main__":
    test_factual_tension()
