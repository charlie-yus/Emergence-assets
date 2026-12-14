# Calendar-year lag join, fixest OLS/PPML panel runner, Wald contrast, and multi-factor event study.
# Includes Kolari-Pynnonen (2010) cross-sectional correlation adjustment and Corrado rank test.
# Requires: data.table, fixest (for panel functions); base stats only for event_study().

.ek_panel <- function(dt, id, time) {
  years <- dt[[time]]
  stopifnot(
    nrow(dt) > 0, id %in% names(dt), !anyNA(dt[[id]]),
    is.numeric(years), all(is.finite(years)), all(years == floor(years))
  )
  if (anyDuplicated(data.frame(id = dt[[id]], time = years))) stop('Duplicate panel key')
}

# Exact calendar-year lag join (prevents unbalanced-panel row-shift bugs)
strict_lag_join <- function(dt, id_col, time_col, lag_cols, k = 1L, suffix = NULL) {
  .ek_panel(dt, id_col, time_col)
  if (is.null(suffix)) suffix <- paste0('_lag', k)
  targets <- paste0(lag_cols, suffix)
  stopifnot(
    length(k) == 1, is.finite(k), k > 0, k == floor(k), length(lag_cols) > 0,
    all(lag_cols %in% names(dt)), !anyDuplicated(targets), !any(targets %in% names(dt))
  )
  result <- data.table::copy(data.table::as.data.table(dt))
  keys <- data.table::data.table(unit = dt[[id_col]], year = as.double(dt[[time_col]]))
  index <- keys[data.table::data.table(unit = keys$unit, year = keys$year - k), on = c('unit', 'year'), which = TRUE]
  for (pos in seq_along(targets)) data.table::set(result, j = targets[pos], value = dt[[lag_cols[pos]]][index])
  first <- ave(keys$year, keys$unit, FUN = min)
  list(
    data = result,
    diagnostics = list(
      n_input = nrow(dt),
      n_matched = sum(!is.na(index)),
      n_missing_lag = sum(is.na(index)),
      gap_warnings = sum(is.na(index) & keys$year - k >= first)
    )
  )
}

run_fe_panel <- function(dt, fml, cluster_var, family = c('ols', 'ppml'), term = NULL, label = '') {
  family <- match.arg(family)
  fml <- as.formula(fml)
  vars <- unique(c(all.vars(fml), cluster_var))
  data <- as.data.frame(dt)
  good <- complete.cases(data[vars])
  data <- data[good, , drop = FALSE]
  estimator <- if (family == 'ols') fixest::feols else fixest::fepois
  fit <- estimator(fml, data = data, vcov = reformulate(cluster_var), data.save = TRUE, notes = FALSE)
  if (isFALSE(fit$convStatus)) stop('Estimation did not converge')
  table <- fit$coeftable
  if (is.null(term)) term <- rownames(table)
  if (!all(term %in% rownames(table))) stop('Unknown or absorbed term')
  ci <- confint(fit)[term, , drop = FALSE]
  table <- table[term, , drop = FALSE]
  metric <- function(type) unname(fixest::r2(fit, type))
  count <- nobs(fit)
  single_count <- count
  if (family == 'ppml' && count < nrow(data)) {
    check <- fixest::feols(fml, data = data, fixef.rm = 'singleton', notes = FALSE)
    single_count <- nobs(check)
  }
  summary_dt <- data.table::data.table(
    label = label, family = family, term = term,
    N_input = nrow(dt), N_complete_case = nrow(data),
    N_after_singleton = single_count, n_singletons_dropped = nrow(data) - single_count,
    N_estimated = count,
    r2 = if (family == 'ols') metric('r2') else NA_real_,
    wr2 = if (family == 'ols') metric('wr2') else NA_real_,
    pr2 = if (family == 'ppml') metric('pr2') else NA_real_,
    beta = table[, 1], se = table[, 2], stat = table[, 3], p_value = table[, 4],
    ci95_lo = ci[, 1], ci95_hi = ci[, 2]
  )
  list(fit = fit, summary = summary_dt)
}

wald_diff <- function(beta1, se1, beta2, se2, cov12 = 0) {
  variance <- se1^2 + se2^2 - 2 * cov12
  stopifnot(all(is.finite(c(beta1, se1, beta2, se2, cov12))), se1 >= 0, se2 >= 0, abs(cov12) <= se1 * se2, variance > 0)
  difference <- beta1 - beta2
  z <- difference / sqrt(variance)
  list(diff = difference, se = sqrt(variance), z = z, p_value = 2 * pnorm(-abs(z)))
}

# Multi-factor event study engine (user supplies factors data.frame with date + factor columns + RF)
event_study <- function(
    returns, events, factors, model = 'FF3',
    estimation = c(-200, -21),
    windows = list(c(-1, 1), c(-2, 2), c(0, 3), c(0, 5), c(-5, -2))) {
  stopifnot(!is.null(factors))
  factors <- as.data.frame(factors)
  returns <- as.data.frame(returns)
  events <- as.data.frame(events)
  aliases <- c(Trddt = 'date', rf_dly = 'RF', mktrf = 'MKT_RF')
  for (col in intersect(names(aliases), names(factors))) names(factors)[names(factors) == col] <- aliases[[col]]
  factors <- factors[order(as.character(factors$date)), ]

  columns <- switch(
    toupper(model),
    MARKET = 'MKT',
    FF3 = c('MKT_RF', 'SMB', 'HML'),
    FF4 = c('MKT_RF', 'SMB', 'HML', 'UMD'),
    FF5 = c('MKT_RF', 'SMB', 'HML', 'RMW', 'CMA'),
    CH3 = c('MKT_RF', 'SMB', 'VMG'),
    CH4 = c('MKT_RF', 'SMB', 'VMG', 'PMO'),
    stop('Unknown model; choose MARKET, FF3, FF4, FF5, CH3, or CH4')
  )
  columns_needed <- if (toupper(model) != 'MARKET') c(columns, 'RF') else columns
  missing <- setdiff(columns_needed, names(factors))
  if (length(missing)) stop('Missing factor columns: ', paste(missing, collapse = ', '))

  calendar <- as.character(factors$date)
  days <- match(as.character(events$date), calendar)
  count <- length(days)
  history <- seq.int(estimation[1], estimation[2])
  span <- range(unlist(windows))
  offsets <- seq.int(span[1], span[2])
  degrees <- length(history) - length(columns) - 1
  stopifnot(
    count >= 2, !anyNA(days), !anyDuplicated(calendar), !is.unsorted(calendar),
    !anyDuplicated(returns[c('id', 'date')]), !anyDuplicated(events[c('id', 'date')]),
    degrees > 2, estimation[2] < span[1], min(days) + min(history) > 0, max(days) + max(offsets) <= length(calendar),
    all(vapply(windows, function(pair) length(pair) == 2 && pair[1] <= pair[2], logical(1)))
  )

  design <- cbind(1, as.matrix(factors[unname(columns)]))
  rf <- if (toupper(model) == 'MARKET') numeric(length(calendar)) else factors$RF
  by_id <- split(seq_len(nrow(returns)), as.character(returns$id))
  errors <- matrix(NA_real_, length(calendar), count)
  residuals <- matrix(0, length(history), count)
  abnormal <- expected <- actual <- matrix(0, length(offsets), count)
  sigma <- numeric(count)
  inverse <- vector('list', count)

  for (index in seq_len(count)) {
    rows <- by_id[[as.character(events$id[index])]]
    train <- days[index] + history
    test <- days[index] + offsets
    selected <- c(train, test)
    observed <- returns$ret[rows[match(calendar[selected], as.character(returns$date[rows]))]]
    if (length(observed) != length(selected) || any(!is.finite(c(observed, design[selected, ], rf[selected])))) {
      stop('Incomplete trading dates or factors for event ', index)
    }
    predictors <- design[train, , drop = FALSE]
    fit <- lm.fit(predictors, head(observed, length(train)) - rf[train])
    if (fit$rank < ncol(design)) stop('Singular estimation window')
    inverse[[index]] <- chol2inv(chol(crossprod(predictors)))
    errors[train, index] <- residuals[, index] <- fit$residuals
    sigma[index] <- sqrt(sum(fit$residuals^2) / degrees)
    if (sigma[index] <= .Machine$double.eps) stop('Degenerate residuals')
    expected[, index] <- rf[test] + design[test, , drop = FALSE] %*% fit$coefficients
    actual[, index] <- tail(observed, length(test))
    abnormal[, index] <- actual[, index] - expected[, index]
  }

  correlation <- cor(errors, use = 'pairwise.complete.obs')
  overlap <- crossprod(!is.na(errors))
  daily <- data.frame(
    event = rep(seq_len(count), each = length(offsets)),
    offset = offsets,
    date = calendar[as.vector(outer(offsets, days, '+'))],
    AR = as.vector(abnormal),
    expected = as.vector(expected),
    actual = as.vector(actual)
  )
  daily$id <- events$id[daily$event]

  evaluate <- function(pair) {
    relative <- seq.int(pair[1], pair[2])
    selected <- match(relative, offsets)
    width <- length(relative)
    car <- colSums(abnormal[selected, , drop = FALSE])
    compound <- function(values) apply(1 + values[selected, , drop = FALSE], 2, prod)
    bhar <- compound(actual) - compound(expected)
    forecast <- vapply(seq_len(count), function(index) {
      sums <- colSums(design[days[index] + relative, , drop = FALSE])
      width + drop(crossprod(sums, inverse[[index]] %*% sums))
    }, numeric(1))
    scar <- car / (sigma * sqrt(forecast))
    bmp <- sqrt(count) * mean(scar) / sd(scar)
    fraction <- pmax(1 - abs(outer(days, days, '-')) / width, 0)
    pairs <- upper.tri(correlation) & fraction > 0
    rho <- if (any(overlap[pairs] < 3)) NA_real_ else sum(correlation[pairs] * fraction[pairs]) / choose(count, 2)
    kp <- if (is.finite(rho) && 1 + (count - 1) * rho > 0) bmp * sqrt((1 - rho) / (1 + (count - 1) * rho)) else NA_real_
    ranks <- apply(rbind(residuals, abnormal[selected, , drop = FALSE]), 2, rank)
    series <- rowMeans(ranks) - (nrow(ranks) + 1) / 2
    corrado <- sum(tail(series, width)) / sqrt(width * mean(series^2))
    nonzero <- sum(car != 0)
    positive <- sum(car > 0)
    label <- sprintf('[%d,%d]', pair[1], pair[2])
    tests <- data.frame(
      window = label, N = count, CAR = mean(car), BHAR = mean(bhar), rho = rho,
      CS_t = sqrt(count) * mean(car) / sd(car),
      Patell_Z = sum(scar) / sqrt(count * degrees / (degrees - 2)),
      BMP_t = bmp, KP_t = kp, Corrado_Z = corrado,
      Sign_Z = (2 * positive - nonzero) / sqrt(nonzero),
      Sign_p = if (nonzero) binom.test(positive, nonzero)$p.value else NA_real_
    )
    for (stat in c('CS_t', 'BMP_t', 'KP_t')) tests[[paste0(stat, '_p')]] <- 2 * pt(-abs(tests[[stat]]), count - 1)
    for (stat in c('Patell_Z', 'Corrado_Z')) tests[[paste0(stat, '_p')]] <- 2 * pnorm(-abs(tests[[stat]]))
    list(
      tests = tests,
      windows = data.frame(event = seq_len(count), id = events$id, date = events$date, window = label, CAR = car, BHAR = bhar, SCAR = scar)
    )
  }

  results <- lapply(windows, evaluate)
  bind <- function(name) do.call(rbind, lapply(results, '[[', name))
  list(daily = daily, windows = bind('windows'), tests = bind('tests'))
}
