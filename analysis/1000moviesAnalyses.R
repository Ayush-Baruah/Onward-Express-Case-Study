library(tidyverse)
library(openintro)



file = "/data/input/imdb_movies_1920_2026.csv"


movies = read_csv(file)

# Inspect dataset structure
glimpse(movies)

# Check dataset dimensions
dim(movies)

# Inspect column names
names(movies)

# Examine release years
summary(movies$release_year)

# Isolating Movies from chosen timeframe — 1980-2020
movies_1980_2020 <- movies %>%
  filter(between(release_year, 1980, 2020))

# Check how many movies remain
dim(movies_1980_2020)


############################################


# Examining missing data
missing_audit <- movies_1980_2020 %>%
  summarise(
    across(
      everything(),
      ~ round(mean(is.na(.)) * 100, 2)
    )
  ) %>%
  pivot_longer(
    cols = everything(),
    names_to = "column",
    values_to = "missing_percentage"
  ) %>%
  arrange(desc(missing_percentage))

missing_audit


############################################


financial_audit <- movies_1980_2020 %>%
  summarise(
    total_movies = n(),
    
    budget_available = sum(!is.na(budget_amount)),
    domestic_gross_available = sum(!is.na(gross_us_canada_amount)),
    worldwide_gross_available = sum(!is.na(gross_worldwide_amount)),
    opening_weekend_available = sum(!is.na(opening_weekend_us_canada_amount))
  )

financial_audit


############################################


movies_1980_2020 %>%
  count(budget_currency, sort = TRUE)

movies_1980_2020 %>%
  count(gross_worldwide_currency, sort = TRUE)


############################################


financial_pairs <- movies_1980_2020 %>%
  summarise(
    both_available = sum(
      !is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    
    both_usd = sum(
      !is.na(budget_amount) &
        !is.na(gross_worldwide_amount) &
        budget_currency == "USD" &
        gross_worldwide_currency == "USD"
    )
  )

financial_pairs


############################################


movies_1980_2020 %>%
  group_by(release_decade) %>%
  summarise(
    total_movies = n(),
    
    budget_coverage =
      round(mean(!is.na(budget_amount)) * 100, 1),
    
    worldwide_gross_coverage =
      round(mean(!is.na(gross_worldwide_amount)) * 100, 1),
    
    both_usd = sum(
      !is.na(budget_amount) &
        !is.na(gross_worldwide_amount) &
        budget_currency == "USD" &
        gross_worldwide_currency == "USD"
    ),
    
    .groups = "drop"
  )


############################################


movies_1980_2020 %>%
  count(title_type, sort = TRUE)

movies_1980_2020 %>%
  count(production_status, sort = TRUE)


############################################


movies_analysis <- movies_1980_2020 %>%
  filter(production_status == "released")

movies_analysis


############################################


movies_analysis %>%
  summarise(
    total = n(),
    
    budget_missing = sum(is.na(budget_amount)),
    
    worldwide_gross_missing =
      sum(is.na(gross_worldwide_amount)),
    
    both_missing =
      sum(
        is.na(budget_amount) &
          is.na(gross_worldwide_amount)
      ),
    
    budget_missing_gross_available =
      sum(
        is.na(budget_amount) &
          !is.na(gross_worldwide_amount)
      ),
    
    budget_available_gross_missing =
      sum(
        !is.na(budget_amount) &
          is.na(gross_worldwide_amount)
      )
  )


############################################


movies_analysis %>%
  group_by(release_decade) %>%
  summarise(
    total = n(),
    
    both_available = sum(
      !is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    
    budget_missing_gross_available = sum(
      is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    
    budget_available_gross_missing = sum(
      !is.na(budget_amount) &
        is.na(gross_worldwide_amount)
    ),
    
    both_missing = sum(
      is.na(budget_amount) &
        is.na(gross_worldwide_amount)
    ),
    
    .groups = "drop"
  )


############################################


movies_analysis %>%
  count(genres, sort = TRUE) %>%
  print(n = 20)


############################################


library(jsonlite)


movies_genres <- movies_analysis %>%
  mutate(
    genres = map(
      genres,
      function(x) {
        if (is.na(x)) {
          character(0)
        } else {
          fromJSON(x)
        }
      }
    )
  ) %>%
  unnest_longer(genres, values_to = "genre")

movies_genres

movies_genres %>%
  count(genre, sort = TRUE)


############################################


movies_genres %>%
  summarise(
    total_rows = n(),
    unique_movies = n_distinct(imdb_id),
    unique_genres = n_distinct(genre)
  )


############################################


movies_analysis %>%
  summarise(
    total_movies = n(),
    missing_genres = sum(is.na(genres)),
    empty_genres = sum(is.null(genres), na.rm = TRUE),
    unique_movies = n_distinct(imdb_id)
  )


############################################


movies_analysis %>%
  summarise(
    genre_coverage = round(
      mean(!is.na(genres)) * 100, 3
    )
  )


############################################


genre_financial_coverage <- movies_genres %>%
  distinct(imdb_id, genre, .keep_all = TRUE) %>%
  group_by(genre) %>%
  summarise(
    total_movies = n(),
    budget_available = sum(!is.na(budget_amount)),
    gross_available = sum(!is.na(gross_worldwide_amount)),
    both_available = sum(
      !is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    budget_coverage = round(
      mean(!is.na(budget_amount)) * 100, 2
    ),
    gross_coverage = round(
      mean(!is.na(gross_worldwide_amount)) * 100, 2
    ),
    .groups = "drop"
  ) %>%
  arrange(desc(total_movies))

genre_financial_coverage %>%
  print(n = 25)


############################################


genre_financial_coverage %>%
  select(
    genre,
    total_movies,
    both_available
  ) %>%
  arrange(desc(both_available))

print(genre_financial_coverage, n=25)


############################################


genre_decade_coverage <- movies_genres %>%
  group_by(release_decade, genre) %>%
  summarise(
    total_movies = n_distinct(imdb_id),
    budget_available = sum(!is.na(budget_amount)),
    gross_available = sum(!is.na(gross_worldwide_amount)),
    both_available = sum(
      !is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    both_coverage = round(
      mean(
        !is.na(budget_amount) &
          !is.na(gross_worldwide_amount)
      ) * 100, 2
    ),
    .groups = "drop"
  ) %>%
  arrange(release_decade, desc(total_movies))

print(genre_decade_coverage, n = 30)

decade_financial_coverage <- movies_analysis %>%
  group_by(release_decade) %>%
  summarise(
    total_movies = n(),
    both_available = sum(
      !is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    both_coverage = round(
      both_available / total_movies * 100, 2
    ),
    .groups = "drop"
  )

decade_financial_coverage


############################################


enrichment_opportunity <- movies_analysis %>%
  group_by(release_decade) %>%
  summarise(
    total_movies = n(),
    
    budget_missing_gross_available = sum(
      is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    
    gross_missing_budget_available = sum(
      !is.na(budget_amount) &
        is.na(gross_worldwide_amount)
    ),
    
    both_missing = sum(
      is.na(budget_amount) &
        is.na(gross_worldwide_amount)
    ),
    
    .groups = "drop"
  )

enrichment_opportunity


############################################


budget_enrichment_targets <- movies_genres %>%
  filter(
    !is.na(gross_worldwide_amount),
    is.na(budget_amount)
  ) %>%
  group_by(release_decade, genre) %>%
  summarise(
    movies_to_enrich = n_distinct(imdb_id),
    .groups = "drop"
  ) %>%
  arrange(
    desc(release_decade),
    desc(movies_to_enrich)
  )

budget_enrichment_targets %>%
  filter(release_decade == 2010) %>%
  print(n = 25)

budget_missing_votes <- movies_analysis %>%
  filter(
    release_decade == 2010,
    !is.na(gross_worldwide_amount),
    is.na(budget_amount)
  ) %>%
  summarise(
    total_movies = n(),
    median_votes = median(imdb_votes, na.rm = TRUE),
    mean_votes = mean(imdb_votes, na.rm = TRUE),
    movies_over_1000_votes = sum(imdb_votes >= 1000, na.rm = TRUE),
    percentage_over_1000_votes = round(
      mean(imdb_votes >= 1000, na.rm = TRUE) * 100, 2
    )
  )

budget_missing_votes


############################################


budget_enrichment_sample <- movies_genres %>%
  filter(
    release_decade == 2010,
    !is.na(gross_worldwide_amount),
    is.na(budget_amount),
    imdb_votes >= 1000
  )

budget_enrichment_sample %>%
  count(genre, sort = TRUE) %>%
  print(n = 25)


budget_enrichment_sample %>%
  select(
    imdb_id,
    title,
    release_year,
    genre,
    imdb_votes,
    budget_amount,
    budget_currency,
    gross_worldwide_amount,
    gross_worldwide_currency
  ) %>%
  arrange(desc(imdb_votes)) %>%
  print(n = 15)


############################################


budget_enrichment_review <- budget_enrichment_sample %>%
  distinct(imdb_id) %>%
  inner_join(movies_analysis, by = "imdb_id") %>%
  select(
    imdb_id,
    title,
    release_year,
    genres,
    imdb_votes,
    gross_worldwide_amount,
    gross_worldwide_currency
  ) %>%
  arrange(desc(imdb_votes))

budget_enrichment_review %>%
  print(n = 15)


##########################################


budget_enrichment_sample %>%
  distinct(imdb_id) %>%
  anti_join(movies_analysis, by = "imdb_id")

budget_enrichment_sample



tibble(
  candidate_unique_ids = budget_enrichment_sample %>%
    summarise(n = n_distinct(imdb_id)) %>%
    pull(n),
  
  analysis_unique_ids = movies_analysis %>%
    summarise(n = n_distinct(imdb_id)) %>%
    pull(n),
  
  review_unique_ids = budget_enrichment_review %>%
    summarise(n = n_distinct(imdb_id)) %>%
    pull(n),
  
  review_rows = nrow(budget_enrichment_review)
)


##########################################


budget_enrichment_pilot <- tibble(
  imdb_id = c(
    "tt8228288",
    "tt2316411",
    "tt2338151",
    "tt5715874",
    "tt1465522"
  ),
  title = c(
    "The Platform",
    "Enemy",
    "PK",
    "The Killing of a Sacred Deer",
    "Tucker and Dale vs Evil"
  ),
  
  budget_amount = c(
    1100000,
    NA_real_,
    850000000,
    NA_real_,
    5000000
  ),
  
  budget_currency = c(
    "EUR",
    NA_character_,
    "INR",
    NA_character_,
    "USD"
  ),
  
  budget_source = c(
    "Marche du Film / Latido Films",
    "Looper - official budget unclear",
    "NDTV Profit / trade reporting",
    "WhatCulture - no official figure disclosed",
    "Dread Central"
  ),
  
  verification_status = c(
    "industry_reported",
    "unverified",
    "trade_reported",
    "unverified",
    "secondary_reported"
  )
)


budget_enrichment_pilot <- budget_enrichment_pilot %>%
  mutate(
    source_url = c(
      "https://www.marchedufilm.com/wp-content/uploads/2026/04/mdf26_cannes_remakes_catalog.pdf",
      "https://www.looper.com/645984/denis-villeneuves-biggest-box-office-movies-to-date/",
      "https://www.ndtvprofit.com/business/pk-garners-3-times-its-investment-report-720336-10663067",
      "https://whatculture.com/film/ranking-november-2017-39-s-movies-from-worst-to-best?page=16",
      "https://www.dreadcentral.com/news/345896/this-day-in-horror-history-tucker-dale-vs-evil-opened-in-2005/"
    )
  )

budget_enrichment_pilot


##########################################


library(dplyr)

vote_threshold_analysis <- movies_analysis %>%
  filter(
    release_year >= 1980,
    release_year < 2020
  ) %>%
  mutate(
    vote_group = case_when(
      is.na(imdb_votes) ~ "Votes missing",
      imdb_votes < 1000 ~ "Below 1,000",
      imdb_votes >= 1000 ~ "1,000 or more"
    )
  ) %>%
  group_by(release_decade, vote_group) %>%
  summarise(
    total_movies = n(),
    
    budget_missing = sum(is.na(budget_amount)),
    gross_missing = sum(is.na(gross_worldwide_amount)),
    
    both_missing = sum(
      is.na(budget_amount) &
        is.na(gross_worldwide_amount)
    ),
    
    budget_coverage = round(
      mean(!is.na(budget_amount)) * 100, 2
    ),
    
    gross_coverage = round(
      mean(!is.na(gross_worldwide_amount)) * 100, 2
    ),
    
    both_coverage = round(
      mean(
        !is.na(budget_amount) &
          !is.na(gross_worldwide_amount)
      ) * 100, 2
    ),
    
    .groups = "drop"
  ) %>%
  arrange(release_decade, vote_group)

print(vote_threshold_analysis, n = Inf)


##########################################


candidate_vote_analysis <- movies_analysis %>%
  filter(
    release_year >= 1980,
    release_year < 2020
  ) %>%
  mutate(
    vote_group = case_when(
      is.na(imdb_votes) ~ "Votes missing",
      imdb_votes < 1000 ~ "Below 1,000",
      imdb_votes >= 1000 ~ "1,000 or more"
    ),
    enrichment_target = case_when(
      is.na(budget_amount) &
        !is.na(gross_worldwide_amount) ~ "Budget missing",
      
      !is.na(budget_amount) &
        is.na(gross_worldwide_amount) ~ "Gross missing",
      
      is.na(budget_amount) &
        is.na(gross_worldwide_amount) ~ "Both missing",
      
      TRUE ~ "Neither missing"
    )
  ) %>%
  filter(enrichment_target != "Neither missing") %>%
  count(release_decade, enrichment_target, vote_group) %>%
  arrange(release_decade, enrichment_target, vote_group)

print(candidate_vote_analysis, n = Inf)


########################################## Hi there


library(dplyr)
library(ggplot2)

candidate_genre_distribution <- movies_genres %>%
  filter(
    release_year >= 1980,
    release_year < 2020,
    is.na(budget_amount) |
      is.na(gross_worldwide_amount)
  ) %>%
  distinct(imdb_id, release_decade, genre) %>%
  count(release_decade, genre, name = "candidate_movies") %>%
  group_by(release_decade) %>%
  mutate(
    decade_total = sum(candidate_movies),
    genre_percentage = round(
      candidate_movies / decade_total * 100, 2
    )
  ) %>%
  ungroup() %>%
  arrange(release_decade, desc(candidate_movies))

# Display the complete table
print(candidate_genre_distribution, n = Inf)

# Visualize candidate distribution by genre and decade
ggplot(
  candidate_genre_distribution,
  aes(
    x = reorder(genre, candidate_movies),
    y = candidate_movies,
    fill = factor(release_decade)
  )
) +
  geom_col(position = "dodge") +
  coord_flip() +
  facet_wrap(~ release_decade, scales = "free_y") +
  labs(
    title = "Movie Enrichment Candidates by Genre and Decade",
    subtitle = "Movies missing production budget, worldwide gross, or both",
    x = "Genre",
    y = "Number of Candidate Movies",
    fill = "Release Decade"
  ) +
  theme_minimal() +
  theme(
    legend.position = "none",
    plot.title = element_text(face = "bold"),
    strip.text = element_text(face = "bold")
  )


##########################################
  

candidate_genre_coverage <- movies_analysis %>%
  filter(
    release_year >= 1980,
    release_year < 2020,
    is.na(budget_amount) |
      is.na(gross_worldwide_amount)
  ) %>%
  summarise(
    total_candidates = n_distinct(imdb_id),
    
    missing_genres = sum(
      is.na(genres) | genres == "[]",
      na.rm = TRUE
    ),
    
    available_genres = total_candidates - missing_genres,
    
    missing_genre_percentage = round(
      missing_genres / total_candidates * 100,
      2
    )
  )

print(candidate_genre_coverage)

movies_analysis %>%
  filter(
    release_year >= 1980,
    release_year < 2020,
    is.na(budget_amount) |
      is.na(gross_worldwide_amount)
  ) %>%
  summarise(
    missing_or_empty = sum(
      is.na(genres) |
        genres == "[]" |
        trimws(genres) == "",
      na.rm = TRUE
    )
  )


##########################################


genre_validation_movies <- c(
  "Jaws",
  "Alien",
  "The Godfather",
  "Pulp Fiction",
  "Titanic",
  "The Matrix",
  "Inception",
  "Jurassic Park",
  "Raiders of the Lost Ark",
  "Terminator 2: Judgment Day",
  "Get Out",
  "The Silence of the Lambs",
  "Forrest Gump",
  "Goodfellas",
  "Toy Story",
  "Finding Nemo",
  "La La Land",
  "Ghostbusters",
  "Pirates of the Caribbean: The Curse of the Black Pearl",
  "The Dark Knight"
)

genre_validation <- movies_analysis %>%
  filter(title %in% genre_validation_movies) %>%
  select(imdb_id, title, release_year, genres) %>%
  arrange(title)

print(genre_validation, n = 30)


##########################################


library(dplyr)
library(tidyr)
library(purrr)
library(jsonlite)

# Convert IMDb's JSON-formatted genre strings into individual labels
genre_inventory <- movies_analysis %>%
  select(imdb_id, genres) %>%
  mutate(
    genre_list = map(genres, function(x) {
      if (is.na(x) || trimws(x) == "" || trimws(x) == "[]") {
        return(character(0))
      }
      
      tryCatch(
        fromJSON(x),
        error = function(e) character(0)
      )
    })
  ) %>%
  unnest_longer(genre_list, values_to = "genre") %>%
  mutate(genre = trimws(genre)) %>%
  filter(!is.na(genre), genre != "") %>%
  count(genre, name = "movie_count", sort = TRUE)

print(genre_inventory, n = Inf)


genre_audit <- movies_analysis %>%
  summarise(
    total_movies = n(),
    missing_genres = sum(is.na(genres)),
    empty_genres = sum(
      trimws(coalesce(genres, "")) %in% c("", "[]")
    ),
    movies_with_genres = sum(
      !is.na(genres) &
        !trimws(genres) %in% c("", "[]")
    ),
    unique_imdb_ids = n_distinct(imdb_id)
  )

print(genre_audit)


##########################################


genre_inventory %>%
  arrange(desc(movie_count)) %>%
  print(n = Inf)


##########################################


genre_interest_check <- movies %>%
  filter(
    (title == "The Lion King" & release_year == 1994) |
      (title == "The Matrix" & release_year == 1999)
  ) %>%
  select(title, release_year, genres, interests) %>%
  mutate(
    genres = map(genres, ~ fromJSON(.x)),
    interests = map(interests, ~ fromJSON(.x))
  )


print(genre_interest_check, n = Inf, width = Inf)

genre_interest_check %>%
  pwalk(function(title, release_year, genres, interests) {
    cat("\n================================\n")
    cat(title, "(", release_year, ")\n")
    
    cat("\nGenres:\n")
    print(genres)
    
    cat("\nInterests (in IMDb order):\n")
    print(interests)
  })


##########################################


library(tidyverse)
library(jsonlite)

# --------------------------------------------------
# 1. Helper: parse IMDb JSON arrays
# --------------------------------------------------

parse_imdb_list <- function(x) {
  
  if (is.na(x) || trimws(x) == "" || trimws(x) == "[]") {
    return(character(0))
  }
  
  tryCatch(
    as.character(fromJSON(x)),
    error = function(e) character(0)
  )
}


# --------------------------------------------------
# 2. Establish conventional genre vocabulary
# --------------------------------------------------

conventional_genres <- movies_analysis %>%
  pull(genres) %>%
  map(parse_imdb_list) %>%
  unlist(use.names = FALSE) %>%
  unique() %>%
  sort()

print(conventional_genres)


# --------------------------------------------------
# 3. Primary genre assignment function
# --------------------------------------------------

assign_primary_genre <- function(interests, genre_vocabulary) {
  
  matches <- interests[interests %in% genre_vocabulary]
  
  if (length(matches) == 0) {
    return(NA_character_)
  }
  
  matches[[1]]
}


# --------------------------------------------------
# 4. Construct candidate population
# --------------------------------------------------

candidate_population <- movies_analysis %>%
  filter(
    release_year >= 1980,
    release_year < 2020,
    is.na(budget_amount) |
      is.na(gross_worldwide_amount)
  ) %>%
  mutate(
    interests_parsed = map(interests, parse_imdb_list),
    
    primary_genre = map_chr(
      interests_parsed,
      assign_primary_genre,
      genre_vocabulary = conventional_genres
    ),
    
    primary_genre_status = case_when(
      is.na(interests) |
        trimws(interests) == "" |
        trimws(interests) == "[]" ~ "missing_interests",
      
      is.na(primary_genre) ~ "no_exact_genre_match",
      
      TRUE ~ "matched"
    )
  ) %>%
  select(-interests_parsed) %>%
  arrange(release_year, title)


# --------------------------------------------------
# 5. Export candidate population
# --------------------------------------------------

write_csv(
  candidate_population,
  "movie_candidate_population_1980_2019.csv"
)

# --------------------------------------------------
# 6. Validate candidate population
# --------------------------------------------------

candidate_population %>%
  summarise(
    total_rows = n(),
    unique_movies = n_distinct(imdb_id),
    duplicate_ids = total_rows - unique_movies,
    earliest_year = min(release_year),
    latest_year = max(release_year)
  )

candidate_population %>%
  summarise(
    total = n(),
    
    budget_missing = sum(is.na(budget_amount)),
    
    worldwide_gross_missing =
      sum(is.na(gross_worldwide_amount)),
    
    both_missing = sum(
      is.na(budget_amount) &
        is.na(gross_worldwide_amount)
    ),
    
    budget_missing_only = sum(
      is.na(budget_amount) &
        !is.na(gross_worldwide_amount)
    ),
    
    gross_missing_only = sum(
      !is.na(budget_amount) &
        is.na(gross_worldwide_amount)
    )
  )

candidate_population %>%
  count(primary_genre_status, sort = TRUE)

candidate_population %>%
  count(primary_genre, sort = TRUE)


##########################################


source("analysis/create_exa_pilot_sample.R")
readr::read_csv("data/input/exa_pilot_movies_2016.csv")
