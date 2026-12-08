# Load shiny package
library(shiny)

# Run app
source("app.R")
shinyApp(ui, server)

# Publish app
library(rsconnect)
# Upload only the files the app uses (not the source PDF, old data files, or scripts).
# If the app starts reading another file, add it here.
deployApp(appFiles = c(
  "app.R",
  "read_accounts_file.R",
  "google-analytics.Rhtml",
  "data/bosbc_accounts_2026.csv",
  "data/ebird_taxonomy_2026-12-08.csv"
))
