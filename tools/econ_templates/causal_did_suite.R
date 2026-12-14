# Staggered DID & sensitivity suite: Sun-Abraham, Callaway-Sant'Anna, and HonestDiD breakdown.
# Requires: data.table, fixest, did, HonestDiD.

.ek_panel <- function(dt, id, time) {
  years <- dt[[time]]
  stopifnot(
    nrow(dt) > 0, id %in% names(dt), !anyNA(dt[[id]]),
    is.numeric(years), all(is.finite(years)), all(years == floor(years))
  )
  if (anyDuplicated(data.frame(id = dt[[id]], time = years))) stop('Duplicate panel key')
}

.ek_cohorts <- function(dt, id, time, cohort) {
  .ek_panel(dt, id, time)
  data <- as.data.frame(dt)
  adoption <- data[[cohort]]
  stopifnot(
    is.numeric(adoption), !anyNA(adoption), all(adoption == floor(adoption)),
    all(diff(sort(unique(data[[time]]))) == 1),
    nrow(unique(data[c(id, cohort)])) == length(unique(data[[id]]))
  )
  adoption[adoption > max(data[[time]])] <- 0
  stopifnot(any(adoption > 0), all(adoption == 0 | adoption > min(data[[time]])))
  data[[cohort]] <- adoption
  data
}

run_sun_abraham <- function(dt, y, g_var, t_var, id_var, controls = NULL, cluster_var = id_var, ref_period = -1L) {
  data <- .ek_cohorts(dt, id_var, t_var, g_var)
  stopifnot(length(ref_period) == 1, ref_period < 0, ref_period == floor(ref_period))
  data[[g_var]][data[[g_var]] == 0] <- max(data[[t_var]]) + 1
  event <- sprintf('sunab(%s,%s,ref.p=%d)', g_var, t_var, ref_period)
  formula <- as.formula(sprintf('%s ~ %s | %s + %s', y, paste(c(event, controls), collapse = '+'), id_var, t_var))
  fit <- fixest::feols(formula, data = data, vcov = reformulate(cluster_var), data.save = TRUE)
  raw <- fit$coefficients
  cells <- grep(':cohort::', names(raw), fixed = TRUE, value = TRUE)
  times <- as.integer(sub('^.*::(-?[0-9]+):cohort::.*$', '\\1', cells))
  periods <- sort(unique(times))
  stopifnot(length(periods) > 0, !anyNA(times), !ref_period %in% periods)
  design <- model.matrix(fit, type = 'rhs')[, cells, drop = FALSE]
  weights <- sweep(outer(periods, times, '=='), 2, colSums(design), '*')
  weights <- weights / rowSums(weights)
  covariance <- weights %*% fit$cov.scaled[cells, cells, drop = FALSE] %*% t(weights)
  dimnames(covariance) <- list(as.character(periods), as.character(periods))
  beta <- setNames(drop(weights %*% raw[cells]), periods)
  errors <- sqrt(diag(covariance))
  aggregated <- summary(fit, agg = 'period')$coeftable
  locations <- match(paste0(t_var, '::', periods), rownames(aggregated))
  stopifnot(
    !anyNA(locations),
    max(abs(aggregated[locations, 1] - beta)) < 1e-7,
    max(abs(aggregated[locations, 2] - errors)) < 1e-7
  )
  degrees <- fixest::degrees_freedom(fit, 't')
  margin <- qt(0.975, degrees) * errors
  dynamic <- data.table::data.table(
    rel_time = periods, beta = beta, se = errors,
    p_value = 2 * pt(-abs(beta / errors), degrees),
    ci95_lo = beta - margin, ci95_hi = beta + margin
  )
  pre <- periods < 0
  statistic <- if (any(pre)) drop(crossprod(beta[pre], solve(covariance[pre, pre, drop = FALSE], beta[pre]))) else NA_real_
  overall <- summary(fit, agg = 'att')$coeftable['ATT', ]
  list(
    fit = fit, dynamic = dynamic, beta_vec = beta, vcov_mat = covariance,
    num_pre = sum(pre), num_post = sum(!pre),
    pretrend_wald_stat = statistic, pretrend_df = sum(pre),
    pretrend_p = pchisq(statistic, sum(pre), lower.tail = FALSE),
    att = overall[[1]], att_se = overall[[2]],
    att_table = data.table::as.data.table(as.list(overall))
  )
}

run_callaway_santanna <- function(
    dt, y, t_var, id_var, g_var, xformla = ~1,
    control_group = c('nevertreated', 'notyettreated'), allow_unbalanced = TRUE) {
  data <- .ek_cohorts(dt, id_var, t_var, g_var)
  data[[id_var]] <- match(data[[id_var]], unique(data[[id_var]]))
  fit <- did::att_gt(
    yname = y, tname = t_var, idname = id_var, gname = g_var, xformla = xformla, data = data,
    control_group = match.arg(control_group), allow_unbalanced_panel = allow_unbalanced,
    bstrap = FALSE, cband = FALSE
  )
  dynamic <- did::aggte(fit, type = 'dynamic', na.rm = TRUE)
  overall <- did::aggte(fit, type = 'simple', na.rm = TRUE)
  tidy <- function(beta, se) {
    data.table::data.table(
      beta = beta, se = se, p_value = 2 * pnorm(-abs(beta / se)),
      ci95_lo = beta - qnorm(0.975) * se, ci95_hi = beta + qnorm(0.975) * se
    )
  }
  list(
    fit = fit,
    dynamic = cbind(data.table::data.table(rel_time = dynamic$egt), tidy(dynamic$att.egt, dynamic$se.egt)),
    group_time = cbind(data.table::data.table(cohort = fit$group, time = fit$t), tidy(fit$att, fit$se)),
    att = overall$overall.att, att_se = overall$overall.se,
    att_table = tidy(overall$overall.att, overall$overall.se),
    pretrend_wald_stat = as.numeric(fit$W),
    pretrend_df = sum(fit$group > fit$t & is.finite(fit$att)),
    pretrend_p = as.numeric(fit$Wpval)
  )
}

run_honest_did <- function(beta_vec, sigma_mat, num_pre, num_post, Mbar_vec = c(0, 0.5, 1, 1.5), l_vec = NULL, alpha = 0.05) {
  size <- length(beta_vec)
  if (is.null(l_vec)) l_vec <- c(1, rep(0, num_post - 1))
  stopifnot(
    num_pre > 0, num_post > 0, size == num_pre + num_post, is.matrix(sigma_mat),
    all(dim(sigma_mat) == size), isSymmetric(sigma_mat), all(is.finite(beta_vec)),
    length(l_vec) == num_post, any(l_vec != 0), all(is.finite(l_vec)),
    alpha > 0, alpha < 1, length(Mbar_vec) > 0, all(is.finite(Mbar_vec)), all(Mbar_vec >= 0)
  )
  if (!is.null(names(beta_vec)) && !is.null(colnames(sigma_mat))) {
    stopifnot(identical(names(beta_vec), colnames(sigma_mat)))
  }
  post <- num_pre + seq_len(num_post)
  estimate <- sum(l_vec * beta_vec[post])
  scale <- sqrt(drop(t(l_vec) %*% sigma_mat[post, post, drop = FALSE] %*% l_vec))
  stopifnot(scale > 0)
  evaluate <- function(grid, radius = 2 * abs(estimate) + 20 * scale, depth = 0L) {
    result <- HonestDiD::createSensitivityResults_relativeMagnitudes(
      betahat = unname(beta_vec), sigma = unname(sigma_mat),
      numPrePeriods = num_pre, numPostPeriods = num_post,
      Mbarvec = grid, l_vec = matrix(l_vec, ncol = 1), alpha = alpha,
      grid.lb = -radius, grid.ub = radius, gridPoints = 2001L
    )
    if (any(result$lb <= -radius | result$ub >= radius)) {
      if (depth >= 10L) stop('HonestDiD confidence set truncated at search limits')
      return(evaluate(grid, 2 * radius, depth + 1L))
    }
    stopifnot(all(is.finite(result$lb)), all(is.finite(result$ub)), all(result$lb <= result$ub))
    data.table::data.table(Mbar = result$Mbar, lb = result$lb, ub = result$ub, excludes_zero = result$lb > 0 | result$ub < 0)
  }
  initial <- evaluate(sort(unique(c(0, Mbar_vec))))
  table <- initial[match(Mbar_vec, initial$Mbar), ]
  if (!initial$excludes_zero[1]) return(list(table = table, breakdown = 0, bracket = c(0, 0)))
  lower <- max(initial$Mbar[initial$excludes_zero])
  if (all(initial$excludes_zero)) {
    upper <- max(1, 2 * lower)
    while (evaluate(upper)$excludes_zero) {
      lower <- upper
      upper <- 2 * upper
      if (upper > 1e6) stop('No finite breakdown bracket; check contrast')
    }
  } else {
    upper <- min(initial$Mbar[!initial$excludes_zero])
    if (upper < lower) stop('Nonmonotone sensitivity results')
  }
  while (upper - lower > 0.05) {
    midpoint <- (upper + lower) / 2
    if (evaluate(midpoint)$excludes_zero) lower <- midpoint else upper <- midpoint
  }
  list(table = table, breakdown = lower, bracket = c(lower, upper))
}
