# Cross-check of Table 2 with the R survey package
# install.packages("survey")   # first time only
library(survey)
options(survey.lonely.psu = "certainty")   # same handling as the Python script
d <- read.csv("analysis_data.csv")
d$grade   <- factor(d$grade)
d$raceeth <- factor(d$raceeth)
d$strat_y <- paste(d$year, d$stratum)
d$psu_y   <- paste(d$year, d$stratum, d$psu)
des <- svydesign(ids = ~psu_y, strata = ~strat_y, weights = ~weight,
                 nest = TRUE, data = d)
for (o in c("sad", "consider_suic", "plan_suic", "attempt_suic")) {
  f  <- as.formula(paste(o, "~ sm_hourly * y2025 + female + grade + raceeth"))
  ok <- complete.cases(d[, c(o, "sm_hourly", "female", "grade", "raceeth")])
  m  <- svyglm(f, design = subset(des, ok), family = quasipoisson(link = "log"))
  pr23 <- svycontrast(m, c("sm_hourly" = 1))
  pr25 <- svycontrast(m, c("sm_hourly" = 1, "sm_hourly:y2025" = 1))
  int  <- svycontrast(m, c("sm_hourly:y2025" = 1))
  show <- function(x) sprintf("%.2f (%.2f-%.2f)", exp(coef(x)),
                              exp(coef(x) - 1.96 * SE(x)), exp(coef(x) + 1.96 * SE(x)))
  p <- 2 * pnorm(-abs(coef(int) / SE(int)))
  cat(sprintf("%-14s PR2023 %s | PR2025 %s | ratio %s | p=%.4f\n",
              o, show(pr23), show(pr25), show(int), p))
}
