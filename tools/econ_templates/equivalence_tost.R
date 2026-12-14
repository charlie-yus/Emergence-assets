# Two One-Sided Tests (TOST) equivalence testing for null/no-effect claims.
# Never treat p > 0.10 alone as evidence of zero effect; lock meaningful bounds [-bound, +bound].

tost_equivalence <- function(beta, se, df = Inf, bound = 0.05, alpha = 0.05) {
  stopifnot(
    is.finite(beta), is.finite(se), se > 0, df > 0,
    is.finite(bound), bound > 0, alpha > 0, alpha < 0.5
  )
  upper <- pt((beta - bound) / se, df)
  lower <- pt(-(beta + bound) / se, df)
  equivalent <- max(upper, lower) < alpha
  margin <- qt(1 - alpha, df) * se
  wide <- qt(1 - alpha / 2, df) * se
  list(
    beta = beta,
    se = se,
    df = df,
    bound = bound,
    alpha = alpha,
    p_upper = upper,
    p_lower = lower,
    p_tost = max(upper, lower),
    ci90_lo = beta - margin,
    ci90_hi = beta + margin,
    ci95_lo = beta - wide,
    ci95_hi = beta + wide,
    one_sided_upper = beta + margin,
    one_sided_lower = beta - margin,
    is_equivalent = equivalent,
    claim_boundary_text = sprintf(
      'At alpha=%g, equivalence within (-%g, %g) %s; no claim of exact zero.',
      alpha, bound, bound, if (equivalent) 'supported' else 'not established'
    )
  )
}

batch_tost_table <- function(res_dt, bounds = c(0.02, 0.05, 0.10), alpha = 0.05) {
  stopifnot(all(c('label', 'beta', 'se') %in% names(res_dt)), length(bounds) > 0, nrow(res_dt) > 0)
  data.table::rbindlist(lapply(seq_len(nrow(res_dt)), function(index) {
    degrees <- if ('df' %in% names(res_dt)) res_dt$df[index] else Inf
    data.table::rbindlist(lapply(bounds, function(limit) {
      c(list(label = res_dt$label[index]), tost_equivalence(res_dt$beta[index], res_dt$se[index], degrees, limit, alpha))
    }))
  }))
}
