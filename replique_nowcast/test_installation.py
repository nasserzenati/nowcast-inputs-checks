"""Vérifie que nowcast_lstm fonctionne, sur des données inventées (aucune donnée réelle).

Usage :  conda activate nowcast && python replique_nowcast/test_installation.py
Attendu : les versions des bibliothèques, puis « Installation OK » après un entraînement de quelques secondes.
"""
import numpy as np
import pandas as pd
import torch
import pmdarima
from nowcast_lstm.LSTM import LSTM

print("torch", torch.__version__, "| pmdarima", pmdarima.__version__, "| numpy", np.__version__, "| pandas", pd.__version__)

# 10 ans de données mensuelles inventées : 3 indicateurs et une cible trimestrielle (renseignée en fin de trimestre)
rng = np.random.default_rng(0)
dates = pd.date_range("2010-01-01", periods=120, freq="MS")
x = rng.normal(size=(120, 3))
cible = 0.6 * x[:, 0] - 0.3 * x[:, 1] + rng.normal(scale=0.3, size=120)
data = pd.DataFrame({"date": dates, "a": x[:, 0], "b": x[:, 1], "c": x[:, 2], "cible": cible})
data.loc[~data.date.dt.month.isin([3, 6, 9, 12]), "cible"] = np.nan

modele = LSTM(data, "cible", n_timesteps=6, n_models=1, train_episodes=30)
modele.train(quiet=True)
pred = modele.predict(modele.data)
print(pred.tail(3))
print("Installation OK")
