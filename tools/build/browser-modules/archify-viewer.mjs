import {compile} from './svg.mjs';
import {withIsolatedDiagnosticRecording} from './archify/renderers/shared/diagnostics.mjs';
import {renderDiagramHtml, template} from './native.mjs';
import {storyPage} from './story.mjs';

function nativePage(input) {
  const diagram = structuredClone(input);
  const svg = withIsolatedDiagnosticRecording(() => compile(diagram));
  return renderDiagramHtml({template, diagramType: diagram.diagram_type, diagram,
    meta: diagram.meta, cards: diagram.cards, svg});
}

function mount(root, title, html) {
  const frame = root.ownerDocument.createElement('iframe');
  frame.title = title;
  frame.setAttribute('sandbox', 'allow-scripts allow-downloads');
  frame.style.cssText = 'display:block;width:100%;height:75vh;border:0';
  const policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src blob: data:";
  frame.srcdoc = html.replace(/<head>/i, '<head><meta http-equiv="Content-Security-Policy" content="' + policy + '">');
  root.replaceChildren(frame);
  return frame;
}

export function renderViewer(root, diagram) {
  return mount(root, diagram.meta.title, nativePage(diagram));
}

// Runs inside the opaque-origin Story document. Only a private port carries output.
function connect() {
  addEventListener('message', async event => {
    if (event.source !== parent || event.data !== 'archify-webm' || !event.ports[0]) return;
    const port = event.ports[0], controller = new AbortController();
    port.onmessage = () => controller.abort();
    try {
      await document.fonts.ready;
      if (!window.storyReady) throw Error('Story did not initialize');
      Story.pause();
      const blob = await StoryExport.video({signal:controller.signal,
        onProgress:({fraction})=>port.postMessage({fraction})});
      port.postMessage({blob});
    } catch (error) {
      port.postMessage({error:String(error.message || error)});
    } finally { port.close(); }
  });
}

const pages = new WeakMap();

export async function renderStory(root, diagram, plan) {
  const page = await storyPage(nativePage(diagram), structuredClone(plan));
  // Keep the upstream seek bar on its own row before the buttons can shrink it to zero.
  const compact = `<style>@media(max-width:540px){
    .lab{padding-inline:8px}
    .lab-head,.controls{flex-wrap:wrap;gap:8px}
    .controls .timeline{flex:1 0 100%;margin:0;order:-1}
    .controls button{padding-inline:9px}
    .clock{width:auto}
  }</style>`;
  const frame = mount(root, diagram.meta.title, page.replace("</head>", compact + "</head>"));
  pages.set(frame, page);
  return frame;
}

export async function exportWebM(frame, {signal, onProgress} = {}) {
  signal?.throwIfAborted();
  if (!pages.has(frame) || !frame.isConnected) throw Error('No mounted Story');
  const html = pages.get(frame).replace('<body>', '<body class="export">')
    .replace('<html ', '<html data-motion-render ')
    .replace('</body>', () => '<script>(' + connect.toString() + ')()</script></body>');
  const host = frame.ownerDocument.createElement('div');
  const worker = mount(host, frame.title, html);
  worker.style.cssText = 'position:fixed;left:-12000px;top:0;width:1920px;height:1080px;border:0;pointer-events:none';
  worker.setAttribute('aria-hidden','true');
  worker.tabIndex = -1;
  const {port1,port2} = new MessageChannel();
  let timer, abort;
  try {
    return await new Promise((resolve,reject)=>{
      const watch = () => {
        clearTimeout(timer);
        timer = setTimeout(()=>reject(Error('Story export stalled')), 60000);
      };
      abort = () => { port1.postMessage('cancel'); reject(signal.reason); };
      signal?.addEventListener('abort',abort,{once:true});
      port1.onmessage = ({data})=>{
        if ('fraction' in data) { watch(); onProgress?.(data.fraction); return; }
        if (data.blob?.type === 'video/webm' && data.blob.size) resolve(data.blob);
        else reject(Error(data.error || 'Missing WebM'));
      };
      watch();
      worker.addEventListener('load',()=>{
        worker.contentWindow.postMessage('archify-webm','*',[port2]);
      },{once:true});
      frame.ownerDocument.body.append(worker);
    });
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort',abort);
    port1.close();
    worker.remove();
  }
}
