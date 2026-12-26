# Mathematical Formulas — Verified, with Definitions, Assumptions, Pseudocode, Worked Examples and Unit Tests

**Purpose:** a working mathematical reference. Each entry gives the exact equation, variable definitions, assumptions, a Python sketch, a worked numerical example with expected output, edge cases, suggested unit tests, and financial interpretation.

**Status key:** `DERIVED` = computed in this document; `VERIFIED` = checked against a named source/page where stated; `ASSUMPTION` = modelling choice.

**Convention for returns:** all returns below are simple returns unless explicitly stated. Log returns are used where the source does. Prices are assumed positive.

---

## 1. Simple and logarithmic returns

### 1.1 Simple return
$$r_t = \frac{P_t - P_{t-1}}{P_{t-1}} = \frac{P_t}{P_{t-1}} - 1$$

- **Variables:** $P_t$ price at time $t$; $P_{t-1}$ prior price; $r_t$ simple return.
- **Assumptions:** positive prices; no dividend adjustment unless $P$ is adjusted; same timestamp convention.
- **Source:** standard; used throughout the project.
- **Python:** `r = p / p.shift(1) - 1.0`
- **Worked example:** $P_{t-1}=100$, $P_t=110$ → $r=110/100-1=0.10$ (10%).
- **Edge cases:** $P_{t-1}=0$ undefined; a 100% loss gives $r=-1$; multiplicative aggregation, not additive, is correct across time.
- **Unit test:** `assert abs((110/100-1) - 0.10) < 1e-12`; `assert (0.5/1.0 - 1) == -0.5`.
- **Financial interpretation:** holding-period return if the price is held; not log-additive across periods.

### 1.2 Logarithmic return
$$\ell_t = \ln\!\left(\frac{P_t}{P_{t-1}}\right) = \ln(1+r_t)$$

- **Assumptions:** positive prices; continuous-compounding interpretation.
- **Python:** `lp = np.log(p / p.shift(1))`
- **Worked example:** $\ln(1.10)=0.0953102$ (9.531%).
- **Edge cases:** a total loss gives $-\infty$; log returns are additive across time: $\sum \ell = \ln(P_T/P_0)$.
- **Unit test:** `assert abs(np.log(110/100) - 0.0953101798) < 1e-9`; `assert np.isclose(np.log(2), np.log(1.25)+np.log(1.6))` approximately (rounding tolerance).
- **Financial interpretation:** useful for aggregation and for models that assume additivity; not the actual simple holding return.

### 1.3 Which to use
- Simple return: interpretable holding return; required for many portfolio aggregates.
- Log return: additive over time; often better for statistical models of returns.
- **Never mix them** in one cumulative calculation without converting explicitly. `ASSUMPTION` for platform policy: use simple returns for P&L and log returns only where a model requires them, with explicit conversion.

---

## 2. Expected price versus expected return

### 2.1 Expectation under a distribution
If $S_T$ is the terminal price and $\mathcal{F}$ the information set,
$$E[S_T \mid \mathcal{F}] = \int s \, f(s\mid\mathcal{F})\,ds, \qquad E[r_T \mid \mathcal{F}] = \frac{E[S_T\mid\mathcal{F}]}{S_0} - 1.$$

- **Assumptions:** a specified distribution; the expectation is over that distribution, not over the market's "true" unknown drift unless that is what the distribution represents.
- **Critical distinction:** $E[S_T]$ and $E[r_T]$ are different quantities. A model that forecasts the mean log return does **not** generally forecast the mean simple return; for geometric Brownian motion (GBM), $E[S_T]=S_0 e^{\mu T}$ when $\mu$ is the arithmetic drift, while the median is $S_0 e^{(\mu-\sigma^2/2)T}$. See §3.
- **Worked example (GBM, §3):** $S_0=100$, $\mu=0.10$ annual arithmetic drift, $\sigma=0.20$, $T=1$: $E[S_T]=100e^{0.10}=110.517$; median $=100e^{0.10-0.02}=108.329$. Expected simple return $=10.517\%$; median simple return $=8.329\%$.
- **Edge cases:** fat tails make the mean sensitive to extreme scenarios; a single simulated path is not an expectation.
- **Unit test:** `assert np.isclose(100*np.exp(0.10), 110.5170918)`; `assert np.isclose(100*np.exp(0.10-0.02), 108.3287068)`.
- **Financial interpretation:** "expected price" is a distributional mean; "most likely price" (median under GBM) is lower when volatility is positive.

---

## 3. GBM: arithmetic drift versus log-return drift

### 3.1 Model
$$dS_t = \mu S_t\,dt + \sigma S_t\,dW_t$$
with $W_t$ a standard Brownian motion. The solution is
$$S_t = S_0 \exp\!\left[\left(\mu - \tfrac{\sigma^2}{2}\right)t + \sigma W_t\right].$$

- **Variables:** $\mu$ arithmetic (expected simple-return) drift per unit time; $\sigma$ volatility; $W_t$ Brownian motion.
- **Key identity:** the log-return drift is $\nu = \mu - \sigma^2/2$, i.e. $E[\ln(S_T/S_0)] = \nu T$.
- **Expectation:** $E[S_T] = S_0 e^{\mu T}$ (Jensen: $E[e^X]=e^{E[X]+Var(X)/2}$ for normal $X$).
- **Median:** $S_0 e^{\nu T}$.
- **Source:** standard GBM; used in earlier research and corrected there.

**Worked example:** $S_0=100$, $\mu=0.10$, $\sigma=0.20$, $T=1$.
- $\nu = 0.10 - 0.02 = 0.08$.
- $E[S_1] = 100e^{0.10} = 110.5170918$.
- Median $=100e^{0.08}=108.3287068$.
- If someone mistakenly sets $\mu=0.08$ as the arithmetic drift, $E[S_1]=108.3287$ — a 2.19% understatement of the mean. This is the classic error.

**Edge cases:** $\sigma=0$ removes the correction ($\nu=\mu$); large $\sigma$ widens the gap; negative $\mu$ with large $\sigma$ can still give a positive mean price if $S_0>0$ (mean is not monotonic in the median).

**Unit tests:**
```python
import math
S0, mu, sigma, T = 100, 0.10, 0.20, 1.0
nu = mu - 0.5*sigma**2
assert math.isclose(S0*math.exp(mu*T), 110.5170918, rel_tol=1e-9)
assert math.isclose(S0*math.exp(nu*T), 108.3287068, rel_tol=1e-9)
assert math.isclose(mu - nu, 0.5*sigma**2, rel_tol=1e-12)
```

**Financial interpretation:** use $\mu$ for expected price/return; use $\nu$ for log-return forecasting and median-like statements. Confusing them biases expected values downward by $\approx \sigma^2/2$ per unit time.

---

## 4. Volatility, covariance and correlation

### 4.1 Volatility
$$\sigma = \sqrt{\mathrm{Var}(r)}, \qquad \hat\sigma = \sqrt{\frac{1}{N-1}\sum_{t}(r_t-\bar r)^2}$$ (sample, unbiased)

- **Assumptions:** returns are the input; the estimator's expectation depends on the return definition and sampling frequency.
- **Annualization:** for i.i.d. daily returns, $\sigma_{\text{annual}} \approx \sigma_{\text{daily}}\sqrt{252}$. `ASSUMPTION`: this scaling assumes no autocorrelation and i.i.d. returns; with autocorrelation, the variance of the mean/aggregate differs.
- **Worked example:** daily returns $[0.01,-0.01,0.02]$; mean $=0.0066667$; deviations squared: $(0.0033333)^2+(0.0166667)^2+(0.0133333)^2 = 0.000011111+0.000277778+0.000177778=0.000466667$; sample variance $=0.000466667/2=0.000233333$; $\sigma=0.015275$ daily; annualized $\approx 0.015275\times\sqrt{252}=0.2423$ (24.23%).
- **Edge cases:** zero variance gives zero; a single observation gives undefined sample variance; negative prices invalidate return definitions.
- **Unit test:** reproduce the example to 1e-9; `assert np.isclose(0.0152752, np.std([0.01,-0.01,0.02], ddof=1))`.
- **Financial interpretation:** volatility is a dispersion measure, not a directional forecast; it is not the same as downside risk.

### 4.2 Covariance and correlation
$$\mathrm{Cov}(X,Y)=E[(X-\mu_X)(Y-\mu_Y)], \qquad \rho=\frac{\mathrm{Cov}(X,Y)}{\sigma_X\sigma_Y}.$$

- **Assumptions:** finite second moments; $\rho\in[-1,1]$; correlation is linear-association, not causation.
- **Portfolio variance (two assets):** $\sigma_p^2 = w_1^2\sigma_1^2 + w_2^2\sigma_2^2 + 2w_1w_2\rho\sigma_1\sigma_2$.
- **Worked example:** $w=(0.5,0.5)$, $\sigma_1=0.20$, $\sigma_2=0.30$, $\rho=0.3$: $\sigma_p^2=0.25(0.04)+0.25(0.09)+2(0.25)(0.3)(0.06)=0.01+0.0225+0.009=0.0415$; $\sigma_p=0.2037$ (20.37%).
- **Edge cases:** perfect correlation gives the weighted volatility; negative correlation reduces portfolio variance; correlation instability is common.
- **Unit test:** verify $\rho=1$ ⇒ $\sigma_p=|w_1\sigma_1+w_2\sigma_2|$ for positive weights; verify the example to 1e-9.
- **Financial interpretation:** diversification depends on correlation, not just individual volatilities.

---

## 5. VaR and Expected Shortfall (sign conventions made explicit)

**Convention:** losses are positive. Let $L=-R$ where $R$ is return, so a loss of 10% is $L=0.10$.

### 5.1 VaR
$$\mathrm{VaR}_\alpha = -\inf\{q: F_L(q)\ge \alpha\} \quad\text{(quantile of the loss distribution at level }\alpha\text{)}$$
Equivalently, at confidence $1-\beta$: $\mathrm{VaR}_{1-\beta} = -q_{R}(1-\beta)$ where $q_R$ is the return quantile.

- **Assumptions:** a specified loss distribution or historical sample; the quantile is defined (finite-sample caveat below).
- **Discrete-sample VaR:** the empirical $\alpha$-quantile of losses; with a small sample the quantile is an order statistic, so the "true" VaR is not identified without a model.
- **Worked example:** losses $[0.02,0.05,0.10,0.20,0.50]$, 5 observations, 95% VaR. The 95% quantile with `np.quantile(..., method='linear')` on $[0.02,0.05,0.10,0.20,0.50]$: position $(5-1)\times0.95=3.8$ → between 0.20 and 0.50: $0.20+0.8(0.30)=0.44$. VaR 95% = 44%. (Historical/simplex methods differ; state the method.)
- **Edge cases:** VaR is not subadditive in general; it ignores tail shape beyond the threshold; discrete samples can make VaR jump.
- **Unit test:** `np.quantile([0.02,0.05,0.10,0.20,0.50], 0.95, method='linear')` ≈ 0.44; document the method.
- **Financial interpretation:** VaR answers "how bad could the worst typical case be?"; it does not measure expected loss beyond that point.

### 5.2 Expected Shortfall (CVaR) — continuous case
$$\mathrm{ES}_\alpha = E[L \mid L \ge \mathrm{VaR}_\alpha] = \frac{1}{1-\alpha}\int_\alpha^1 q_u\,du$$
for loss quantile function $q_u$ (with $\alpha$ the tail probability, i.e. 95% → $\alpha=0.05$ in the "tail" convention; be explicit).

**Ambiguity warning:** papers differ on whether $\alpha$ is the confidence level (0.95) or the tail probability (0.05). `VERIFIED` convention used here: **$\alpha$ = tail probability** for the integral form, and confidence $=1-\alpha$. State this in every implementation.

### 5.3 Discrete-tail ES (empirical)
$$\widehat{\mathrm{ES}}_\alpha = \frac{1}{k}\sum_{i=1}^{k} L_{(i)}, \quad k=\lceil N(1-\text{confidence})\rceil$$
with $L_{(1)}\le\cdots\le L_{(N)}$ sorted losses, **if** the tail is taken as the $k$ worst losses. This is a simple estimator, not the exact integral of the empirical quantile; the exact empirical ES (with interpolation) is:
$$\mathrm{ES} = \frac{1}{1-\beta}\left[\frac{1}{N}\sum_{L_i \le q_\beta} L_i + \frac{(1-\beta)N - \#\{L_i \le q_\beta\}}{N(1-\beta)}\, q_\beta\right]$$
where $\beta$ is the confidence level. `DERIVED` from the definition; the exact form depends on quantile convention.

**Worked example:** losses $[0.02,0.05,0.10,0.20,0.50]$, 95% confidence ($\beta=0.95$), $N=5$, tail probability $0.05$, $k=\lceil 0.25\rceil=1$: worst loss $=0.50$, simple tail ES $=0.50$. The exact interpolated ES will differ; state the estimator.

**Negative VaR cases:** if the loss distribution has mass below zero (gains), VaR can be negative at high confidence (e.g. 99% when the 99% quantile of losses is negative). ES then averages that negative value plus the tail. `DERIVED`: ES is always ≥ VaR when the loss distribution is as defined, but both can be negative for very high confidence on a mostly profitable sample.

**Edge cases:** small $N$ makes the tail a single observation; ES is coherent (monotone, translation-invariant, positively homogeneous, subadditive) under the standard definition, while VaR need not be; discrete distributions can make the "conditional on exceeding VaR" definition ambiguous at the threshold.

**Unit tests:** verify ES ≥ VaR for a sample; verify a two-point distribution analytically; verify translation invariance: adding a constant $c$ to all returns raises all losses by $-c$ and shifts VaR/ES by $-c$; verify positive homogeneity.

**Financial interpretation:** ES answers "given we are in the tail, how bad is it on average?"; it is preferred for risk aggregation when coherence matters.

---

## 6. First-passage / target-arrival probability (driftless and with drift)

**Setting:** price $S_t$ under GBM with log-return drift $\nu$ and volatility $\sigma$ (per unit time). Define log price $x_t=\ln(S_t/S_0)$. A target ratio $b=S_T/S_0>0$ corresponds to log barrier $a=\ln b>0$.

### 6.1 Drifted case (inverse Gaussian first-passage time)
For $x_t=\nu t+\sigma W_t$ and barrier $a>0$, the first-passage time $\tau_a=\inf\{t:x_t\ge a\}$ has the inverse Gaussian distribution. The **probability of hitting before time $T$** is
$$P(\tau_a\le T)=\Phi\!\left(\frac{\nu T-a}{\sigma\sqrt T}\right)+e^{2\nu a/\sigma^2}\,\Phi\!\left(\frac{-a-\nu T}{\sigma\sqrt T}\right).$$
The density of $\tau_a$ is the inverse Gaussian density; its mean is $a/\nu$ (for $\nu\ne0$) and its variance is $a\sigma^2/\nu^3$.

- **Assumptions:** GBM, continuous monitoring, no barrier other than $a$, $\nu$ known and constant, $\sigma$ constant.
- **Derivation status:** standard first-passage result; `VERIFIED` as a standard formula. Earlier research corrected an erroneous closed-form shortcut and discarded it; this is the corrected form.
- **Worked example:** $S_0=100$, target $b=1.20$ ($a=0.1823216$), $\nu=0.08$, $\sigma=0.20$, $T=1$.
  - $\sigma\sqrt T=0.20$.
  - Term 1: $(0.08-0.1823216)/0.20=-0.511608$; $\Phi(-0.511608)\approx0.3045$.
  - Exponent: $2\nu a/\sigma^2 = 2(0.08)(0.1823216)/0.04 = 0.7292864$; $e^{0.7292864}\approx2.0737$.
  - Term 2: $(-0.1823216-0.08)/0.20=-1.311608$; $\Phi(-1.311608)\approx0.0948$; product $\approx0.1966$.
  - $P(\tau_a\le1)\approx0.3045+0.1966=0.5011$ (≈50.1%).
- **Conditional target-arrival time:** given hit by $T$, the conditional mean is not simply $a/\nu$; it requires the truncated inverse Gaussian. Use numerical integration or simulation for the conditional distribution. `DERIVED` caution: do not report $a/\nu$ as the conditional mean.
- **Edge cases:** $\nu=0$ (driftless) — the formula has a limit; use the driftless form or a stable numerical evaluation. $a\le0$ means already at/above target (probability 1). Large $T$ → probability → 1 for $\nu>0$. Negative $\nu$ → probability < 1 as $T\to\infty$.
- **Unit tests:** (a) $P(\tau_a\le T)\in[0,1]$; (b) as $T\to\infty$ with $\nu>0$, →1; (c) as $\sigma\to0$ with $\nu>0$, →1 for $a>0$; (d) Monte Carlo cross-check with tolerance; (e) $\nu=0$ limit matches the driftless expression.
- **Financial interpretation:** this is a probability of reaching a level by a date, not a forecast of the price; it assumes GBM and continuous monitoring, so real discrete-time markets differ.

### 6.2 Driftless case
For $\nu=0$,
$$P(\tau_a\le T)=2\,\Phi\!\left(-\frac{a}{\sigma\sqrt T}\right).$$
- **Worked example:** $a=0.1823216$, $\sigma=0.20$, $T=1$: $a/(\sigma\sqrt T)=0.911608$; $\Phi(-0.911608)\approx0.1812$; ×2 = 0.3624 (36.2%).
- **Edge cases:** $a=0$ → 1; symmetry for negative barriers.

### 6.3 What this does **not** say
- It is not the probability that the price equals the target at $T$ (that is zero for continuous distributions).
- It is not a forecast of arrival time; it is a first-passage probability under a model.
- Discrete monitoring (daily closes) changes the probability; the continuous-monitoring formula is an idealization.

---

## 7. Monte Carlo simulation

### 7.1 GBM paths
$$S_{t+\Delta t}=S_t\exp\!\left[(\mu-\tfrac{\sigma^2}{2})\Delta t+\sigma\sqrt{\Delta t}\,Z\right], \quad Z\sim N(0,1).$$

- **Assumptions:** independent increments; constant parameters; GBM dynamics.
- **Python sketch:**
```python
import numpy as np
def gbm_paths(S0, mu, sigma, T, n_steps, n_paths, rng):
    dt = T/n_steps
    drift = (mu - 0.5*sigma**2)*dt
    shock = sigma*np.sqrt(dt)*rng.standard_normal((n_paths, n_steps))
    log_paths = np.log(S0) + np.cumsum(drift + shock, axis=1)
    return np.exp(log_paths)
```
- **Worked example:** $S_0=100$, $\mu=0.10$, $\sigma=0.20$, $T=1$, $n\_steps=252$, $n\_paths=100000$; the terminal mean should be ≈110.52 and the median ≈108.33 in expectation, with Monte Carlo error ~$\sigma_{S_T}/\sqrt{n}$.
- **Edge cases:** too few paths → noisy tail estimates; discreteness of steps vs continuous monitoring; seed dependence; correlated paths require a covariance structure.
- **Unit tests:** terminal mean/median close to analytic within Monte Carlo tolerance; path endpoints positive; sum of log increments equals log terminal minus log start; independence of increments (lag-1 autocorrelation near 0 in a large sample).
- **Financial interpretation:** Monte Carlo estimates expectations and tail probabilities under the model; it does not create information.

**Monte Carlo error:** for an estimate $\hat\theta$ with variance $s^2/n$, standard error $s/\sqrt{n}$; a 95% interval is roughly $\hat\theta\pm1.96s/\sqrt{n}$ (for approximately normal estimators). Tail estimates have much larger relative error; use variance reduction or more paths.

---

## 8. ARIMA and GARCH (conceptual specifications)

### 8.1 ARIMA(p,d,q)
$$\phi(L)(1-L)^d y_t = c + \theta(L)\varepsilon_t,\quad \varepsilon_t\sim N(0,\sigma_\varepsilon^2).$$
- **Purpose:** model linear autocorrelation in a series after differencing; not a price-level model by itself.
- **Assumptions:** stationarity after differencing (or specified), stable AR roots, innovation whiteness.
- **Limitations:** linear; does not model volatility clustering; returns are often close to unpredictable, so ARIMA on returns may have little signal.
- **Validation:** out-of-sample rolling forecasts; information criteria are for selection, not proof of skill.
- **Unit tests:** reproduce a known simulated AR(1) with known parameters; verify differencing and lag alignment; verify that a random series has no stable AR structure.

### 8.2 GARCH(1,1)
$$\sigma_t^2 = \omega + \alpha\varepsilon_{t-1}^2 + \beta\sigma_{t-1}^2,$$
$$\varepsilon_t=\sigma_t z_t,\quad z_t\sim(0,1).$$
- **Purpose:** model volatility clustering and conditional heteroscedasticity.
- **Assumptions:** $\omega>0$, $\alpha,\beta\ge0$, $\alpha+\beta<1$ for stationarity; innovations with finite variance.
- **Limitation:** models volatility, not direction; VaR/ES forecasts require a return model plus volatility model.
- **Unit tests:** check stationarity condition; simulate and verify unconditional variance $\omega/(1-\alpha-\beta)$; verify positive variances; verify persistence interpretation.

---

## 9. Technical indicators (definitions only; not forecasts)

- **Simple moving average:** $\mathrm{MA}_t=\frac{1}{n}\sum_{i=0}^{n-1}P_{t-i}$.
- **Exponential moving average:** $\mathrm{EMA}_t=\alpha P_t+(1-\alpha)\mathrm{EMA}_{t-1}$, $\alpha=2/(n+1)$.
- **RSI:** $\mathrm{RSI}=100-\frac{100}{1+\text{RS}}$, $\text{RS}=\frac{\text{avg gain}}{\text{avg loss}}$ over a window (with zero-loss handling defined explicitly).
- **MACD:** $\text{MACD}=\text{EMA}_{12}-\text{EMA}_{26}$; signal $= \text{EMA}_{9}(\text{MACD})$; histogram $= \text{MACD}-\text{signal}$.
- **ATR:** average true range, with true range $\max(H-L,\ |H-P_{prev}|,\ |L-P_{prev}|)$.
- **Bollinger:** $\text{middle}=\text{MA}_n$, $\text{upper/middle/lower}=\text{MA}_n\pm k\cdot\sigma_n$ (population or sample SD — state which).
- **Assumptions:** trailing windows; no lookahead; adjustments consistent with price series.
- **Unit tests:** verify EMA recursion against a manual loop; verify ATR with a hand-computed range; verify Bollinger width scales with $\sigma$.
- **Financial interpretation:** indicators are descriptive transformations; they are not evidence of predictive ability.

---

## 10. Quantile regression and pinball loss

### 10.1 Pinball (check) loss
$$\rho_\tau(u)=u(\tau-\mathbb{1}\{u<0\})=\begin{cases}\tau u,&u\ge0\\(1-\tau)u,&u<0\end{cases}$$
with $u=y-\hat q_\tau(x)$.

- **Interpretation:** asymmetric linear loss; the minimizer estimates the $\tau$-quantile under appropriate conditions.
- **Source:** CQR paper eq. (6).
- **Worked example:** $\tau=0.1$, $u=-0.05$: $\rho=1.1\times(-0.05)=-0.055$. (Loss can be negative for $u<0$ because it is a check function, not a non-negative loss; do not misinterpret as a cost.)
- **Edge cases:** $\tau=0.5$ is absolute loss; $\tau=0$ or $1$ degenerates; quantile crossing can occur with separate models.
- **Unit tests:** verify pinball against the piecewise definition; verify that minimizing over a constant recovers an empirical quantile (approximately, depending on convention); verify $\tau=0.5$ equals MAE.
- **Financial interpretation:** quantile regression targets conditional quantiles; it is not a probability forecast without calibration.

---

## 11. Split conformal and finite-sample quantiles

### 11.1 Split conformal (absolute residual score)
Given proper training set $I_1$ and calibration set $I_2$, scores $R_i=|Y_i-\hat\mu(X_i)|$, $i\in I_2$. Let
$$Q_{1-\alpha}(R;I_2)=\text{the } \lceil(1-\alpha)(|I_2|+1)\rceil\text{-th smallest score (with convention for out-of-range)}.$$
Interval: $[\hat\mu(X_{n+1})-Q,\ \hat\mu(X_{n+1})+Q]$.

- **Guarantee:** $P(Y_{n+1}\in C(X_{n+1}))\ge1-\alpha$ under exchangeability, with the finite-sample bound $1-\alpha+1/(n_2+1)$ when scores are distinct.
- **Assumptions:** exchangeability; disjoint calibration; score computed without the test point; scores real-valued.
- **Worked example:** $n_2=9$, $\alpha=0.1$: rank $=\lceil0.9\times10\rceil=9$ → the 9th smallest of 9 (the maximum). With 10 calibration points, rank $=\lceil0.9\times11\rceil=10$ → the 10th smallest.
- **Edge cases:** ties weaken the sharper bound; $n_2$ too small gives $Q=\infty$ in some conventions; the guarantee is marginal, not conditional.
- **Unit tests:** verify the rank formula; verify coverage in a simulated exchangeable setting within Monte Carlo error; verify that using the training set as calibration invalidates the guarantee (conceptual test).
- **Financial interpretation:** intervals are marginal over the draw; they do not guarantee 90% coverage for each stock/regime.

### 11.2 Original signed CQR score
For lower/upper quantile estimates $\hat q_{\alpha/2}$, $\hat q_{1-\alpha/2}$:
$$E_i=\max\!\left(\hat q_{\alpha/2}(X_i)-Y_i,\ Y_i-\hat q_{1-\alpha/2}(X_i)\right).$$
Interval: $[\hat q_{\alpha/2}(X_{n+1})-Q_{1-\alpha}(E;I_2),\ \hat q_{1-\alpha/2}(X_{n+1})+Q_{1-\alpha}(E;I_2)]$.

- **Why signed:** accounts for both under- and over-coverage; a purely absolute residual can be overly conservative or mis-centered.
- **Worked example:** $\hat q_{lo}=98$, $\hat q_{hi}=102$, $Y=105$: $E=\max(98-105,105-102)=\max(-7,3)=3$.
- **Edge cases:** quantile crossing (lo > hi) produces odd scores; ties; the sharper $1-\alpha+1/(n+1)$ bound requires distinct scores.
- **Unit tests:** verify the signed score formula; verify coverage simulation; verify that clipping scores to zero changes coverage (and loses the exact guarantee unless adjusted).
- **Financial interpretation:** the interval can shift with the point estimate; width adapts if the quantile models are adaptive.

**Zero-clipped variant (important distinction):** replacing $E_i$ by $\max(0,E_i)$ can improve efficiency but generally breaks the exact finite-sample guarantee unless the calibration/quantiles are adjusted. The platform should treat zero-clipping as an **experimental variant**, not the default, and validate coverage empirically. `VERIFIED` as a caution; exact behavior depends on implementation.

---

## 12. Adaptive Conformal Inference (ACI)

### 12.1 Update rule
Let $\alpha_t\in(0,1)$ be the miscoverage level at time $t$, and let $\text{err}_t=\mathbb{1}\{Y_t\notin C_t\}$ (1 if the interval missed). A common update is
$$\alpha_{t+1}=\alpha_t+\gamma(\alpha-\text{err}_t),$$
with $\gamma>0$ a step size and $\alpha$ the target miscoverage.

- **Assumptions:** a sequence of predictions; a defined miss indicator; the bound's assumptions hold; the step size is chosen appropriately.
- **Finite-time bound:** Proposition 4.1 of Gibbs & Candès gives a bound on cumulative miscoverage involving the initial level, the step size, and the sequence; the exact form must be quoted from the source (earlier extraction flagged ambiguity between additive and denominator forms; `MATHEMATICAL_CORRECTIONS.md` records the resolution).
- **Worked example (illustrative update only, not a guarantee):** $\alpha=0.1$, $\gamma=0.01$, $\alpha_1=0.1$; if $\text{err}_1=1$ (miss), $\alpha_2=0.1+0.01(0.1-1)=0.091$. If $\text{err}_2=0$, $\alpha_3=0.091+0.01(0.1-0)=0.100$. The level moves toward the target when misses exceed the target and away when they do not.
- **Edge cases:** $\gamma$ too large can destabilize; infinite prediction sets can occur if the quantile level leaves $[0,1]$ without clipping (clipping loses the guarantee); delayed outcomes require care with overlapping horizons.
- **Unit tests:** verify the update arithmetic; verify that a long run with constant miss rate drives the average toward the target under the paper's conditions; verify that clipping is not silently applied in a way that changes the guarantee.
- **Financial interpretation:** ACI is an adaptive coverage controller; it is not a promise of 90% coverage at every date.

---

## 13. Conformal PID

### 13.1 Structure
A PID-style controller updates a coverage/quantile state using proportional, integral and derivative terms of the coverage error, with saturation/clipping to keep the state valid.

- **Propositions 1 and 2 (Angelopoulos, Candès, Tibshirani):** provide bounds for the PID control; denominators $\eta T$ confirmed; separation of P/I/D control is explicit.
- **Assumptions:** a coverage-error stream; a step size; saturation rules; the underlying conformal assumption or an explicit relaxation.
- **Worked example (illustrative):** target miscoverage $\alpha=0.1$; cumulative error exceeds target → integral term increases the level; proportional term responds to current error; derivative term responds to the rate of change. Exact parameterization must follow the paper.
- **Edge cases:** controller instability with large gains; saturation behavior; distinguishing PID from simple quantile tracking (PID adds integral/derivative action).
- **Unit tests:** verify that the controller reduces cumulative error in a synthetic drift scenario; verify that it does not replace the conformal calibration step; verify parameter sensitivity.
- **Financial interpretation:** useful for online adaptation; not a substitute for a valid conformal baseline.

---

## 14. Weighted conformal and coverage-gap bounds

### 14.1 Weighted empirical distribution
With weights $w_i\ge0$, $\sum w_i=1$ (or normalized), the weighted quantile is the smallest $q$ such that $\sum_{i:r_i\le q}w_i\ge\tau$.

### 14.2 Coverage-gap bound
Nonexchangeable conformal (Barber et al.) gives, under the paper's assumptions, coverage at least
$$1-\alpha - \sum_i \tilde w_i\, d_{\mathrm{TV}}\big(R(Z),R(Z_i)\big)$$
(with the exact weighting and terms as in the source; the bound is a weighted sum of total variation distances between residual vectors after swaps). A deterministic inequality gives $\sum_{i\in S(r)}w_i\le\alpha$ for the "strange" set.

- **Assumptions:** the paper's conditions (symmetric algorithm or tagged/nonsymmetric handling; independent data for the contamination/multiplicative variant; randomization for the index $K$ in full conformal); weights fixed without test outcomes.
- **Worked example (illustrative):** if the weighted TV sum is $0.02$ and $\alpha=0.1$, the bound gives coverage at least $0.88$ — a worst-case floor, not an expected coverage. Do not present this as observed coverage.
- **Edge cases:** the bound can be extremely loose; ties; the randomization requirement; weights that depend on the test point invalidate the guarantee.
- **Unit tests:** verify the weighted quantile; verify the deterministic inequality on random weights; verify that a TV-based bound is non-negative and can exceed 1 (clamp interpretation is a separate decision); verify the randomization draw.
- **Financial interpretation:** the gap quantifies how much non-exchangeability could cost; it is a diagnostic, not a calibrated interval width.

---

## 15. Effective sample size

### 15.1 AR(1) positive autocorrelation
For a stationary AR(1) with autocorrelation $\rho$, the variance of the sample mean is inflated by approximately
$$\text{DEFF}\approx \frac{1+\rho}{1-\rho}, \qquad n_{\text{eff}}\approx n\frac{1-\rho}{1+\rho}.$$
- **Assumptions:** AR(1) approximation, stationarity, constant $\rho$.
- **Worked example:** $n=1000$, $\rho=0.3$: DEFF $=1.3/0.7=1.857$; $n_{\text{eff}}\approx538.5$.
- **Edge cases:** negative $\rho$ reduces DEFF (below 1 is possible under the approximation); strong/non-constant autocorrelation violates the approximation; overlapping h-period returns have a different structure.
- **Unit tests:** verify the formula; simulate AR(1) and check the variance of the mean approximately matches DEFF; test $\rho=0$ → DEFF 1.
- **Financial interpretation:** effective sample size, not raw count, governs the precision of estimated means and the strength of statistical evidence.

### 15.2 Overlapping h-period returns
For $h$-day overlapping returns, observations are correlated; a common approximation is $n_{\text{eff}}\approx n/h$ (or a more precise autocorrelation-based calculation). `ASSUMPTION`/approximation: use only as a planning heuristic; compute the actual autocorrelation structure for the test.
- **Worked example:** $n=252$, $h=5$: $n_{\text{eff}}\approx50.4$.
- **Edge cases:** small $n$ relative to $h$ makes the approximation poor; the exact factor depends on the overlap structure and autocorrelation.

---

## 16. Moving-block bootstrap

- **Purpose:** estimate sampling variability of a statistic under dependence by resampling blocks of consecutive observations.
- **Requirements:** block length $b$ at least as long as the dependence scale (and often $\ge h$ for overlapping horizons); enough blocks; a consistent statistic.
- **Assumptions:** approximate stationarity within blocks; block length chosen; the bootstrap mimics the dependence.
- **Worked example (illustrative):** $n=252$, $b=21$ → about 12 blocks (with overlap); resample blocks with replacement to form a bootstrap sample of length $n$; recompute the statistic; repeat B times.
- **Edge cases:** too small $b$ → understates dependence; too large $b$ → too few distinct blocks; nonstationarity; circular vs non-circular wrapping.
- **Unit tests:** verify block construction and lengths; verify bootstrap sample size; verify that a i.i.d. statistic recovers the naive bootstrap approximately; verify coverage of a bootstrap confidence interval in a simple dependent simulation.
- **Financial interpretation:** use for confidence intervals and test statistics under serial dependence; not a substitute for a causal model.

---

## 17. Newey–West / HAC standard errors

For a series of score/gradient contributions $g_t$, the HAC variance estimator is
$$\hat\Omega = \hat\Gamma_0 + \sum_{\ell=1}^{L} w_\ell(\hat\Gamma_\ell+\hat\Gamma_\ell^\top),$$
with Bartlett weights $w_\ell=1-\ell/(L+1)$, and $\hat\Gamma_\ell=\frac{1}{n}\sum_t g_t g_{t-\ell}^\top$.

- **Assumptions:** stationarity/ergodicity; a chosen truncation $L$; finite fourth moments (for asymptotic normality under conditions).
- **Worked example (illustrative):** scalar $g_t$ with $\hat\Gamma_0=1$, $\hat\Gamma_1=0.2$, $L=1$: $\hat\Omega=1+2(1-1/2)(0.2)=1.2$. (Two-sided sum gives the factor 2.)
- **Edge cases:** $L$ choice affects bias/variance; HAC can be noisy in small samples; with overlapping horizons, $L$ should reflect the overlap.
- **Unit tests:** verify the Bartlett weights; verify the example; verify that HAC ≥ HC0 in simple positive-autocorrelation cases (not guaranteed in all configurations); check symmetry.
- **Financial interpretation:** HAC corrects standard errors for autocorrelation/heteroscedasticity; it does not fix model misspecification or look-ahead bias.

---

## 18. Multiple-hypothesis testing

- **Bonferroni:** reject if $p_{(k)}\le \alpha/m$ for the $k$-th ordered p-value (or control FWER by $\alpha/m$ per test). Valid under arbitrary dependence for FWER control (Bonferroni).
- **Holm:** step-down procedure; uniformly more powerful than Bonferroni under the same FWER goal; does not require independence.
- **Benjamini–Hochberg:** controls FDR under independence or positive dependence (PRDS); reject the largest $k$ with $p_{(k)}\le k\alpha/m$, then all below.
- **Worked example:** $m=4$, $\alpha=0.05$, p-values $[0.01,0.04,0.03,0.20]$ sorted $[0.01,0.03,0.04,0.20]$. BH thresholds: $0.0125,0.025,0.0375,0.05$. The largest $k$ with $p_{(k)}\le$ threshold is $k=1$ (0.01 ≤ 0.0125); 0.03 > 0.025. So BH rejects only the first. Holm: compare 0.01 ≤ 0.0125 (reject), 0.03 ≤ 0.025? no → stop; reject one.
- **Edge cases:** dependence invalidates BH's FDR guarantee in general (PRDS needed); p-value validity under overlapping observations requires correction for dependence (e.g. block bootstrap or effective-sample-size adjustments); pre-registration matters.
- **Unit tests:** verify BH step; verify Holm step; verify Bonferroni; verify that a known independent simulation recovers nominal FDR approximately.
- **Financial interpretation:** with many horizons/stocks/models, false discoveries are likely; correction is mandatory before claiming "significant" edge.

---

## 19. Probability calibration

### 19.1 Reliability / ECE
Partition predictions into bins $B_m$; $\mathrm{ECE}=\sum_m \frac{|B_m|}{N}\,|\mathrm{acc}(B_m)-\mathrm{conf}(B_m)|$.

- **Assumptions:** binning scheme; sufficient data per bin; ECE is binning-dependent and not a proper scoring rule.
- **Worked example:** 2 bins: bin 1 has 100 predictions, mean confidence 0.8, accuracy 0.75; bin 2 has 100, confidence 0.6, accuracy 0.65. ECE $=0.5|0.75-0.8|+0.5|0.65-0.6|=0.5(0.05)+0.5(0.05)=0.05$.
- **Edge cases:** ECE can be gamed by binning; small bins are noisy; calibration does not imply discrimination; a model can be calibrated but uninformative.
- **Unit tests:** verify the ECE arithmetic; verify a perfectly calibrated synthetic set gives ~0; verify that binning changes ECE.
- **Financial interpretation:** calibration means probabilities match observed frequencies; it does not mean the direction is right.

### 19.2 Temperature scaling
$p_{\text{temp}}=\mathrm{softmax}(z/T)$ with $T>0$ fit on a calibration set (typically by minimizing NLL).

- **Assumptions:** a single temperature; a calibration set disjoint from training/evaluation as appropriate; logits from a calibrated-to-be-scaled model.
- **Caveat:** no guaranteed out-of-sample ECE improvement; can hurt on small calibration sets or distribution shift; NLL may improve while ECE does not.
- **Worked example:** logits $[2,1,0]$, $T=1$ → softmax $[0.665,0.245,0.090]$; $T=2$ → logits/T $[1,0.5,0]$ → softmax $[0.576,0.307,0.117]$ (values approximate). Verify numerically.
- **Edge cases:** $T\to\infty$ → uniform; $T\to0$ → one-hot; fitting $T$ on the test set leaks.
- **Unit tests:** verify softmax; verify temperature ordering; verify that fitting on test is flagged as leakage; verify NLL computation.
- **Financial interpretation:** temperature changes confidence, not information; use it only with validation and reporting.

---

## 20. Selective prediction and abstention

### 20.1 Risk–coverage
For a score/confidence $s$ and threshold $\lambda$: accept if $s\ge\lambda$. Coverage $=P(\text{accept})$; risk $=P(\text{error}\mid\text{accept})$.

- **Framework:** selective classification (Geifman & El-Yaniv) and modern risk–coverage curves.
- **Worked example:** 100 predictions, 80 accepted with 4 errors → coverage 0.80, risk 0.05. As threshold rises, coverage falls and risk typically falls (not guaranteed monotone in finite samples).
- **Edge cases:** selective risk can increase with a stricter threshold on small samples; abstention changes the population; selective publication biases overall accuracy.
- **Unit tests:** verify coverage/risk arithmetic; verify that abstaining on all gives undefined risk (define handling); verify a monotone score threshold behavior on synthetic data.
- **Financial interpretation:** abstention is a feature, not a failure; publishing only easy cases must be disclosed.

### 20.2 Selective-publication bias
If only forecasts passing a gate are shown, overall accuracy on published forecasts can look better than the system's true accuracy. Report published and withheld separately; do not compute one blended "accuracy" without disclosure.

- **Mitigation:** log every forecast and outcome; report coverage, abstention rate, risk on accepted, and a full ledger.
- **Unit test:** construct a dataset with known abstentions; verify that the published-only accuracy differs from the full accuracy and that both are reported.

---

## 21. Market regime detection (conceptual)

- **Purpose:** condition evaluation/uncertainty on observable regimes (e.g. volatility level, trend, liquidity).
- **Methods:** threshold on realized volatility; clustering; regime-switching models (e.g. Markov switching); change-point detection.
- **Assumptions:** observable proxies; a defined regime; stability long enough for evaluation.
- **Risks:** regime labels can leak future information if defined with full-sample statistics; changing regimes invalidate pooled estimates.
- **Unit tests:** verify that a regime label computed with future data is flagged (leak test); verify that regime-conditional sample sizes are reported.
- **Financial interpretation:** regime conditioning improves interpretation, not automatically forecast accuracy.

---

## 22. Point-in-time information availability

- **Principle:** every feature at time $t$ may use only information with an availability timestamp $\le t$ (decision time), not the event timestamp.
- **Common error:** using announcement date when the information was released earlier, or using report date when publication was later; using restated fundamentals; using index membership computed after the fact.
- **Implementation:** store `available_at` for every input; join on `available_at <= decision_time`; test for leaks by shuffling/shifting future data and checking for predictive gains that disappear.
- **Worked example:** earnings event on date $E$, released $E+1$ at 16:00; a decision at $E$ close must not use it. `DERIVED` rule.
- **Edge cases:** time zones (IST vs UTC); after-hours releases; restated data; corporate-action adjustments; index rebalancing announced vs effective.
- **Unit tests:** construct a leak where a feature uses the next day's price; verify the pipeline catches it; verify a correctly point-in-time feature shows no future-dependent signal.
- **Financial interpretation:** point-in-time correctness is a prerequisite for any backtest credibility.

---

## 23. Summary of corrections carried forward

- GBM arithmetic drift vs log drift: use $\mu$ for expected price, $\nu=\mu-\sigma^2/2$ for log drift/median. (§3)
- First-passage: use the inverse-Gaussian-based formula; discard earlier simplified shortcuts. (§6)
- CQR: signed score $E_i=\max(\hat q_{lo}-Y_i,\,Y_i-\hat q_{hi})$; zero-clipping is a variant with different guarantees. (§11.2)
- Split conformal finite-sample: rank $\lceil(1-\alpha)(n_2+1)\rceil$; bound $1-\alpha+1/(n_2+1)$ under distinctness. (§11.1)
- Effective sample size: AR(1) $n(1-\rho)/(1+\rho)$; overlapping $h$ returns approximate $n/h$ only as a heuristic. (§15)
- ACI/PID: controller, not a guarantee; exact bounds from source; denominators $\eta T$ for PID. (§12–13)
- Weighted conformal: coverage-gap bound with TV terms; randomization and assumptions required. (§14)
- Calibration: temperature scaling has no guaranteed ECE improvement. (§19.2)
- Selective prediction: published-only accuracy is biased; report withheld separately. (§20.2)

---

*End of Mathematical Formulas.*