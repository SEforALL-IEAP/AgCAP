// Colors for map layers colored by a text column (region, livelihood zone, fishing type...).
// Mirrors scripts/category_colors.py (used by the legend); keep the two in sync:
//  - Categories are ranked on the whole layer (most frequent first, ties alphabetically), so
//    filtering never changes the color of a category.
//  - Each category takes the next color of PALETTE; with more categories than colors, the
//    colors repeat.
//  - Empty values are dark gray, 'none' and 'unknown' light gray.
window.agcapCategories = (function () {
    var PALETTE = [
        '#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#a43fe0', '#ec4647', '#8a5a2b',
        '#ff00ff', '#870000', '#3c4b00', '#960069', '#87f000', '#ff96ff', '#0000f0', '#0ff0c3', '#f000a5',
        '#788769', '#1e4b69', '#00b4ff', '#a587ff', '#a55a96', '#4bb400', '#d2d269', '#d20000', '#006996',
        '#6900e1', '#a5c31e', '#c30087', '#ffb496', '#5a2d69', '#69e1ff', '#694bff', '#b4694b', '#8700b4',
        '#4b690f', '#7869c3', '#d25af0', '#1e0fc3'
    ];
    var MISSING_COLOR = '#7f868c', NEUTRAL_COLOR = '#b8bec4';
    var NEUTRAL_VALUES = ['none', 'unknown'];

    // Returns a function value -> color for column `idx` of `rows` (all rows, unfiltered).
    function colorFor(rows, idx) {
        var counts = new Map();
        rows.forEach(function (row) {
            if (window.agcapFilters.isMissing(row[idx])) return;
            var v = String(row[idx]);
            counts.set(v, (counts.get(v) || 0) + 1);
        });
        var colors = new Map(), i = 0;
        Array.from(counts.keys()).sort(function (a, b) {
            return (counts.get(b) - counts.get(a)) || (a < b ? -1 : a > b ? 1 : 0);
        }).forEach(function (v) {
            colors.set(v, NEUTRAL_VALUES.indexOf(v.toLowerCase()) > -1 ? NEUTRAL_COLOR : PALETTE[i++ % PALETTE.length]);
        });
        return function (value) {
            return window.agcapFilters.isMissing(value) ? MISSING_COLOR : (colors.get(String(value)) || MISSING_COLOR);
        };
    }

    // Marker settings for points with the given colors. Plotly fails when points switch between
    // numbers and color codes, so each color is sent as a number with a stepped color scale.
    var ALL = PALETTE.concat([MISSING_COLOR, NEUTRAL_COLOR]);
    var STEPS = [];
    ALL.forEach(function (c, i) { STEPS.push([i / ALL.length, c], [(i + 1) / ALL.length, c]); });
    function marker(colors) {
        return {color: colors.map(function (c) { return ALL.indexOf(c) + 0.5; }), colorscale: STEPS, cmin: 0, cmax: ALL.length};
    }

    return {colorFor: colorFor, marker: marker};
})();

// Click on a legend category: sent to the 'legend-click' store, which sets the filter of that column
document.addEventListener('click', function (e) {
    var item = e.target.closest && e.target.closest('.legend-cat');
    if (!item) return;
    window.dash_clientside.set_props('legend-click', {data: {
        column: item.dataset.column, value: item.dataset.value, shift: e.shiftKey, time: Date.now()
    }});
});
