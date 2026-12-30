library(tidyverse)

# Use the same source dataset and released-movie definition as the main analysis.
file <- "data/input/imdb_movies_1920_2026.csv"

pilot_movies_2016 <- read_csv(file, show_col_types = FALSE) %>%
  filter(
    release_year == 2016,
    production_status == "released",
    !is.na(imdb_votes)
  ) %>%
  distinct(imdb_id, .keep_all = TRUE) %>%
  arrange(desc(imdb_votes), imdb_id) %>%
  slice_head(n = 10) %>%
  select(
    imdb_id,
    title,
    release_year,
    genres,
    imdb_votes,
    any_of(c("interests", "primary_genre"))
  )

stopifnot(nrow(pilot_movies_2016) == 10)
stopifnot(n_distinct(pilot_movies_2016$imdb_id) == 10)

print(
  pilot_movies_2016 %>%
    select(imdb_id, title, release_year, imdb_votes),
  n = Inf
)

# The Python pilot reads this CSV. Keep the genres/interests columns as
# their original JSON-array strings; Python validates and parses them.
dir.create("data/input", recursive = TRUE, showWarnings = FALSE)
write_csv(pilot_movies_2016, "data/input/exa_pilot_movies_2016.csv")
