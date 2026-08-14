#!/usr/bin/env Rscript

suppressPackageStartupMessages({
  library(jsonlite)
  library(ncdf4)
  library(readxl)
})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 6) {
  stop(paste(
    "usage: audit_irrigation_efficiency_gaps.R IRRIGATION MASK SOURCE_RDS",
    "SUBREGION_RDS EFFICIENCY_XLSX OUTPUT_JSON"
  ))
}

irrigation_path <- args[[1]]
mask_path <- args[[2]]
source_rds_path <- args[[3]]
subregion_rds_path <- args[[4]]
efficiency_xlsx_path <- args[[5]]
output_path <- args[[6]]

read_nc <- function(path, variable) {
  handle <- nc_open(path)
  on.exit(nc_close(handle))
  list(
    values = ncvar_get(handle, variable),
    lon = ncvar_get(handle, "lon"),
    lat = ncvar_get(handle, "lat")
  )
}

irrigation <- read_nc(irrigation_path, "irrigation_efficiency")
landmask <- read_nc(mask_path, "mask")
source_rds <- readRDS(source_rds_path)
subregion_rds <- readRDS(subregion_rds_path)
efficiency_table <- read_excel(efficiency_xlsx_path)

if (!identical(dim(irrigation$values), dim(landmask$values))) {
  stop("irrigation efficiency and land mask dimensions differ")
}
if (!identical(dim(source_rds), c(720L, 360L))) {
  stop("unexpected 30 arcmin source RDS dimensions")
}
if (!identical(dim(subregion_rds), c(3600L, 1800L))) {
  stop("unexpected 6 arcmin subregion RDS dimensions")
}

gap <- is.nan(irrigation$values) & landmask$values == 1
indices <- which(gap, arr.ind = TRUE)
gap_lon <- irrigation$lon[indices[, 1]]
gap_lat <- irrigation$lat[indices[, 2]]

parent_lon_index <- floor((gap_lon + 180) / 0.5) + 1L
parent_lat_index <- floor((gap_lat + 90) / 0.5) + 1L
parent_lon_index <- pmax(1L, pmin(720L, parent_lon_index))
parent_lat_index <- pmax(1L, pmin(360L, parent_lat_index))
parent_values <- source_rds[cbind(parent_lon_index, parent_lat_index)]
parent_ids <- paste(parent_lon_index, parent_lat_index, sep = ":")
unique_parent_indices <- unique(cbind(parent_lon_index, parent_lat_index))

parent_subregion_coverage <- apply(unique_parent_indices, 1, function(parent) {
  lon_start <- (parent[[1]] - 1L) * 5L + 1L
  lat_start <- (parent[[2]] - 1L) * 5L + 1L
  block <- subregion_rds[lon_start:(lon_start + 4L), lat_start:(lat_start + 4L)]
  sum(!is.na(block))
})
table_subregions <- sort(unique(efficiency_table$Subregion_number))
grid_subregions <- sort(unique(as.vector(subregion_rds[!is.na(subregion_rds)])))

lat_band <- floor(gap_lat / 10) * 10
lon_band <- floor(gap_lon / 20) * 20
tile <- data.frame(lon_min = lon_band, lat_min = lat_band)
tile_counts <- aggregate(rep(1L, nrow(tile)), by = tile, FUN = sum)
names(tile_counts)[3] <- "gap_count"
tile_counts <- tile_counts[order(-tile_counts$gap_count, tile_counts$lat_min, tile_counts$lon_min), ]

lat_counts <- aggregate(rep(1L, length(lat_band)), by = list(lat_min = lat_band), FUN = sum)
names(lat_counts)[2] <- "gap_count"
lat_counts <- lat_counts[order(lat_counts$lat_min), ]

result <- list(
  schema_version = 1,
  generated_utc = format(Sys.time(), tz = "UTC", usetz = TRUE),
  inputs = list(
    irrigation_parameter = irrigation_path,
    landmask = mask_path,
    efficiency_source_rds = source_rds_path,
    subregion_source_rds = subregion_rds_path,
    efficiency_source_xlsx = efficiency_xlsx_path
  ),
  source_rds = list(
    dimensions = unname(dim(source_rds)),
    missing_count = sum(is.na(source_rds)),
    finite_count = sum(is.finite(source_rds)),
    finite_min = min(source_rds, na.rm = TRUE),
    finite_mean = mean(source_rds, na.rm = TRUE),
    finite_max = max(source_rds, na.rm = TRUE)
  ),
  active_grid_gaps = list(
    count = nrow(indices),
    fraction_of_active_cells = nrow(indices) / sum(landmask$values == 1, na.rm = TRUE),
    longitude_min = min(gap_lon),
    longitude_max = max(gap_lon),
    latitude_min = min(gap_lat),
    latitude_max = max(gap_lat),
    unique_parent_30min_cells = length(unique(parent_ids)),
    parent_source_missing_count = sum(is.na(parent_values)),
    parent_source_finite_count = sum(is.finite(parent_values)),
    parent_cells_with_no_valid_6min_subregion = sum(parent_subregion_coverage == 0),
    parent_cells_with_partial_6min_subregion = sum(
      parent_subregion_coverage > 0 & parent_subregion_coverage < 25
    ),
    parent_cells_with_complete_6min_subregion = sum(parent_subregion_coverage == 25)
  ),
  subregion_contract = list(
    grid_unique_ids = grid_subregions,
    table_unique_ids = table_subregions,
    grid_ids_missing_from_table = setdiff(grid_subregions, table_subregions),
    table_covers_all_grid_ids = length(setdiff(grid_subregions, table_subregions)) == 0
  ),
  latitude_bands_10deg = lat_counts,
  top_tiles_20x10deg = head(tile_counts, 20)
)

dir.create(dirname(output_path), recursive = TRUE, showWarnings = FALSE)
write_json(result, output_path, pretty = TRUE, auto_unbox = TRUE, digits = 15)
cat("wrote", output_path, "\n")
