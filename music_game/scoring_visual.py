import numpy as np
import matplotlib.pyplot as plt

CAP = 1_000_000

def O(r):
    """Obscurity: 100 for rank 0, falls to 0 at rank 1,000,000 and stays there."""
    return 100 * (1 - np.sqrt(np.minimum(r, CAP) / CAP))

def U(m):
    """Uniqueness: m = how many users have given this answer (m >= 1, you included)."""
    return 100 / np.sqrt(np.maximum(m, 1))

def final_score(r, m):
    return np.round(0.8 * O(r) + 0.2 * U(m))

r = np.linspace(0, 1.2 * CAP, 2000)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

# Left: score vs popularity rank, one line per uniqueness level
for m in [1, 2, 5, 25, 100, 1000]:
    ax1.plot(r, final_score(r, m), linewidth=2, label=f"m = {m}")
ax1.axvline(CAP, color="gray", linestyle="--", linewidth=1)
ax1.set_title("Final score vs popularity rank")
ax1.set_xlabel("popularity rank r")
ax1.set_ylabel("final score")
ax1.grid(alpha=0.3)
ax1.legend(title="previous answers")

# Right: heatmap over both inputs
R, M = np.meshgrid(np.linspace(0, 1.2 * CAP, 400), np.logspace(0, 3, 400))
hm = ax2.pcolormesh(R, M, final_score(R, M), shading="auto", cmap="viridis")
ax2.set_yscale("log")
ax2.set_title("Final score (heatmap)")
ax2.set_xlabel("popularity rank r")
ax2.set_ylabel("users who gave this answer m (log)")
fig.colorbar(hm, ax=ax2, label="final score")

plt.tight_layout()
plt.show()