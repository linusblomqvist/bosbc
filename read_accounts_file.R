library(tidyverse)
library(janitor)

# Generated from the PDF by extract_accounts.py
bosbc_accounts <- read_csv("data/bosbc_accounts_2026.csv", show_col_types = FALSE)

bosbc_accounts <- bosbc_accounts %>%
  mutate(species = gsub("’", "'", species))

# The book follows AOS names; eBird (and BirdView, which uses eBird names) differ for a few.
# Willet and Marsh Wren have been split by eBird but not by the book: link to eBird's combined
# (slash) taxon, and search BirdView by the pre-split name without " only", which matches
# both halves of the split plus the combined taxon.
ebird_name_overrides <- tribble(
  ~species,                 ~ebird_name,                  ~birdview_name,
  "Western Warbling-Vireo", "Western Warbling Vireo",     "Western Warbling Vireo only",
  "Painted Redstart",       "Painted Whitestart",         "Painted Whitestart only",
  "Willet",                 "Saltmarsh/Prairie Willet",   "Willet",
  "Marsh Wren",             "Western/Eastern Marsh Wren", "Marsh Wren"
)

bosbc_accounts <- bosbc_accounts %>%
  left_join(ebird_name_overrides, by = "species") %>%
  mutate(ebird_name = coalesce(ebird_name, species),
         # " only" forces an exact species match (otherwise e.g. "Glaucous Gull"
         # also matches Glaucous-winged Gull).
         birdview_name = coalesce(birdview_name, str_c(species, " only")))

bosbc_accounts <- bosbc_accounts %>%
  mutate(species_code = gsub(" ", "%20", species)) %>%
  # BirdView link. No lat/lon/zoom, so the map auto-zooms to the records.
  mutate(species_url = str_c("https://www.birdview.info/BirdView.html?v=5",
                             "&county=Santa%20Barbara%2C%20Central%20Coast%2C%20California%2C%20United%20States%20(US)%2C%20North%20America",
                             "&source=eBird%20checklists",
                             "&species=", gsub(" ", "%20", birdview_name),
                             "&photosOnly=0&otherTaxa=0&latin=0&loc=&hotspotsOnly=0&nearby=0&date=&birder=&groupMode=checklists"))

# eBird taxonomy, downloaded from https://api.ebird.org/v2/ref/taxonomy/ebird?fmt=csv
sp_codes <- read_csv("data/ebird_taxonomy_2026-12-08.csv", show_col_types = FALSE) %>%
  clean_names() %>%
  select(ebird_sp_code = species_code, ebird_name = common_name)

bosbc_accounts <- bosbc_accounts %>%
  left_join(sp_codes, by = "ebird_name")

bosbc_accounts <- bosbc_accounts %>%
  mutate(ebird_url = str_c("https://ebird.org/species/",
                           ebird_sp_code,
                           "/US-CA-083"))

bosbc_accounts <- bosbc_accounts %>%
  mutate(cbc_url = str_c("https://linusblomqvist.shinyapps.io/cbc_shiny/?species=",
                         species_code))

bosbc_accounts <- bosbc_accounts %>%
  mutate(bbs_url = str_c("https://linusblomqvist.shinyapps.io/sb_bbs/?species=",
                         species_code))
