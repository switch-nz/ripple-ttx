import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import {
  TitleComponent,
  TooltipComponent,
  GridComponent,
  DatasetComponent,
  TransformComponent,
  LegendComponent,
  ToolboxComponent,
  DataZoomComponent,
} from "echarts/components";
// Features like Universal Transition and Label Layout
import { LabelLayout, UniversalTransition } from "echarts/features";
// Import the Canvas renderer
// Note that introducing the CanvasRenderer or SVGRenderer is a required step
import { CanvasRenderer } from "echarts/renderers";

// Register the required components
echarts.use([
  LineChart,
  TitleComponent,
  TooltipComponent,
  GridComponent,
  DatasetComponent,
  TransformComponent,
  LegendComponent,
  ToolboxComponent,
  DataZoomComponent,
  LabelLayout,
  UniversalTransition,
  CanvasRenderer,
]);

import { rippleTheme } from "./palette";

// Charts are drawn with a RIPPLE theme built from the page's CSS tokens.
// When the visitor flips light/dark, every chart is redrawn with the new tokens.
const charts = new Map();

function draw(target, option) {
  echarts.registerTheme("ripple", rippleTheme());
  const existing = echarts.getInstanceByDom(target);
  if (existing) {
    existing.dispose();
  }
  const chart = echarts.init(target, "ripple");
  // https://echarts.apache.org/en/api.html#echartsInstance.setOption
  chart.setOption(option, true);
  return chart;
}

new MutationObserver(() => {
  charts.forEach((option, target) => {
    if (document.body.contains(target)) {
      draw(target, option);
    } else {
      charts.delete(target);
    }
  });
}).observe(document.documentElement, { attributes: true, attributeFilter: ["data-bs-theme"] });

window.addEventListener("resize", () => {
  charts.forEach((_, target) => {
    const chart = echarts.getInstanceByDom(target);
    if (chart) {
      chart.resize();
    }
  });
});

export function embed(target, option) {
  charts.set(target, option);
  draw(target, option);
}
