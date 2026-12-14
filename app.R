library(shiny)
source("read_accounts_file.R")

app_title <- "Birds of Santa Barbara County"

# Month and year of the last deployment, e.g. "December 2026" (written by run.R)
last_updated <- if (file.exists("last_updated.txt")) readLines("last_updated.txt", n = 1)

# The species named in a URL query string like "?species=California%20Quail" ("" if none)
species_from_query <- function(query_string) {
  species <- parseQueryString(query_string)$species
  if (is.null(species)) "" else species
}

# Browser tab title: the species name, if one is selected, followed by the app title
page_title <- function(species) {
  if (species %in% bosbc_accounts$species) paste(species, "–", app_title) else app_title
}

# Define UI (a function so the page can open with the species in the URL already selected)
ui <- function(request) {
  species <- species_from_query(request$QUERY_STRING)

  fluidPage(
    tags$head(
      includeHTML("google-analytics.Rhtml"),
      # Lets the server change the browser tab title when another species is selected
      tags$script(HTML(
        "Shiny.addCustomMessageHandler('page_title', function(title) { document.title = title; });"
      ))
    ),
    titlePanel(app_title, windowTitle = page_title(species)),

    sidebarLayout(
      sidebarPanel(
        h4("Select a species:"),
        selectizeInput(
          "species",
          label = NULL,
          choices = c("", bosbc_accounts$species),  # Add an empty value for the placeholder
          selected = species,
          options = list(placeholder = "Start typing a species name...")
        ),
        hr(),  # Add a horizontal divider

        uiOutput("resources")  # Links to other sites for the selected species
      ),

      mainPanel(
        uiOutput("account")  # Species name, scientific name and account
      )
    ),

    # Footer Section
    tags$footer(
      style = "position: relative; margin-top: 20px; width: 100%; background-color: #f8f9fa; padding: 10px; text-align: center; font-size: 12px; color: #6c757d;",
      "Birds of Santa Barbara County is written by Paul Lehman. For more information, click ",
      tags$a(
        href = "http://sbcobirding.com/lehmanbosbc.html",
        target = "_blank",
        "here."
      ),
      if (!is.null(last_updated)) paste0(" Last updated ", last_updated, ".")
    )
  )
}

server <- function(input, output, session) {
  # The species currently in the address bar, e.g. "?species=California%20Quail".
  # Kept in sync with the dropdown by the two observers below.
  url_species <- reactiveVal("")

  # Address bar -> dropdown: on page load and on the browser's back/forward buttons
  observeEvent(session$clientData$url_search, {
    species <- species_from_query(session$clientData$url_search)
    url_species(species)
    updateSelectizeInput(session, "species", selected = species)
  })

  # Dropdown -> address bar: each species selected gets its own URL and history entry.
  # Nothing happens while the box is empty, so clearing it to type a new name
  # doesn't add a blank page to the browser history.
  observeEvent(input$species, {
    if (input$species == "" || input$species == url_species()) return()
    url_species(input$species)
    updateQueryString(
      paste0("?species=", URLencode(input$species, reserved = TRUE)),
      mode = "push"
    )
  }, ignoreInit = TRUE)

  # Browser tab title follows the selected species
  observe({
    session$sendCustomMessage("page_title", page_title(input$species))
  })

  # The selected species' row of bosbc_accounts, or NULL if no species is selected
  species_row <- reactive({
    row <- bosbc_accounts[bosbc_accounts$species == input$species, ]
    if (nrow(row) == 1) row else NULL
  })

  # Species name, scientific name and account
  output$account <- renderUI({
    row <- req(species_row())
    tagList(
      h2(row$species),
      h4(tags$em(row$scientific_name), style = "color: #6c757d;"),
      HTML(row$account)
    )
  })

  # Links to other sites for the selected species
  output$resources <- renderUI({
    row <- req(species_row())
    links <- c(
      "BirdView" = row$species_url,
      "eBird" = row$ebird_url,
      "Santa Barbara CBC" = row$cbc_url,
      "Santa Barbara Breeding Bird Study" = row$bbs_url
    )
    links <- links[!is.na(links)]

    tagList(
      tags$h4(paste("Additional resources for", row$species)),
      lapply(names(links), function(name) {
        tags$p(
          tags$a(
            href = links[[name]],
            target = "_blank",
            rel = "noopener noreferrer",
            name
          )
        )
      })
    )
  })
}

# Run the app
shinyApp(ui, server)
