// Reads a number typed by the user, with either . or , as decimal separator:
//  - one separator is the decimal one: 3,2 and 3.2 are both 3.2 (and 1,234 is 1.234)
//  - with both, the last one is the decimal one: 1.234,5 and 1,234.5 are both 1234.5
//  - the same one repeated separates thousands: 1,234,567 (spaces are accepted too)
//  - k and M are accepted: 3,2k is 3200
// Returns null if the text is not a number.
window.agcapParseNumber = function (text) {
    if (typeof text === 'number') return isNaN(text) ? null : text;
    if (text === null || text === undefined) return null;
    var m = String(text).replace(/[\s'’]/g, '').replace('−', '-').match(/^([-+]?)([\d.,]*\d[\d.,]*)([kKmM]?)$/);
    if (!m) return null;
    var s = m[2];
    var commas = s.split(',').length - 1, dots = s.split('.').length - 1;
    if (commas && dots) {
        var decimal = s.lastIndexOf(',') > s.lastIndexOf('.') ? ',' : '.';
        if ((decimal === ',' ? commas : dots) > 1) return null;
        s = s.split(decimal === ',' ? '.' : ',').join('').replace(',', '.');
    } else if (commas > 1 || dots > 1) {
        if (!/^\d{1,3}([.,]\d{3})+$/.test(s)) return null;
        s = s.replace(/[.,]/g, '');
    } else {
        s = s.replace(',', '.');
    }
    var n = parseFloat(s) * ({k: 1e3, m: 1e6}[m[3].toLowerCase()] || 1);
    return isNaN(n) ? null : (m[1] === '-' ? -n : n);
};
