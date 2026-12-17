import { validateSchema } from './archify/renderers/shared/validator.mjs';
import { withIsolatedDiagnosticRecording } from './archify/renderers/shared/diagnostics.mjs';
import { compileArchitecture } from './archify/renderers/architecture/architecture-compiler.mjs';
import { compileWorkflow } from './archify/renderers/workflow/workflow-compiler.mjs';
import { compileDataflow } from './archify/renderers/dataflow/dataflow-compiler.mjs';
import { renderSequence } from './archify/renderers/sequence/render-sequence.mjs';
import { compileErd } from './archify/renderers/erd/render-erd.mjs';
import { compileClass } from './archify/renderers/class/render-class.mjs';
import { compileTree } from './archify/renderers/tree/render-tree.mjs';
import { compileLifecycle } from './archify/renderers/lifecycle/render-lifecycle.mjs';
import { compileTimeline } from './archify/renderers/timeline/render-timeline.mjs';
import { compileWaterfall } from './archify/renderers/waterfall/render-waterfall.mjs';

function compile(d) {
  const type = d.diagram_type;
  const compilers = {tree: compileTree, timeline: compileTimeline, waterfall: compileWaterfall,
    architecture: compileArchitecture, erd: compileErd, class: compileClass, lifecycle: compileLifecycle};
  if (!Object.hasOwn(compilers, type) && !['sequence','workflow','dataflow'].includes(type))
    throw new TypeError('Unsupported Archify diagram');
  validateSchema(type, d);
  const options = {discoverFixes: false, qualityProfile: d.meta.quality_profile};
  if (type === 'sequence') return renderSequence(d, options);
  if (type === 'dataflow') return compileDataflow({...options, dataflow: d});
  if (type === 'workflow') {
    const result = compileWorkflow({...options, workflow: d});
    if (!result.ok) throw new Error(JSON.stringify(result.receipt.diagnostics));
    return result.svg;
  }
  const scene = compilers[type](d, options);
  if (type === 'architecture') scene.validateArchitecture();
  if (type === 'erd') scene.validate();
  if (type === 'class') scene.validateClassDiagram();
  return scene.renderSvg();
}

export function renderSvg(diagram, theme = 'light') {
  if (!['light','dark'].includes(theme)) throw new TypeError('Invalid theme');
  const svg = withIsolatedDiagnosticRecording(() => compile(structuredClone(diagram))).trim();
  return svg.replace(/^<svg\b([^>]*)>/, (_, attrs) =>
    '<svg xmlns="http://www.w3.org/2000/svg" data-theme="' + theme + '"' + attrs +
    '><style><![CDATA[' + css + '\n:root{background:var(--panel);font-family:system-ui,sans-serif}]]></style>');
}

export async function renderDiagram(root, diagram, theme) {
  const svg = renderSvg(diagram, theme);
  const image = root.ownerDocument.createElement('img');
  image.alt = diagram.meta.title;
  image.style.width = '100%';
  image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  await image.decode();
  root.replaceChildren(image);
  return image;
}
