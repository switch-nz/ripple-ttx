// RIPPLE chart palette. Tide blue leads; the rest are spaced around the wheel
// at similar lightness so ten series stay distinguishable on light and dark.
export const RIPPLE_SERIES = [
  "#3b6fe3", // tide
  "#1a9b6b", // kelp
  "#e08a1e", // buoy
  "#8a5cf0", // dusk
  "#dd5248", // flare
  "#25a9bf", // lagoon
  "#c2559d", // coral
  "#7a9a2e", // reed
  "#7fb4f0", // shallows
  "#8a6a4f", // driftwood
];

// Deterministic colour per name, drawn from the brand palette instead of
// CTFd's random hash colours.
export function colorHash(str) {
  let hash = 0;
  for (let i = 0; i < str.length; i++) {
    hash = (hash * 31 + str.charCodeAt(i)) | 0;
  }
  return RIPPLE_SERIES[Math.abs(hash) % RIPPLE_SERIES.length];
}

function cssVar(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

// Base look for every chart, read from the theme's CSS tokens so light and
// dark mode both match the rest of the page.
export function rippleTheme() {
  const text = cssVar("--r-text", "#233247");
  const muted = cssVar("--r-muted", "#6a7b8e");
  const line = cssVar("--r-line", "#dbe8f5");
  const panel = cssVar("--r-panel", "#ffffff");
  const tide = cssVar("--r-tide", "#3b6fe3");
  const font = "Manrope Variable, system-ui, sans-serif";
  const axis = {
    axisLine: { lineStyle: { color: line } },
    axisTick: { lineStyle: { color: line } },
    axisLabel: { color: muted, fontFamily: font },
    splitLine: { lineStyle: { color: line, type: "dashed" } },
    axisPointer: { lineStyle: { color: tide } },
  };
  return {
    color: RIPPLE_SERIES,
    backgroundColor: "transparent",
    textStyle: { color: text, fontFamily: font },
    title: { textStyle: { color: text, fontFamily: font, fontWeight: 800, fontSize: 15 } },
    legend: { textStyle: { color: muted, fontFamily: font }, pageTextStyle: { color: muted } },
    tooltip: {
      backgroundColor: panel,
      borderColor: line,
      textStyle: { color: text, fontFamily: font },
      extraCssText: "border-radius:12px;box-shadow:0 8px 24px rgba(23,35,56,.14);",
    },
    toolbox: { iconStyle: { borderColor: muted } },
    dataZoom: {
      backgroundColor: "transparent",
      borderColor: line,
      fillerColor: "rgba(59,111,227,.12)",
      handleStyle: { color: panel, borderColor: tide },
      moveHandleStyle: { color: tide, opacity: 0.4 },
      dataBackground: { lineStyle: { color: tide, opacity: 0.4 }, areaStyle: { color: tide, opacity: 0.08 } },
      selectedDataBackground: { lineStyle: { color: tide }, areaStyle: { color: tide, opacity: 0.18 } },
      textStyle: { color: muted },
    },
    categoryAxis: axis,
    valueAxis: axis,
    timeAxis: axis,
    logAxis: axis,
    line: { symbolSize: 6, lineStyle: { width: 2.5 } },
    pie: { itemStyle: { borderColor: panel, borderWidth: 2 } },
  };
}
