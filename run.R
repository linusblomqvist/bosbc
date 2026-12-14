# Load shiny package
library(shiny)

# Run app
source("app.R")
shinyApp(ui, server)

# Publish app
library(rsconnect)
# Record the month and year of this deployment; the app shows it in the footer
# ("Last updated December 2026."). Run this line together with deployApp() below.
writeLines(format(Sys.Date(), "%B %Y"), "last_updated.txt")
# Upload only the files the app uses (not the source PDF, old data files, or scripts).
# If the app starts reading another file, add it here.
deployApp(appFiles = c(
  "app.R",
  "read_accounts_file.R",
  "google-analytics.Rhtml",
  "data/bosbc_accounts_2026.csv",
  "data/ebird_taxonomy_2026-12-08.csv",
  "last_updated.txt"
))
