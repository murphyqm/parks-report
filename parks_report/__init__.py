import json
from urllib.request import urlopen
import pandas as pd
from urllib.parse import quote
import asyncio
from urllib.error import HTTPError, URLError
from pathlib import Path
from typing import Dict, List, Set
import pandas as pd


regions = [
    "E12000001",
    "E12000002",
    "E12000003",
    "E12000004",
    "E12000005",
    "E12000006",
    "E12000007",
    "E12000008",
    "E12000009",
    "W10000001",
    "W10000006",
    "W10000007",
    "W10000008",
    "W10000009",
    ]


def list_authorities(region_code):
    if region_code not in regions:
        raise ValueError(f"Unknown region code: {region_code}")

    url = (
        f"https://raw.githubusercontent.com/Safer-Parks/"
        f"{region_code}/refs/heads/main/{region_code}_lut.geojson"
    )

    with urlopen(url) as response:
        lut = json.load(response)

    authorities = [
        {
            "region_code": feature["properties"]["region_id"],
            "region_name": feature["properties"]["reg_name_e"],
            "authority_code": feature["properties"]["authority_id"],
            "authority_name": feature["properties"]["auth_name_e"],
        }
        for feature in lut["features"]
    ]
    authorities.sort(key=lambda row: row["authority_name"])

    for row in authorities:
        print(
            f"{row['region_code']} ({row['region_name']}) | "
            f"{row['authority_code']} | {row['authority_name']}"
        )

    return authorities

def clean_type(value):
    """Treat missing, empty, and literal 'null' values as missing."""
    if value is None:
        return None

    value = value.strip()
    if not value or value.casefold() == "null":
        return None

    return value


def combine_types(type_os, type_osm):
    """Put OS first, adding OSM only when it is different."""
    type_os = clean_type(type_os)
    type_osm = clean_type(type_osm)

    if type_os and type_osm:
        if type_os.casefold() == type_osm.casefold():
            return type_os
        return f"{type_os}, {type_osm}"

    return type_os or type_osm


def load_authority_parks(authority):
    region_code = authority["region_code"]
    authority_code = authority["authority_code"]
    authority_name = authority["authority_name"]

    filename = quote(f"{authority_name}_parks.geojson", safe="")
    url = (
        f"https://raw.githubusercontent.com/Safer-Parks/"
        f"{region_code}/refs/heads/main/{authority_code}/{filename}"
    )

    with urlopen(url, timeout=60) as response:
        geojson = json.load(response)

    records = []
    for feature in geojson["features"]:
        props = feature["properties"]
        type_os = clean_type(props.get("Type (OS)"))
        type_osm = clean_type(props.get("Type (OSM)"))

        records.append({
            **authority,
            "park_id": props.get("new_park_id"),
            "park_name": props.get("Park Name"),
            "area_m2": props["Total Area (m²)"],
            "type_os": type_os,
            "type_osm": type_osm,
            "park_type": combine_types(type_os, type_osm),
        })

    print(f"{authority_name}: loaded {len(records)} parks")
    return records

def load_parks(authorities):
    columns = [
        "region_code", "region_name",
        "authority_code", "authority_name",
        "park_id", "park_name", "area_m2",
        "type_os", "type_osm", "park_type",
    ]

    park_records = []
    for authority in authorities:
        park_records.extend(load_authority_parks(authority))

    parks = pd.DataFrame.from_records(park_records, columns=columns)
    parks["area_m2"] = pd.to_numeric(parks["area_m2"], errors="raise")

    print(f"Total parks: {len(parks)}")
    print(f"Missing areas: {parks['area_m2'].isna().sum()}")
    print(f"Missing types: {parks['park_type'].isna().sum()}")

    parks.head()
    return parks

def summarise_authorities(parks):
    authority_stats = (
        parks.groupby(
            ["region_code", "region_name", "authority_code", "authority_name"],
            as_index=False,
        )
        .agg(
            park_count=("park_name", "size"),
            total_area_m2=("area_m2", lambda values: values.sum(min_count=1)),
            mean_area_m2=("area_m2", "mean"),
            median_area_m2=("area_m2", "median"),
            missing_area_count=("area_m2", lambda values: values.isna().sum()),
        )
    )
    return authority_stats
    
def summarise_regions(parks):
    region_stats = (
        parks.groupby(["region_code", "region_name"], as_index=False)
        .agg(
            park_count=("park_name", "size"),
            total_area_m2=("area_m2", lambda values: values.sum(min_count=1)),
            mean_area_m2=("area_m2", "mean"),
            median_area_m2=("area_m2", "median"),
            missing_area_count=("area_m2", lambda values: values.isna().sum()),
        )
    )
    return region_stats


"""
### using the data availability checker class ###
This is a class, so needs to be instantiated on first use!
e.g. checker = pr.DataAvailabilityChecker() (if you import this module as pr)

So the full workflow would look like: (commented lines have a redundant # added to make it obvious)

---
import parks_report as pr

# Check all regions (default)
checker = pr.DataAvailabilityChecker()
df = checker.check_data_availability()

# Check a single region
df = checker.check_data_availability("E12000003")

# Check multiple regions
df = checker.check_data_availability(["E12000001", "E12000002"])

# Check a single authority, with debugging
df = checker.check_data_availability(authority_code="E06000001", verbose=True)
---
"""

class DataAvailabilityChecker:
    """Check which data types are available for each park via GitHub URLs."""
    
    # # Data types to check - partial filenames or directory patterns
    # DATA_TYPES = {
    #     'parks': 'parks.geojson',
    #     'pocket_parks': 'pocket_parks.geojson',
    #     'pp_or_g_cmb': 'pp_or_g_cmb.geojson',
    #     'park_entrances': 'park_entrances.geojson',
    #     'calc_entrances': 'calc_entrances.geojson',
    #     '15_min': '15_min.geojson',
    #     'street_lamps': 'street_lamps.geojson',
    #     'national_cycle_network': 'national_cycle_network.geojson',
    #     'features_within_pp_or_g': 'features_within_pp_or_g.geojson',
    #     'features_not_in_pp_or_g': 'features_not_in_pp_or_g.geojson',
    #     'bench_dataset': 'bench_dataset/',
    #     'cycling_dataset': 'cycling_dataset/',
    #     'walking_dataset_v2': 'walking_dataset_v2/',
    #     'toilet_dataset': 'toilet_dataset/',
    #     'NACH_dataset': 'NACH_dataset/',
    #     'NACH_dataset_v2': 'NACH_dataset_v2/',
    # }

     # Data types to check - partial filenames or directory patterns
    DATA_TYPES = {
        'park_entrances': 'park_entrances.geojson',
        'calc_entrances': 'calc_entrances.geojson',
        'features_within_pp_or_g': 'features_within_pp_or_g.geojson',
        'features_not_in_pp_or_g': 'features_not_in_pp_or_g.geojson',
        'bench_dataset': 'bench_dataset/',
        'street_lights': 'street_lights_200m/',
        'cycling_dataset_v2': 'cycling_dataset_v2/',
        'walking_dataset_v2': 'walking_dataset_v2/',
        'toilet_dataset': 'toilet_dataset/',
        'NACH_dataset': 'NACH_dataset/',
        'Visibility_analysis': '_pp_or_g_cmb'
    }
    
    # Regions (hand-listed, will need to update if other areas are added)
    # to do - this was in a different file, need to merge region definitions sop not duplicated
    REGIONS = [
        "E12000001", "E12000002", "E12000003", "E12000004", "E12000005",
        "E12000006", "E12000007", "E12000008", "E12000009",
        "W10000001", "W10000006", "W10000007", "W10000008", "W10000009",
    ]
    
    GITHUB_BASE = "https://raw.githubusercontent.com/Safer-Parks"
    
    def __init__(self, use_cache: bool = False):
        """
        Initialize the checker.
        
        Args:
            use_cache: Whether to cache URL results (default False for debugging)
        """
        self.results = []
        self.cache = {}
        self.use_cache = use_cache
        
    def check_data_availability(self, region_codes = None, authority_code: str = None, verbose: bool = False, limit: int = None):
        """
        Check data availability for parks in specified regions or a single authority.
        
        Args:
            region_codes: Region code (string) or list of region codes to check. 
                         If None, checks all regions. Ignored if authority_code is provided.
            authority_code: Specific authority code to check (e.g., 'E06000001'). 
                           If provided, checks only this authority within its region.
            verbose: Print detailed debugging info
            limit: Maximum number of parks to check per authority (for testing). None = all parks
            
        Returns:
            GeoDataFrame with columns: region_code, authority_code, authority_name, 
            park_name, geometry, and boolean columns for each data type
        """
        # Clear cache and results for fresh run
        self.cache = {}
        self.results = []
        
        if limit:
            print(f"Testing mode: checking first {limit} parks per authority")
        
        # If a specific authority is requested, infer the region from it
        if authority_code:
            print(f"Searching for authority {authority_code}...")
            self._check_authority_direct(authority_code, verbose=verbose, limit=limit)
        else:
            # Original behavior: check regions
            if region_codes is None:
                region_codes = self.REGIONS
            elif isinstance(region_codes, str):
                # Handle single region code passed as string
                region_codes = [region_codes]
            
            for region_code in region_codes:
                print(f"Checking region {region_code}...")
                self._check_region(region_code, verbose=verbose, limit=limit)
        
        # Create dataframe from results
        df = pd.DataFrame(self.results)
        
        if df.empty:
            print("No data found!")
            return df
        
        # Reorder columns: identifiers first, geometry, then data types
        id_cols = ['region_code', 'authority_code', 'authority_name', 'park_name', 'geometry']
        data_cols = sorted([col for col in df.columns if col not in id_cols])
        df = df[id_cols + data_cols]
        
        # Convert to GeoDataFrame (coordinates are already in EPSG:27700 from GeoJSON)
        import geopandas as gpd
        from shapely.geometry import shape
        
        # Convert GeoJSON dict geometries to shapely geometries
        df['geometry'] = df['geometry'].apply(lambda geom: shape(geom) if geom else None)
        
        gdf = gpd.GeoDataFrame(df, geometry='geometry', crs='EPSG:27700')
        
        return gdf.sort_values(['region_code', 'authority_code', 'park_name']).reset_index(drop=True)
    
    def _check_region(self, region_code: str, verbose: bool = False, limit: int = None) -> None:
        """Check all authorities in a region."""
        # Fetch the region LUT to get list of authorities
        authorities = self._fetch_authorities(region_code)
        
        if not authorities:
            print(f"  No authorities found for {region_code}")
            return
        
        for auth in authorities:
            self._check_authority(region_code, auth['authority_code'], auth['authority_name'], verbose=verbose, limit=limit)
    
    def _check_authority_direct(self, authority_code: str, verbose: bool = False, limit: int = None) -> None:
        """Check a specific authority by searching all regions for it."""
        # Try all regions to find this authority
        for region_code in self.REGIONS:
            authorities = self._fetch_authorities(region_code)
            
            for auth in authorities:
                if auth['authority_code'] == authority_code:
                    print(f"  Found {auth['authority_name']} ({authority_code}) in region {region_code}")
                    self._check_authority(region_code, auth['authority_code'], auth['authority_name'], verbose=verbose, limit=limit)
                    return
        
        print(f"  Authority {authority_code} not found in any region")
    
    def _fetch_authorities(self, region_code: str) -> List[Dict]:
        """Fetch list of authorities from region LUT."""
        url = f"{self.GITHUB_BASE}/{region_code}/refs/heads/main/{region_code}_lut.geojson"
        
        try:
            with urlopen(url, timeout=10) as response:
                geojson = json.load(response)
            
            authorities = []
            seen = set()
            for feature in geojson.get("features", []):
                props = feature.get("properties", {})
                auth_id = props.get("authority_id")
                auth_name = props.get("auth_name_e")
                
                # Avoid duplicates
                if auth_id and auth_id not in seen:
                    authorities.append({
                        'authority_code': auth_id,
                        'authority_name': auth_name or auth_id
                    })
                    seen.add(auth_id)
            
            return authorities
        
        except (HTTPError, URLError, json.JSONDecodeError) as e:
            print(f"  Error fetching authorities for {region_code}: {e}")
            return []
    
    def _check_authority(self, region_code: str, authority_code: str, authority_name: str, verbose: bool = False, limit: int = None) -> None:
        """Check all parks within an authority."""
        # Fetch parks list from authority (with both ID types and geometry)
        parks = self._fetch_parks(region_code, authority_code, authority_name)
        
        # Apply limit if specified
        if limit:
            parks = parks[:limit]
        
        for i, park in enumerate(parks):
            park_name = park.get('name', '')
            park_official_id = park.get('park_official_id', '')
            new_park_id = park.get('new_park_id', '')
            geometry = park.get('geometry')
            
            if verbose:
                print(f"    Checking park {i+1}/{len(parks)}: {park_name}")
                print(f"      park_official_id (for cycling/bench/toilet/walking): {park_official_id}")
                print(f"      new_park_id (for visibility/foliage/NACH): {new_park_id}")
            
            availability = {
                'region_code': region_code,
                'authority_code': authority_code,
                'authority_name': authority_name,
                'park_name': park_name,
                'geometry': geometry,
            }
            
            # Check each data type
            for data_type, pattern in self.DATA_TYPES.items():
                availability[data_type] = self._check_url_exists(
                    region_code, authority_code, authority_name, park_name, 
                    park_official_id, new_park_id, pattern,
                    data_type=data_type, verbose=verbose
                )
            
            self.results.append(availability)

    
    def _fetch_parks(self, region_code: str, authority_code: str, authority_name: str) -> List[Dict]:
        """
        Fetch park names, IDs, and geometries from the parks geojson file.
        
        Returns both park_offical_id (for cycling/bench/toilet/walking datasets)
        and new_park_id (for visibility/foliage/NACH datasets).
        
        Args:
            region_code: Region code
            authority_code: Authority code
            authority_name: Authority name
            
        Returns:
            List of dicts with 'name', 'park_official_id', 'new_park_id', and 'geometry'
        """
        from urllib.parse import quote
        filename = quote(f"{authority_name}_parks.geojson", safe="")
        url = f"{self.GITHUB_BASE}/{region_code}/refs/heads/main/{authority_code}/{filename}"
        
        try:
            with urlopen(url, timeout=10) as response:
                geojson = json.load(response)
            
            parks = []
            for feature in geojson.get("features", []):
                props = feature.get("properties", {})
                park_name = props.get("Park Name")
                park_official_id = props.get("park_offical_id")  # Note: spelled "offical" in data
                new_park_id = props.get("new_park_id")
                geometry = feature.get("geometry")
                
                if park_name and park_official_id:
                    parks.append({
                        'name': park_name,
                        'park_official_id': park_official_id,  # For cycling, bench, toilet, walking
                        'new_park_id': new_park_id or park_official_id,  # For visibility, foliage, NACH
                        'geometry': geometry
                    })
            
            print(f"  {authority_name}: found {len(parks)} parks")
            if parks:
                # Print first park to see what IDs we're getting
                p = parks[0]
                print(f"    Sample: {p['name']} - park_official_id: {p['park_official_id']}, new_park_id: {p['new_park_id']}")
            return parks
        
        except (HTTPError, URLError, json.JSONDecodeError) as e:
            print(f"  Error fetching parks for {authority_name}: {e}")
            return []
    
    def _check_url_exists(
        self, 
        region_code: str, 
        authority_code: str, 
        authority_name: str,
        park_name: str,
        park_official_id: str,
        new_park_id: str,
        pattern: str,
        data_type: str = None,
        verbose: bool = False
    ) -> bool:
        """
        Check if a data file exists at a URL using the correct path patterns.
        
        Uses park_offical_id for: cycling, bench, toilet, walking datasets
        Uses new_park_id for: visibility, foliage, NACH datasets
        
        Args:
            region_code: Region code
            authority_code: Authority code
            authority_name: Authority name
            park_name: Park name (display name)
            park_official_id: park_offical_id from properties (for cycling/bench/toilet/walking)
            new_park_id: new_park_id from properties (for visibility/foliage/NACH)
            pattern: File/directory pattern to check
            data_type: Data type name (for debugging)
            verbose: Print debug info
            
        Returns:
            True if the data exists (HTTP 200), False otherwise
        """
        from urllib.parse import quote
        
        # Determine the URL based on data type
        auth_path = f"{self.GITHUB_BASE}/{region_code}/refs/heads/main/{authority_code}"
        url = None
        used_id = None  # Track which ID was used for verbose output
        
        # Match on the actual pattern value
        if 'parks.geojson' in pattern and '_pp_or_g' not in pattern:
            if pattern == 'parks.geojson':
                filename = quote(f"{authority_name}_parks.geojson", safe="")
                url = f"{auth_path}/{filename}"
        elif 'park_entrances.geojson' in pattern:
            filename = quote(f"{authority_name}_park_entrances.geojson", safe="")
            url = f"{auth_path}/{filename}"
        elif 'calc_entrances.geojson' in pattern:
            filename = quote(f"{authority_name}_calc_entrances.geojson", safe="")
            url = f"{auth_path}/{filename}"
        elif 'features_within_pp_or_g.geojson' in pattern:
            filename = quote(f"{authority_name}_features_within_pp_or_g.geojson", safe="")
            url = f"{auth_path}/{filename}"
        elif 'features_not_in_pp_or_g.geojson' in pattern:
            filename = quote(f"{authority_name}_features_not_in_pp_or_g.geojson", safe="")
            url = f"{auth_path}/{filename}"
        elif 'bench_dataset' in pattern:
            # Uses park_offical_id: bench_dataset/{park_official_id}.geojson
            url = f"{auth_path}/bench_dataset/{park_official_id}.geojson"
            used_id = park_official_id
        elif 'street_lights' in pattern:
            # Authority-level: street_lights_200m/{authName}_street_lights_200m.geojson
            filename = quote(f"{authority_name}_street_lights_200m.geojson", safe="")
            url = f"{auth_path}/street_lights_200m/{filename}"
        elif 'cycling_dataset' in pattern:
            # Uses park_offical_id: cycling_dataset_v2/{park_official_id}_cycling.geojson
            url = f"{auth_path}/cycling_dataset_v2/{park_official_id}_cycling.geojson"
            used_id = park_official_id
        elif 'walking_dataset' in pattern:
            # Uses park_offical_id: walking_dataset_v2/{park_official_id}_walking.geojson
            url = f"{auth_path}/walking_dataset_v2/{park_official_id}_walking.geojson"
            used_id = park_official_id
        elif 'toilet_dataset' in pattern:
            # Uses park_offical_id: toilet_dataset/{park_official_id}_toilets.geojson
            url = f"{auth_path}/toilet_dataset/{park_official_id}_toilets.geojson"
            used_id = park_official_id
        elif 'NACH_dataset' in pattern:
            # Uses park_official_id: NACH_dataset/{park_official_id}_NACH.geojson
            url = f"{auth_path}/NACH_dataset/{park_official_id}_NACH.geojson"
            used_id = park_official_id
        elif 'pp_or_g_cmb' in pattern or 'Visibility' in pattern:
            # Uses new_park_id: {authName}_pp_or_g_cmb/{new_park_id}_visibility.geojson
            filename = quote(f"{authority_name}_pp_or_g_cmb", safe="")
            url = f"{auth_path}/{filename}/{new_park_id}_visibility.geojson"
            used_id = new_park_id
        
        if not url:
            if verbose:
                print(f"Warning {data_type}: No URL constructed for pattern '{pattern}'")
            return False
        
        # Check cache first (only if caching enabled)
        if self.use_cache and url in self.cache:
            if verbose:
                result = "✓" if self.cache[url] else "✗"
                print(f"    {result} {data_type}: {used_id} (cached)")
            return self.cache[url]
        
        try:
            response = urlopen(url, timeout=5)
            exists = response.status == 200
            if self.use_cache:
                self.cache[url] = exists
            if verbose:
                result = "✓" if exists else "✗"
                print(f"    {result} {data_type}: {used_id}")
            return exists
        
        except HTTPError as e:
            # 404 means file doesn't exist
            if self.use_cache:
                self.cache[url] = False
            return False
        
        except (URLError, Exception):
            # Network errors, timeouts, etc. - consider as unavailable
            if self.use_cache:
                self.cache[url] = False
            return False


def main():
    """Main function to run the data availability check."""
    checker = DataAvailabilityChecker()
    
    # Check specific region(s) or all if not specified
    # df = checker.check_data_availability(['E12000001'])  # Single region
    df = checker.check_data_availability()  # All regions
    
    # Display summary statistics
    print(f"\n{'='*80}")
    print(f"Data Availability Summary")
    print(f"{'='*80}")
    print(f"Total parks: {len(df)}")
    print(f"\nData type coverage (% of parks with data):")
    
    # Calculate coverage for each data type
    data_cols = [col for col in df.columns if col not in ['region_code', 'authority_code', 'authority_name', 'park_name']]
    for col in sorted(data_cols):
        coverage = (df[col].sum() / len(df) * 100) if len(df) > 0 else 0
        print(f"  {col:30s}: {coverage:6.1f}%")
    
    # Display the full dataframe (first 20 rows)
    print(f"\n{'='*80}")
    print(f"Sample Data (first 20 parks):")
    print(f"{'='*80}")
    print(df.head(20).to_string())
    
    # Save to CSV
    output_file = 'data_availability_matrix.csv'
    df.to_csv(output_file, index=False)
    print(f"\nResults saved to {output_file}")
    
    return df


def plot_dataset_availability(gdf, dataset_column: str, region_code: str = None, auth: bool = False):
    """
    Plot a static geospatial map showing which parks have a specific dataset.
    Uses EPSG:27700 (British National Grid) coordinate system.
    
    Args:
        gdf: GeoDataFrame from check_data_availability() (optionally filtered by region)
        dataset_column: Name of the dataset column to visualize (e.g., 'cycling_dataset_v2')
        region_code: Optional - if provided, filters gdf to this region before plotting
        
    Example:
        checker = DataAvailabilityChecker()
        gdf = checker.check_data_availability("E12000003")
        plot_dataset_availability(gdf, 'cycling_dataset_v2')
    """
    import geopandas as gpd
    import matplotlib.pyplot as plt
    
    if dataset_column not in gdf.columns:
        print(f"Dataset '{dataset_column}' not found in dataframe")
        return
    
    # Filter to region if specified
    plot_gdf = gdf
    if region_code:
        plot_gdf = gdf[gdf['region_code'] == region_code]
        if plot_gdf.empty:
            print(f"No data found for region {region_code}")
            return

    if auth:
        auth_name = gdf.authority_name[0]
    else:
        auth_name = ""
    
    # Create boolean column for visualization
    plot_gdf = plot_gdf.copy()
    plot_gdf['has_data'] = plot_gdf[dataset_column].astype(bool)
    
    # Create plot
    fig, ax = plt.subplots(figsize=(12, 10))
    
    # Plot parks with no data in magenta
    plot_gdf[~plot_gdf['has_data']].plot(
        ax=ax,
        color='magenta',
        edgecolor='black',
        linewidth=0.5,
        alpha=0.6,
        label='No data'
    )
    
    # Plot parks with data in green
    plot_gdf[plot_gdf['has_data']].plot(
        ax=ax,
        color='green',
        edgecolor='black',
        linewidth=0.5,
        alpha=0.6,
        label='Has data'
    )
    
    region_title = f" ({region_code})" if region_code else f" ({auth_name})"
    ax.set_title(f'`{dataset_column}` Availability{region_title}', fontsize=14, fontweight='bold')
    ax.set_xlabel('Easting (m)', fontsize=10)
    ax.set_ylabel('Northing (m)', fontsize=10)
    ax.legend(loc='upper right')
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.show()
    
    # Print statistics
    has_count = plot_gdf['has_data'].sum()
    total_count = len(plot_gdf)
    region_text = f" for {region_code}" if region_code else ""
    print(f"\n{dataset_column} Coverage{region_text}:")
    print(f"  Parks with data: {has_count}/{total_count} ({has_count/total_count*100:.1f}%)")


def get_coverage_summary(gdf: 'gpd.GeoDataFrame', output_file: str = None) -> pd.DataFrame:
    """
    Calculate data coverage percentage for each dataset per authority.
    
    Args:
        gdf: GeoDataFrame from check_data_availability()
        output_file: Optional path to save CSV (e.g., 'coverage_summary.csv')
        
    Returns:
        DataFrame with columns: authority_code, authority_name, 
        and coverage percentage for each dataset
        
    Example:
        checker = DataAvailabilityChecker()
        gdf = checker.check_data_availability("E12000003")
        summary = get_coverage_summary(gdf, output_file='coverage.csv')
    """
    # Datasets to include in summary
    datasets = [
        'NACH_dataset',
        'Visibility_analysis',
        'bench_dataset',
        'park_entrances',
        'calc_entrances',
        'cycling_dataset_v2',
        'walking_dataset_v2',
        'street_lights',
        'toilet_dataset'
    ]
    
    # Filter to only datasets that exist in the dataframe
    datasets = [d for d in datasets if d in gdf.columns]
    
    if not datasets:
        print("No recognized datasets found in dataframe")
        return pd.DataFrame()
    
    # Group by authority and calculate coverage
    summary_data = []
    
    for (auth_code, auth_name), group in gdf.groupby(['authority_code', 'authority_name']):
        row = {
            'authority_code': auth_code,
            'authority_name': auth_name,
        }
        
        # Calculate coverage for each dataset
        for dataset in datasets:
            coverage = 100 * (group[dataset].sum() / len(group))
            row[dataset] = coverage
        
        summary_data.append(row)
    
    summary_df = pd.DataFrame(summary_data)
    
    # Reorder columns: auth info first, then datasets
    col_order = ['authority_code', 'authority_name'] + datasets
    summary_df = summary_df[col_order]
    
    # Save to file if requested
    if output_file:
        summary_df.to_csv(output_file, index=False)
        print(f"Coverage summary saved to {output_file}")
    
    return summary_df


if __name__ == '__main__':
    main()
