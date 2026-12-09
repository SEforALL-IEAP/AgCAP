"""
Helpers for w_occ_permanent_water_extraction.ipynb.

Builds the permanent-water raster read by the data extraction (data/raw/w_occ/input_file/):
JRC Global Surface Water yearly water classes (0 no data, 1 not water, 2 seasonal, 3 permanent),
class 1 masked, per-pixel median over the chosen years, clipped to the country.
Two ways: Google Earth Engine (original workflow) or a direct download of the JRC tiles (no account).
"""
from pathlib import Path
from datetime import datetime
import re
import shutil
import urllib.request

import numpy as np
import geopandas as gpd
import rasterio
from rasterio.features import geometry_mask
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.windows import Window, from_bounds

JRC_BASE = 'https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/YearlyClassification/LATEST/tiles'
RES, TILE_PX = 0.00025, 40000   # JRC tiles: 10 x 10 degrees, 40,000 pixels per side


# ----------------------------------------------------------------------------------------------
# Folders
# ----------------------------------------------------------------------------------------------
def project_paths(project_root):
    root = Path(project_root)
    p = {
        'w_occ': root / 'data/raw/w_occ',
        'input': root / 'data/raw/w_occ/input_file',
        'tiles': root / 'data/raw/w_occ/jrc_yearly_tiles',     # JRC downloads (python option)
        'gee_export': root / 'data/raw/w_occ/gee_export',      # put the files downloaded from Google Drive here
        'adm0': root / 'data/raw/admin/adm0/input_file',
    }
    for k in ('tiles', 'gee_export'):
        p[k].mkdir(parents=True, exist_ok=True)
    return p


def read_adm0(adm0_dir):
    files = sorted(Path(adm0_dir).glob('*.shp')) + sorted(Path(adm0_dir).glob('*.gpkg'))
    if len(files) != 1:
        raise FileNotFoundError(f'Expected one country boundary file (.shp or .gpkg) in {adm0_dir}, found {len(files)}')
    adm0 = gpd.read_file(files[0]).to_crs('EPSG:4326')
    print(f'Country boundary: {files[0].name}')
    return adm0


def output_name(years, method):
    return f'w_occ_JRC_GSW_waterclass_{years[0]}_{years[-1]}_median_{method}.tif'


# ----------------------------------------------------------------------------------------------
# Option A: Python, no GEE account
# ----------------------------------------------------------------------------------------------
def available_years():
    html = urllib.request.urlopen(JRC_BASE + '/').read().decode()
    return sorted({int(y) for y in re.findall(r'yearlyClassification(\d{4})/', html)})


def _needed_offsets(bounds):
    minx, miny, maxx, maxy = bounds
    rows = range(int((80 - maxy) // 10), int((80 - miny) // 10) + 1)    # tile rows counted from 80N
    cols = range(int((minx + 180) // 10), int((maxx + 180) // 10) + 1)  # tile columns counted from 180W
    return [(r * TILE_PX, c * TILE_PX) for r in rows for c in cols]


def download_tiles(years, adm0, tiles_dir):
    """Download the JRC yearly tiles that cover the country (files already present are skipped)."""
    tiles = {}
    for year in years:
        html = urllib.request.urlopen(f'{JRC_BASE}/yearlyClassification{year}/').read().decode()
        listed = set(re.findall(rf'(yearlyClassification{year}[-_]\d{{10}}-\d{{10}}\.tif)', html))
        tiles[year] = []
        for r, c in _needed_offsets(adm0.total_bounds):
            name = next((n for n in listed if n.endswith(f'{r:010d}-{c:010d}.tif')), None)
            if name is None:
                continue                      # no tile there (open sea only)
            dest = Path(tiles_dir) / name
            if not dest.exists():
                print(f'  downloading {name}')
                urllib.request.urlretrieve(f'{JRC_BASE}/yearlyClassification{year}/{name}', dest)
            tiles[year].append(dest)
        print(f'{year}: {len(tiles[year])} tiles')
    return tiles


def build_median(tiles, adm0, out_path, strip=1024):
    """Median of the yearly classes (class 1 masked), clipped to the country, written in strips of rows."""
    geom = adm0.union_all()
    minx, miny, maxx, maxy = adm0.total_bounds
    L, T = np.floor(minx / RES) * RES, np.ceil(maxy / RES) * RES
    W, H = int(np.ceil((maxx - L) / RES)), int(np.ceil((T - miny) / RES))
    tr = from_origin(L, T, RES, RES)
    srcs = {y: [rasterio.open(f) for f in fs] for y, fs in tiles.items()}

    def read_year(y, r0, h):
        a = np.zeros((h, W), np.uint8)
        top, bot, R = T - r0 * RES, T - (r0 + h) * RES, L + W * RES
        for s in srcs[y]:
            l2, b2, r2, t2 = max(L, s.bounds.left), max(bot, s.bounds.bottom), min(R, s.bounds.right), min(top, s.bounds.top)
            if l2 >= r2 or b2 >= t2:
                continue
            d = s.read(1, window=from_bounds(l2, b2, r2, t2, s.transform).round_offsets().round_lengths())
            c0, rr0 = int(round((l2 - L) / RES)), int(round((top - t2) / RES))
            a[rr0:rr0 + d.shape[0], c0:c0 + d.shape[1]] = d
        return a

    prof = dict(driver='GTiff', dtype='float32', width=W, height=H, count=1, crs='EPSG:4326', transform=tr,
                nodata=np.nan, tiled=True, blockxsize=512, blockysize=512, compress='deflate', predictor=3, BIGTIFF='YES')
    print('Computing the median (this takes a few minutes)...')
    with rasterio.open(out_path, 'w', **prof) as dst:
        for r0 in range(0, H, strip):
            h = min(strip, H - r0)
            st = np.stack([read_year(y, r0, h) for y in tiles])
            n0, n2, n3 = (st == 0).sum(0), (st == 2).sum(0), (st == 3).sum(0)    # class 1 is left out (masked)
            n = n0 + n2 + n3
            val = lambda i: np.where(i < n0, 0.0, np.where(i < n0 + n2, 2.0, 3.0))
            med = np.where(n % 2 == 1, val(n // 2), (val(np.maximum(n // 2 - 1, 0)) + val(n // 2)) / 2).astype(np.float32)
            med[n == 0] = np.nan
            land = geometry_mask([geom], out_shape=med.shape, invert=True,
                                 transform=rasterio.windows.transform(Window(0, r0, W, h), tr))
            med[~land] = np.nan                  # clip to the country: removes the open sea (coded as permanent water)
            dst.write(med, 1, window=Window(0, r0, W, h))
    for fs in srcs.values():
        for s in fs:
            s.close()
    print(f'Raster written: {out_path}')
    return out_path


def run_python(project_root, years):
    p = project_paths(project_root)
    adm0 = read_adm0(p['adm0'])
    tiles = download_tiles(years, adm0, p['tiles'])
    return build_median(tiles, adm0, p['w_occ'] / output_name(years, 'python'))


# ----------------------------------------------------------------------------------------------
# Option B: Google Earth Engine
# ----------------------------------------------------------------------------------------------
def start_gee_export(years, gee_project, gaul_country, drive_folder='EarthEngineExports'):
    """Log in to Earth Engine and start the export to Google Drive (the original GEE script)."""
    import ee
    ee.Authenticate()
    ee.Initialize(project=gee_project)
    country = ee.FeatureCollection('FAO/GAUL/2015/level0').filter(ee.Filter.eq('ADM0_NAME', gaul_country))
    yearly = ee.ImageCollection('JRC/GSW1_4/YearlyHistory').filter(ee.Filter.calendarRange(years[0], years[-1], 'year'))
    composite = yearly.map(lambda img: img.updateMask(img.select('waterClass').neq(1)).clip(country)).median()
    prefix = Path(output_name(years, 'gee')).stem
    task = ee.batch.Export.image.toDrive(
        image=composite.select('waterClass'), description=prefix, folder=drive_folder, fileNamePrefix=prefix,
        region=country.geometry(), scale=30, crs='EPSG:4326', maxPixels=1e13, fileFormat='GeoTIFF')
    task.start()
    print(f'Export started: "{prefix}" to the Google Drive folder "{drive_folder}".')
    print('Follow it at https://code.earthengine.google.com/tasks (it can take an hour or more).')
    return task


def finish_gee_export(project_root, years):
    """Merge the file(s) downloaded from Google Drive into data/raw/w_occ/gee_export/ into one raster."""
    p = project_paths(project_root)
    out = p['w_occ'] / output_name(years, 'gee')
    parts = sorted(p['gee_export'].glob('*.tif'))
    if not parts:
        raise FileNotFoundError(f'No .tif files in {p["gee_export"]}. Download the export from Google Drive and put the file(s) there.')
    print('Files found:', [x.name for x in parts])
    srcs = [rasterio.open(x) for x in parts]
    data, tr = merge(srcs)
    prof = srcs[0].profile
    prof.update(height=data.shape[1], width=data.shape[2], transform=tr, compress='deflate', tiled=True,
                blockxsize=512, blockysize=512, BIGTIFF='YES')
    with rasterio.open(out, 'w', **prof) as d:
        d.write(data)
    for s in srcs:
        s.close()
    print(f'Raster written: {out}')
    return out


# ----------------------------------------------------------------------------------------------
# Check and install
# ----------------------------------------------------------------------------------------------
def summarize(raster_path):
    counts = {}
    with rasterio.open(raster_path) as s:
        lat = (s.bounds.top + s.bounds.bottom) / 2
        px_km2 = (s.res[0] * 111320 * np.cos(np.radians(lat))) * (s.res[1] * 110574) / 1e6
        for r in range(0, s.height, 2048):
            x = s.read(1, window=Window(0, r, s.width, min(2048, s.height - r)))
            x = x[np.isfinite(x)]
            u, c = np.unique(x, return_counts=True)
            for a, b in zip(u.tolist(), c.tolist()):
                counts[a] = counts.get(a, 0) + b
    print(f'Permanent water (value 3): about {counts.get(3.0, 0) * px_km2:,.0f} km2')
    print(f'Seasonal water (value 2):  about {counts.get(2.0, 0) * px_km2:,.0f} km2')
    print('All pixel values:', counts)


def install_as_input(project_root, raster_path):
    """Move the current input raster to data/raw/w_occ/archive/<date>/ and put the new one in input_file/."""
    p = project_paths(project_root)
    old = [x for x in p['input'].iterdir() if x.is_file() and x.name != '.gitkeep']
    if old:
        archive = p['w_occ'] / 'archive' / datetime.now().strftime('%Y%m%d_%H%M%S')
        archive.mkdir(parents=True, exist_ok=True)
        for x in old:
            shutil.move(str(x), archive / x.name)
        print(f'Previous input moved to {archive}')
    dest = p['input'] / Path(raster_path).name
    shutil.move(str(raster_path), dest)
    print(f'New input: {dest}')
