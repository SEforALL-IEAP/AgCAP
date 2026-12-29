"""
Colors for map layers colored by a text column (region, livelihood zone, fishing type...).

The same rules are implemented client-side in assets/agcap_categories.js (map); this file is
used by the legend. Keep the two in sync:

- Categories are ranked on the whole layer (most frequent first, ties alphabetically), so
  filtering never changes the color of a category.
- Each category takes the next color of PALETTE; with more categories than colors, the
  colors repeat.
- Empty values are dark gray, 'none' and 'unknown' light gray.
"""
from filter_utils import missing_mask

# First 8 checked for color blindness; the others are as far apart from each other as possible
PALETTE = [
    '#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#a43fe0', '#ec4647', '#8a5a2b',
    '#ff00ff', '#870000', '#3c4b00', '#960069', '#87f000', '#ff96ff', '#0000f0', '#0ff0c3', '#f000a5',
    '#788769', '#1e4b69', '#00b4ff', '#a587ff', '#a55a96', '#4bb400', '#d2d269', '#d20000', '#006996',
    '#6900e1', '#a5c31e', '#c30087', '#ffb496', '#5a2d69', '#69e1ff', '#694bff', '#b4694b', '#8700b4',
    '#4b690f', '#7869c3', '#d25af0', '#1e0fc3'
]
MISSING_COLOR = '#7f868c'
NEUTRAL_COLOR = '#b8bec4'
NEUTRAL_VALUES = {'none', 'unknown'}


def category_colors(series):
    """{category: color} for a text column, most frequent category first."""
    counts = series[~missing_mask(series)].astype(str).value_counts()
    colors, i = {}, 0
    for value in sorted(counts.index, key=lambda v: (-counts[v], v)):
        if value.lower() in NEUTRAL_VALUES:
            colors[value] = NEUTRAL_COLOR
        else:
            colors[value] = PALETTE[i % len(PALETTE)]
            i += 1
    return colors
