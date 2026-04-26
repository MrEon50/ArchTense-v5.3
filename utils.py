import numpy as np

def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    """Oblicza podobieństwo cosinusowe między dwoma wektorami."""
    if a is None or b is None:
        return 0.0
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a < 1e-9 or norm_b < 1e-9:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))
