// 754 -> "12:34"   |   3754 -> "1:02:34"
export function relogio(totalSegundos) {
  const s = Math.max(0, Math.floor(totalSegundos));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const seg = s % 60;
  const dois = (n) => String(n).padStart(2, '0');
  return h > 0 ? `${h}:${dois(m)}:${dois(seg)}` : `${dois(m)}:${dois(seg)}`;
}

// 0 -> "0 min"  |  45 -> "45 s"  |  3900 -> "1 h 5 min"
export function duracaoCurta(totalSegundos) {
  const s = Math.max(0, Math.round(totalSegundos));
  if (s === 0) return '0 min';
  if (s < 60) return `${s} s`;
  const h = Math.floor(s / 3600);
  const m = Math.round((s % 3600) / 60);
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}

// "2026-12-14" -> "14/12/2026" (data sem hora: não passa por fuso)
export function dataCurta(aaaammdd) {
  const [a, m, d] = String(aaaammdd).split('-');
  return d && m && a ? `${d}/${m}/${a}` : '';
}

// "2026-12-07T19:30:00+00:00" -> "07/12, 16:30" (no fuso do aparelho)
export function dataHora(iso) {
  const d = new Date(iso);
  const dois = (n) => String(n).padStart(2, '0');
  return `${dois(d.getDate())}/${dois(d.getMonth() + 1)}, ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}
