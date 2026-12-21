import numpy as np
from scipy.stats import kendalltau

BOOTSTRAP_SAMPLES = 2000


def yearly_trend(values_by_year, statistic, seed):
    """Tendencia lineal por año de una estadística, con IC bootstrap de 95% y Mann-Kendall.

    El bootstrap remuestrea las canciones dentro de cada año, así que el intervalo refleja
    el error de muestreo, no si la tendencia es realmente lineal.
    """
    rng = np.random.default_rng(seed)
    years = np.array(sorted(values_by_year))
    observed = np.array([statistic(values_by_year[year]) for year in years])
    resampled = np.array(
        [
            statistic(
                rng.choice(values_by_year[year], (BOOTSTRAP_SAMPLES, len(values_by_year[year]))),
                axis=1,
            )
            for year in years
        ]
    )
    # Mann-Kendall es la tau de Kendall entre el tiempo y la serie.
    mann_kendall = kendalltau(years, observed)
    slope_low, slope_high = np.percentile(np.polyfit(years - years[0], resampled, 1)[0], [2.5, 97.5])
    ci_low, ci_high = np.percentile(resampled, [2.5, 97.5], axis=1)
    return {
        "slope": float(np.polyfit(years - years[0], observed, 1)[0]),
        "slope_ci": (float(slope_low), float(slope_high)),
        "tau": float(mann_kendall.statistic),
        "p_value": float(mann_kendall.pvalue),
        "yearly_ci": {
            int(year): (float(low), float(high)) for year, low, high in zip(years, ci_low, ci_high)
        },
    }
