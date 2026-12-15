"""A small Bayesian VAR with a Minnesota-style prior, estimated by Gibbs sampling.

Model:  y_t = c + A_1 y_{t-1} + ... + A_p y_{t-p} + u_t,   u_t ~ N(0, Sigma)
Prior:  coefficients ~ Normal (Minnesota means and variances),
        Sigma ~ inverse-Wishart, independent of the coefficients.
Because the two priors are independent, the joint posterior has no closed
form. The two conditional posteriors do, so the Gibbs sampler alternates:
  1. draw the coefficients given Sigma (a Normal distribution),
  2. draw Sigma given the coefficients (an inverse-Wishart distribution).
"""
import numpy as np
from scipy.stats import invwishart


def lagged(Y, p):
    """Regressors [1, y_{t-1}, ..., y_{t-p}] and the matching left-hand side."""
    T = len(Y)
    X = np.hstack([np.ones((T - p, 1))] + [Y[p - l:T - l] for l in range(1, p + 1)])
    return X, Y[p:]


def ar_residual_sd(y, lags=4):
    X, z = lagged(y[:, None], lags)
    beta = np.linalg.lstsq(X, z, rcond=None)[0]
    return float(np.std(z - X @ beta, ddof=X.shape[1]))


def minnesota_prior(Y, p, random_walk, tightness=0.2, cross=0.5):
    """Prior means and variances for the k x n coefficient matrix.

    - Variables listed as random walks get a prior mean of 1 on their own first
      lag; everything else is centred on 0.
    - Prior variance shrinks with the lag length (lag l is scaled by 1/l), and
      other variables' lags are shrunk more than a variable's own lags.
    - The intercept is left nearly unrestricted.
    """
    T, n = Y.shape
    k = 1 + n * p
    sd = np.array([ar_residual_sd(Y[:, j]) for j in range(n)])
    mean = np.zeros((k, n))
    var = np.zeros((k, n))
    for i in range(n):                       # equation i
        if random_walk[i]:
            mean[1 + i, i] = 1.0
        var[0, i] = (100 * sd[i]) ** 2       # intercept: very loose
        for lag in range(1, p + 1):
            for j in range(n):               # coefficient on variable j
                row = 1 + (lag - 1) * n + j
                scale = tightness / lag
                if j != i:
                    scale *= cross * sd[i] / sd[j]
                var[row, i] = scale ** 2
    return {"mean": mean, "var": var, "S0": np.diag(sd ** 2), "nu0": n + 2}


def gibbs(Y, p, prior, n_keep, n_burn, seed, start_scale=1.0):
    """Run one Markov chain. Returns kept coefficient and Sigma draws."""
    rng = np.random.default_rng(seed)
    X, Z = lagged(Y, p)
    T, n = Z.shape
    k = X.shape[1]
    XtX, XtZ = X.T @ X, X.T @ Z
    b0 = prior["mean"].T.ravel()             # equation by equation
    prior_prec = 1.0 / prior["var"].T.ravel()

    # Start from a deliberately different covariance in each chain, so that
    # agreement between chains is evidence of convergence, not of identical starts.
    B_ols = np.linalg.lstsq(X, Z, rcond=None)[0]
    U = Z - X @ B_ols
    Sigma = start_scale * (U.T @ U) / T

    B_draws = np.empty((n_keep, k, n))
    S_draws = np.empty((n_keep, n, n))
    for it in range(n_burn + n_keep):
        # Step 1: coefficients | Sigma  ~  Normal
        Sinv = np.linalg.inv(Sigma)
        prec = np.kron(Sinv, XtX)
        prec[np.diag_indices_from(prec)] += prior_prec
        rhs = prior_prec * b0 + (XtZ @ Sinv).T.ravel()
        L = np.linalg.cholesky(prec)
        mean = np.linalg.solve(L.T, np.linalg.solve(L, rhs))
        # Redraw explosive coefficient sets (largest root above 1): the prior
        # rules out paths that grow without bound.
        for _ in range(200):
            b = mean + np.linalg.solve(L.T, rng.standard_normal(k * n))
            B = b.reshape(n, k).T
            if largest_root(B, p) < 1:
                break
        else:
            raise RuntimeError("could not draw a stable VAR")

        # Step 2: Sigma | coefficients  ~  inverse-Wishart
        U = Z - X @ B
        Sigma = invwishart.rvs(df=prior["nu0"] + T, scale=prior["S0"] + U.T @ U,
                               random_state=rng)
        if it >= n_burn:
            B_draws[it - n_burn] = B
            S_draws[it - n_burn] = Sigma
    return B_draws, S_draws


def impulse_response(B, Sigma, p, shock, scale_var, scale_size, horizons):
    """Responses to one structural shock identified by a Cholesky ordering.

    The shock is column `shock` of the lower-triangular Cholesky factor, scaled
    so that variable `scale_var` moves by `scale_size` on impact.
    """
    n = Sigma.shape[0]
    A = [B[1 + (l - 1) * n:1 + l * n].T for l in range(1, p + 1)]
    impact = np.linalg.cholesky(Sigma)[:, shock]
    impact = impact * scale_size / impact[scale_var]
    psi = [np.eye(n)]
    for h in range(1, horizons + 1):
        psi.append(sum(A[l - 1] @ psi[h - l] for l in range(1, min(h, p) + 1)))
    return np.array([m @ impact for m in psi])


def largest_root(B, p):
    """Largest eigenvalue modulus of the companion matrix (above 1 = explosive)."""
    n = B.shape[1]
    top = B[1:].T
    comp = np.vstack([top, np.eye(n * (p - 1), n * p)])
    return float(np.max(np.abs(np.linalg.eigvals(comp))))


def split_rhat(x):
    """Split R-hat for draws arranged as (chains, draws). Near 1 means converged."""
    half = x.shape[1] // 2
    s = np.vstack([x[:, :half], x[:, half:2 * half]])
    n = s.shape[1]
    W = s.var(axis=1, ddof=1).mean()
    B = n * s.mean(axis=1).var(ddof=1)
    return float(np.sqrt(((n - 1) / n * W + B / n) / W))


def effective_sample_size(x):
    """Effective number of independent draws across chains (Geyer's rule)."""
    m, n = x.shape
    centered = x - x.mean(axis=1, keepdims=True)
    f = np.fft.rfft(centered, n=2 * n, axis=1)
    acov = np.fft.irfft(f * np.conj(f), axis=1)[:, :n] / n
    W = x.var(axis=1, ddof=1).mean()
    var_plus = (n - 1) / n * W + x.mean(axis=1).var(ddof=1)
    rho = 1 - (W - acov.mean(axis=0)) / var_plus
    rho[0] = 1.0
    total, t = 0.0, 0
    while t + 1 < n:
        pair = rho[t] + rho[t + 1]
        if pair < 0:
            break
        total += pair
        t += 2
    return float(m * n / (2 * total - 1))
