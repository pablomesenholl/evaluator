import { writeSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";

const hosts = new Set(["agent.minimax.cn", "agent.minimax.io", "agent.minimaxi.com",
                       "api.minimaxi.com", "api.minimax.io"]);
const transientStatuses = new Set([502, 503, 504]);

// Only HTTP failures before a successful response are replayed. Tool execution
// and conversation recovery remain owned by MCode.
export function installRetry(policy, emit, fetchImpl = globalThis.fetch, sleep = wait) {
    let used = 0;
    let requestNumber = 0;
    return async function fetchWithRetry(input, options) {
        const url = new URL(typeof input === "string" || input instanceof URL ? input : input.url);
        let payload;
        try {
            payload = JSON.parse(options?.body);
        } catch {
            return fetchImpl(input, options);
        }
        const eligible = url.protocol === "https:" && hosts.has(url.hostname) &&
            url.pathname.endsWith("/v1/messages") &&
            options?.method?.toUpperCase() === "POST" &&
            typeof options.body === "string" && payload.model === policy.model;
        if (!eligible) return fetchImpl(input, options);
        const request = ++requestNumber;
        for (;;) {
            const response = await fetchImpl(input, options);
            if (!transientStatuses.has(response.status)) {
                emit({ type: "response", request, status: response.status });
                return response;
            }
            emit({ type: "http_failure", request, status: response.status });
            if (used >= policy.max_retries) {
                emit({ type: "exhausted", request, retries_used: used });
                return response;
            }
            const delay = [5000, 20000][used++];
            await response.body?.cancel();
            emit({ type: "retry_wait", request, retry: used, delay_ms: delay });
            const start = performance.now();
            try {
                await sleep(delay, undefined, { signal: options.signal });
            } finally {
                emit({ type: "wait_finished", request, elapsed_ms: performance.now() - start });
            }
            emit({ type: "request_retry", request, retry: used });
        }
    };
}

if (process.env.EVALUATOR_MINIMAX_RETRY) {
    const policy = JSON.parse(process.env.EVALUATOR_MINIMAX_RETRY);
    const fd = Number(process.env.EVALUATOR_RETRY_FD);
    delete process.env.EVALUATOR_MINIMAX_RETRY;
    delete process.env.EVALUATOR_RETRY_FD;
    const emit = event => writeSync(fd, JSON.stringify({
        timestamp: new Date().toISOString(), ...event,
    }) + "\n");
    if (!Number.isInteger(fd) || fd < 3 || !Number.isInteger(policy.max_retries) ||
        policy.max_retries < 1 || policy.max_retries > 2 || typeof policy.model !== "string") {
        throw new Error("Invalid evaluator MiniMax retry policy");
    }
    globalThis.fetch = installRetry(policy, emit);
    emit({ type: "ready", max_retries: policy.max_retries, model: policy.model });
}
