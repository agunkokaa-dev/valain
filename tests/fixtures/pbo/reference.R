# Gives the reference values in tests/unit/test_pbo.py. pbo.R is the R package "pbo" 1.3.5 from CRAN
# (https://github.com/cran/pbo/blob/master/R/pbo.R), not part of this repo. Run in this folder:
#   docker run --rm -v "$PWD:/r" r-base:4.5.1 Rscript /r/reference.R
source("/r/pbo.R")
sharpe <- function(x) apply(x, 2, function(col) mean(col) / sd(col))
for (toy in c(1, 2, 4)) {
  m <- as.matrix(read.csv(sprintf("/r/toy%d.csv", toy), header = FALSE)) # a row per day, a column per trial
  cat(toy, dim(m), format(pbo(m, s = 8, f = sharpe)$phi, digits = 12), "\n")
}
