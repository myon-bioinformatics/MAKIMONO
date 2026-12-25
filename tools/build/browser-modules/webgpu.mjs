// Optional browser WebGPU connection. The browser owns the adapter.
// A missing adapter is a normal result: the caller keeps WebGL, Canvas, or text.
// Software adapters such as SwiftShader count as available.

function gpu() {
    return globalThis.navigator && globalThis.navigator.gpu ? globalThis.navigator.gpu : null;
}

function softwareName(info) {
    const text = [info.vendor, info.architecture, info.description, info.device].join(" ").toLowerCase();
    return /swiftshader|llvmpipe|software/.test(text);
}

async function adapterInfo(adapter) {
    if (adapter.info) return adapter.info;
    if (typeof adapter.requestAdapterInfo === "function") return await adapter.requestAdapterInfo();
    return {};
}

export async function probeWebGPU() {
    const api = gpu();
    if (!api) return {available: false, software: false, reason: "navigator.gpu missing"};
    const adapter = await api.requestAdapter();
    if (!adapter) return {available: false, software: false, reason: "no adapter"};
    const info = await adapterInfo(adapter);
    return {
        available: true,
        software: softwareName(info),
        vendor: info.vendor || "",
        architecture: info.architecture || "",
        description: info.description || "",
    };
}

export async function clearAndRead(width, height, color) {
    if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) || width < 1 || height < 1 || width * height > 1048576) {
        throw new RangeError("WebGPU clear requires positive integer dimensions and at most 1048576 pixels");
    }
    if (!Array.isArray(color) || color.length !== 4 || color.some(channel => typeof channel !== "number" || !Number.isFinite(channel))) {
        throw new TypeError("WebGPU clear requires four finite color channels");
    }
    const probe = await probeWebGPU();
    if (!probe.available) throw new Error(probe.reason);
    const adapter = await gpu().requestAdapter();
    const device = await adapter.requestDevice();
    let buffer;
    try {
        const texture = device.createTexture({
            size: [width, height],
            format: "rgba8unorm",
            usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC,
        });
        const encoder = device.createCommandEncoder();
        const pass = encoder.beginRenderPass({
            colorAttachments: [{
                view: texture.createView(),
                clearValue: {r: color[0], g: color[1], b: color[2], a: color[3]},
                loadOp: "clear",
                storeOp: "store",
            }],
        });
        pass.end();
        const bytesPerRow = Math.ceil(width * 4 / 256) * 256;
        buffer = device.createBuffer({
            size: bytesPerRow * height,
            usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ,
        });
        encoder.copyTextureToBuffer({texture}, {buffer, bytesPerRow, rowsPerImage: height}, {width, height});
        device.queue.submit([encoder.finish()]);
        await device.queue.onSubmittedWorkDone();
        await buffer.mapAsync(GPUMapMode.READ);
        const mapped = new Uint8Array(buffer.getMappedRange());
        const pixels = new Uint8Array(width * height * 4);
        for (let y = 0; y < height; y++) {
            pixels.set(mapped.subarray(y * bytesPerRow, y * bytesPerRow + width * 4), y * width * 4);
        }
        return {pixels, probe};
    } finally {
        if (buffer && buffer.mapState === "mapped") buffer.unmap();
        device.destroy();
    }
}
