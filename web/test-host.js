// A minimal MCP Apps host for automated tests. It uses the official host-side
// bridge, so the embedded views are exercised over the real message protocol.
// It is not part of the harness and is never deployed.
import { AppBridge, PostMessageTransport, getToolUiResourceUri } from "@modelcontextprotocol/ext-apps/app-bridge";
import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";

const INFO = { name: "Probe test host", version: "0.0.1" };
const log = (window.hostLog = []);
let client = null;
let tools = new Map();

window.hostConnect = async (url) => {
  client = new Client(INFO);
  await client.connect(new StreamableHTTPClientTransport(new URL(url)));
  tools = new Map((await client.listTools()).tools.map((t) => [t.name, t]));
  return [...tools.keys()];
};

window.hostOpen = async (name, args, { displayMode = "inline", platform = "web", stripMeta = false } = {}) => {
  const tool = tools.get(name);
  const uri = getToolUiResourceUri(tool);
  const resultPromise = client.callTool({ name, arguments: args });
  const resource = await client.readResource({ uri });
  const html = resource.contents[0].text;

  document.querySelectorAll("iframe").forEach((f) => f.remove());
  const frame = document.createElement("iframe");
  frame.setAttribute("sandbox", "allow-scripts allow-forms"); // no same-origin: an isolated origin, as real hosts give
  frame.style.cssText = "border:1px solid #ccc;width:100%;display:block;";
  const setMode = (mode) => {
    frame.dataset.mode = mode;
    frame.style.height = mode === "fullscreen" ? "100vh" : "480px";
  };
  setMode(displayMode);
  document.body.append(frame);

  const caps = client.getServerCapabilities() || {};
  const bridge = new AppBridge(
    client,
    INFO,
    { openLinks: {}, serverTools: caps.tools, serverResources: caps.resources, updateModelContext: { text: {} }, message: { text: {} } },
    { hostContext: { theme: "light", platform, displayMode, availableDisplayModes: ["inline", "fullscreen"], containerDimensions: { maxHeight: 6000 } } },
  );
  bridge.onopenlink = async (params) => (log.push({ type: "open-link", url: params.url }), {});
  bridge.onmessage = async (params) => (log.push({ type: "message", params }), {});
  bridge.onupdatemodelcontext = async (params) => (log.push({ type: "context", params }), {});
  bridge.onrequestdisplaymode = async (params) => {
    log.push({ type: "display", mode: params.mode });
    setMode(params.mode);
    bridge.sendHostContextChange({ displayMode: params.mode });
    return { mode: params.mode };
  };
  bridge.onsizechange = async ({ height }) => {
    if (frame.dataset.mode === "inline" && height) frame.style.height = `${Math.min(Math.max(height, 120), 900)}px`;
  };
  const initialized = new Promise((resolve) => (bridge.oninitialized = resolve));
  await bridge.connect(new PostMessageTransport(frame.contentWindow, frame.contentWindow));
  frame.srcdoc = html;
  await initialized;
  bridge.sendToolInput({ arguments: args });
  const result = await resultPromise;
  if (stripMeta) delete result._meta;
  bridge.sendToolResult(result);
  window.hostBridge = bridge;
  return { isError: Boolean(result.isError), structuredContent: result.structuredContent };
};
