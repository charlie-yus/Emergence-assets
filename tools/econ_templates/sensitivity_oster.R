# Omitted-variable sensitivity helpers: Oster (2019) delta & Cinelli-Hazlett (2020) RV_q.
# Requires: fixest (only when using sensitivity_from_fits).

oster_delta <- function(
    beta_short, r2_short, beta_long, r2_long,
    r2_max = NULL, delta_target = 1, beta_null = 0,
    var_y = NULL, var_x = NULL, var_x_resid = NULL) {
  if (is.null(r2_max)) r2_max <- min(1, 1.3 * r2_long)
  values <- c(r2_short, r2_long, r2_max)
  stopifnot(
    all(is.finite(c(values, beta_short, beta_long, beta_null, delta_target))),
    all(values >= 0 & values <= 1)
  )
  gain <- r2_long - r2_short
  if (r2_max < r2_long) stop('R2 maximum below long-model R2')
  bias <- if (gain > 0) (beta_short - beta_long) * (r2_max - r2_long) / gain else NA_real_
  delta <- if (is.na(bias)) NA_real_ else if (beta_long == beta_null) 0 else if (bias == 0) Inf else (beta_long - beta_null) / bias
  result <- list(
    delta = delta,
    beta_star = beta_long - delta_target * bias,
    r2_max = r2_max,
    sign_flip = beta_short * beta_long < 0,
    method = 'proportional-selection shortcut',
    status = if (gain <= 0) 'no R2 gain' else if (!bias) 'zero bias slope' else 'ok'
  )
  if (is.null(var_y) && is.null(var_x) && is.null(var_x_resid)) return(result)
  stopifnot(
    length(c(var_y, var_x, var_x_resid)) == 3,
    all(is.finite(c(var_y, var_x, var_x_resid))),
    var_y > 0, var_x_resid > 0, var_x >= var_x_resid
  )
  result$method <- 'full moment equation'
  if (gain <= 0) return(result)
  shift <- beta_short - beta_long
  exposure <- var_x - var_x_resid
  explained <- gain * var_y + shift^2 * var_x
  omitted <- (r2_max - r2_long) * var_y
  numerator <- var_x_resid * c(0, explained, 2 * shift * var_x, exposure)
  denominator <- c(shift * var_x * omitted, exposure * omitted, shift * var_x * var_x_resid, exposure * var_x_resid)
  powers <- (beta_long - beta_null)^(0:3)
  result$delta <- if (beta_long == beta_null) 0 else sum(numerator * powers) / sum(denominator * powers)
  equation <- numerator - delta_target * denominator
  roots <- polyroot(equation)
  candidates <- Re(roots[abs(Im(roots)) < 1e-8])
  admissible <- (omitted + var_x_resid * candidates^2) > 0 &
    (explained + 2 * shift * var_x * candidates + exposure * candidates^2) > 0
  result$beta_roots <- sort(unique(beta_long - candidates[admissible]))
  if (omitted == 0) result$beta_roots <- beta_long
  result$beta_star <- if (length(result$beta_roots) == 1) result$beta_roots else NA_real_
  result$status <- if (length(result$beta_roots) == 1) 'ok' else 'no unique admissible root'
  result
}

cinelli_hazlett_rv <- function(t_stat, df, q = 1, alpha = 0.05) {
  stopifnot(is.finite(t_stat), is.finite(df), df > 1, is.finite(q), q >= 0, alpha > 0, alpha < 1)
  f <- abs(t_stat) / sqrt(df)
  fq <- q * f
  critical <- qt(1 - alpha / 2, df - 1) / sqrt(df - 1)
  adjusted <- max(0, fq - critical)
  rv <- function(value) 2 * value / (sqrt(value^2 + 4) + value)
  rv_qa <- if (adjusted * critical > 1) 1 - (critical / fq)^2 else rv(adjusted)
  list(partial_r2 = t_stat^2 / (t_stat^2 + df), f = f, f_q = fq, rv_q = rv(fq), rv_qa = rv_qa, df = df)
}

sensitivity_from_fits <- function(fit_short, fit_long, term, r2_max = NULL, alpha = 0.05) {
  stopifnot(
    inherits(fit_short, 'fixest'), inherits(fit_long, 'fixest'),
    identical(fixest::obs(fit_short), fixest::obs(fit_long)),
    identical(fit_short$method, 'feols'), identical(fit_long$method, 'feols')
  )
  short <- fit_short$coeftable[term, ]
  long <- fit_long$coeftable[term, ]
  outcome <- function(fit) as.numeric(model.matrix(fit, type = 'lhs'))
  stopifnot(
    identical(outcome(fit_short), outcome(fit_long)),
    is.null(fit_short$weights), is.null(fit_long$weights),
    identical(fit_short$fixef_id, fit_long$fixef_id)
  )
  design <- model.matrix(fit_long, type = 'rhs')
  baseline <- model.matrix(fit_short, type = 'rhs')
  stopifnot(
    all(colnames(baseline) %in% colnames(design)),
    isTRUE(all.equal(unname(as.matrix(baseline)), unname(as.matrix(design[, colnames(baseline), drop = FALSE])), check.attributes = FALSE))
  )
  if (length(fit_long$fixef_id)) design <- fixest::demean(design, fit_long$fixef_id)
  treatment <- design[, term]
  residual_variance <- function(columns) {
    controls <- design[, setdiff(columns, c(term, '(Intercept)')), drop = FALSE]
    var(lm.fit(cbind(1, controls), treatment)$residuals)
  }
  statistic <- summary(fit_long, vcov = 'iid')$coeftable[term, 3]
  list(
    oster = oster_delta(
      short[[1]], fixest::r2(fit_short, 'r2')[[1]],
      long[[1]], fixest::r2(fit_long, 'r2')[[1]],
      r2_max,
      var_y = var(outcome(fit_long)),
      var_x = residual_variance(colnames(baseline)),
      var_x_resid = residual_variance(colnames(design))
    ),
    cinelli = cinelli_hazlett_rv(statistic, nobs(fit_long) - fit_long$nparams, alpha = alpha)
  )
}
